#!/bin/sh
# Put Dateline on one small AWS machine and print its https link.
#
#   aws login                    # sign in to the AWS account that will run it
#   make space                   # assembles deploy/space/ with the graph archive
#   sh deploy/aws_ec2.sh
#
# It creates, in ap-south-1 (Mumbai): one key pair, one security group (web open to all, SSH
# open to this machine only), one t4g.small instance (2 vCPU, 2 GB, the same arm64 as the
# image was tested on) and one Elastic IP. It then copies the Space folder over, builds the
# container there and puts Caddy in front for https. Run it again to redeploy to the same machine.
#
#   sh deploy/aws_ec2.sh down    # delete everything it created
set -eu
cd "$(dirname "$0")/.."
REGION="${AWS_REGION_DATELINE:-ap-south-1}"
NAME=dateline
KEY="$HOME/.ssh/$NAME-ec2.pem"
aws() { command aws --region "$REGION" --output text "$@"; }

instance() { aws ec2 describe-instances --filters "Name=tag:Name,Values=$NAME" "Name=instance-state-name,Values=pending,running,stopped" --query 'Reservations[].Instances[].InstanceId' | head -1; }

if [ "${1:-}" = "down" ]; then
  ID="$(instance)"
  if [ -n "$ID" ]; then aws ec2 terminate-instances --instance-ids "$ID" >/dev/null && aws ec2 wait instance-terminated --instance-ids "$ID"; fi
  for ALLOC in $(aws ec2 describe-addresses --filters "Name=tag:Name,Values=$NAME" --query 'Addresses[].AllocationId'); do aws ec2 release-address --allocation-id "$ALLOC"; done
  aws ec2 delete-security-group --group-name "$NAME" 2>/dev/null || true
  aws ec2 delete-key-pair --key-name "$NAME" >/dev/null 2>&1 || true
  echo "deleted"
  exit 0
fi

test -f deploy/space/deploy/store.tar.gz || { echo "run 'make space' first"; exit 1; }
aws sts get-caller-identity --query Account >/dev/null

# Key pair, saved locally.
if [ ! -f "$KEY" ]; then
  aws ec2 delete-key-pair --key-name "$NAME" >/dev/null 2>&1 || true
  aws ec2 create-key-pair --key-name "$NAME" --key-type ed25519 --query KeyMaterial > "$KEY"
  chmod 600 "$KEY"
fi

# Security group: web for everyone, SSH for this machine only.
SG="$(aws ec2 describe-security-groups --filters "Name=group-name,Values=$NAME" --query 'SecurityGroups[].GroupId' | head -1)"
if [ -z "$SG" ]; then
  SG="$(aws ec2 create-security-group --group-name "$NAME" --description "Dateline demo" --query GroupId)"
  aws ec2 authorize-security-group-ingress --group-id "$SG" --protocol tcp --port 80 --cidr 0.0.0.0/0 >/dev/null
  aws ec2 authorize-security-group-ingress --group-id "$SG" --protocol tcp --port 443 --cidr 0.0.0.0/0 >/dev/null
fi
MYIP="$(curl -fsS https://checkip.amazonaws.com)"
aws ec2 authorize-security-group-ingress --group-id "$SG" --protocol tcp --port 22 --cidr "$MYIP/32" >/dev/null 2>&1 || true

# The machine.
ID="$(instance)"
if [ -z "$ID" ]; then
  AMI="$(aws ssm get-parameter --name /aws/service/canonical/ubuntu/server/24.04/stable/current/arm64/hvm/ebs-gp3/ami-id --query Parameter.Value)"
  ID="$(aws ec2 run-instances --image-id "$AMI" --instance-type t4g.small --key-name "$NAME" --security-group-ids "$SG" \
    --block-device-mappings 'DeviceName=/dev/sda1,Ebs={VolumeSize=30,VolumeType=gp3}' \
    --tag-specifications "ResourceType=instance,Tags=[{Key=Name,Value=$NAME}]" --query 'Instances[0].InstanceId')"
fi
aws ec2 start-instances --instance-ids "$ID" >/dev/null 2>&1 || true
aws ec2 wait instance-running --instance-ids "$ID"

# A fixed address, so the link survives a restart.
IP="$(aws ec2 describe-addresses --filters "Name=tag:Name,Values=$NAME" --query 'Addresses[0].PublicIp')"
if [ -z "$IP" ] || [ "$IP" = "None" ]; then
  ALLOC="$(aws ec2 allocate-address --domain vpc --tag-specifications "ResourceType=elastic-ip,Tags=[{Key=Name,Value=$NAME}]" --query AllocationId)"
  aws ec2 associate-address --instance-id "$ID" --allocation-id "$ALLOC" >/dev/null
  IP="$(aws ec2 describe-addresses --allocation-ids "$ALLOC" --query 'Addresses[0].PublicIp')"
fi
HOST="$(echo "$IP" | tr . -).sslip.io"
SSH="ssh -i $KEY -o StrictHostKeyChecking=accept-new -o ConnectTimeout=10 ubuntu@$IP"
echo "machine $ID at $IP; waiting for SSH"
for _ in $(seq 1 40); do $SSH true 2>/dev/null && break; sleep 5; done

# Docker and Caddy on the machine, then the app.
$SSH 'command -v docker >/dev/null || (sudo apt-get update -qq && sudo apt-get install -y -qq docker.io caddy >/dev/null && sudo usermod -aG docker ubuntu)'
rsync -az --delete -e "ssh -i $KEY -o StrictHostKeyChecking=accept-new" deploy/space/ "ubuntu@$IP:space/"
grep '^ANTHROPIC_API_KEY=' .env | $SSH 'umask 077 && cat > app.env'
$SSH "sudo docker build -q -t dateline space \
  && (sudo docker rm -f dateline >/dev/null 2>&1 || true) \
  && sudo docker run -d --name dateline --restart unless-stopped --env-file app.env -p 127.0.0.1:7860:7860 dateline >/dev/null \
  && printf '%s {\n\treverse_proxy 127.0.0.1:7860\n}\n:80 {\n\treverse_proxy 127.0.0.1:7860\n}\n' '$HOST' | sudo tee /etc/caddy/Caddyfile >/dev/null \
  && sudo systemctl restart caddy"
echo "waiting for the app"
for _ in $(seq 1 60); do curl -fsS -m 5 "https://$HOST/healthz" >/dev/null 2>&1 && break; sleep 5; done
echo "https://$HOST"
