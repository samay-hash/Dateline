#!/bin/sh
# Keep the demo up from this machine: the HydraDB container, the app and the tunnel.
# It restarts whichever of them stops, and keeps the Mac awake while it runs.
#
#   sh deploy/serve_local.sh        # leave it running; the lid must stay open and the charger in
cd "$(dirname "$0")/.." || exit 1
mkdir -p artifacts
command -v caffeinate >/dev/null 2>&1 && caffeinate -dimsu -w $$ &
docker update --restart unless-stopped dateline-hydradb >/dev/null 2>&1
while true; do
  docker start dateline-hydradb >/dev/null 2>&1
  if ! curl -fsS -m 8 http://127.0.0.1:8000/healthz >/dev/null 2>&1; then
    pkill -f "uvicorn dateline.app.server:app" 2>/dev/null
    nohup .venv/bin/uvicorn dateline.app.server:app --host 127.0.0.1 --port 8000 >> artifacts/app.log 2>&1 &
    sleep 75  # the app reads the graph from HydraDB before it answers
  fi
  pgrep -f "ngrok http 8000" >/dev/null 2>&1 || nohup ngrok http 8000 --log=stdout >> artifacts/ngrok.log 2>&1 &
  sleep 30
done
