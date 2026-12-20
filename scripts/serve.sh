#!/usr/bin/env bash
# Start the SupervisorMatch API (port 8000) and web app (port 3000). Ctrl+C stops both.
set -euo pipefail
cd "$(dirname "$0")/.."
PYTHONPATH=src .venv/bin/uvicorn supervisormatch.serving.api:app --host 127.0.0.1 --port 8000 &
API=$!
trap 'kill $API 2>/dev/null' EXIT
cd web
[ -d .next ] || npx next build
npx next start -p 3000
