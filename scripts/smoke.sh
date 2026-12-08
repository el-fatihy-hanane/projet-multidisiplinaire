#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
logs="$(mktemp -d)"
engine_port="${ENGINE_TEST_PORT:-18000}"
web_port="${WEB_TEST_PORT:-13000}"
export NO_PROXY="127.0.0.1,localhost"
npm --prefix web run build
python -m uvicorn fashion.service:app --host 127.0.0.1 --port "$engine_port" > "$logs/engine.log" 2>&1 &
engine_pid=$!
ENGINE_URL="http://127.0.0.1:$engine_port" PORT="$web_port" SQLITE_PATH=:memory: WEB_DIST="$PWD/web/dist"   node api/index.js > "$logs/backend.log" 2>&1 &
node_pid=$!
cleanup() {
  kill "$engine_pid" "$node_pid" 2>/dev/null || true
  wait "$engine_pid" "$node_pid" 2>/dev/null || true
}
trap cleanup EXIT
for i in $(seq 1 45); do
  if curl -fsS "http://127.0.0.1:$web_port/api/health" >/dev/null 2>&1; then
    python tests/end_to_end.py --base "http://127.0.0.1:$web_port"
    curl -fsS "http://127.0.0.1:$engine_port/metrics"
    exit 0
  fi
  sleep 1
done
cat "$logs/engine.log" "$logs/backend.log"
exit 1
