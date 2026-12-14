#!/bin/sh
# Start the HydraDB node on the graph baked into the image, wait for it, then serve the app.
set -eu
DATA="${DATELINE_DATA:-/home/app/data}"
mkdir -p "$DATA/store" "$DATA/cache"
if [ ! -f "$DATA/auth-token" ]; then
  python3 -c "import secrets; print(secrets.token_urlsafe(32))" > "$DATA/auth-token"
  chmod 600 "$DATA/auth-token"
fi

export CLOUD_PROVIDER=local LOCAL_PATH="$DATA/store"
export GRAPH_NAMESPACE=default GRAPH_ID=default GRAPH_CELL_ID=cell-0 GRAPH_CELLS=cell-0 GRAPH_NODE_ID=node-0
export GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687
export GRAPH_DATA_CACHE_DIR="$DATA/cache" GRAPH_AUTH_TOKEN_FILE="$DATA/auth-token" GRAPH_ALLOW_PLAINTEXT=true
export GRAPH_DATA_CACHE_BYTES="${GRAPH_DATA_CACHE_BYTES:-536870912}" GRAPH_SLATE_DB_CACHE_BYTES="${GRAPH_SLATE_DB_CACHE_BYTES:-268435456}"
# SelfGraph reads the whole graph once at start-up; the default 30 s query limit is tight for that.
export GRAPH_MAX_QUERY_RUNTIME_MS="${GRAPH_MAX_QUERY_RUNTIME_MS:-180000}"
export GRAPH_USAGE_REPORT_ENABLED=false RUST_MIN_STACK=33554432

graph-node &
HYDRADB_PID=$!
trap 'kill -TERM "$HYDRADB_PID" 2>/dev/null; wait "$HYDRADB_PID" 2>/dev/null' TERM INT

i=0
until curl -fsS -m 2 http://127.0.0.1:9090/readyz >/dev/null 2>&1; do
  i=$((i + 1))
  if [ "$i" -gt 90 ]; then echo "HydraDB did not become ready" >&2; exit 1; fi
  sleep 1
done
echo "HydraDB ready"

export HYDRADB_URI=bolt://127.0.0.1:7687 HYDRADB_TOKEN_FILE="$DATA/auth-token"
/opt/venv/bin/uvicorn dateline.app.server:app --host 0.0.0.0 --port "${PORT:-7860}" --proxy-headers --forwarded-allow-ips='*' &
APP_PID=$!
wait "$APP_PID"
