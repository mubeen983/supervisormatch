#!/usr/bin/env bash
# Make live search work on the public site (https://supervisormatch-hazel.vercel.app).
#
# Starts the FastAPI backend on this Mac, exposes it through a free Cloudflare quick tunnel,
# points the Vercel project's SM_API_URL at the tunnel and redeploys (~1-2 min).
# Keep this running while you want live search online; Ctrl+C stops it. When it is off,
# the site still serves every precomputed page from its built-in snapshot.
set -euo pipefail
cd "$(dirname "$0")/.."
LOG=outputs/tunnel.log
mkdir -p outputs

if ! curl -s localhost:8000/api/health | grep -q ok; then
  echo "Starting the API on :8000 ..."
  PYTHONPATH=src .venv/bin/uvicorn supervisormatch.serving.api:app --host 127.0.0.1 --port 8000 > outputs/api.log 2>&1 &
  API_PID=$!
  for _ in $(seq 1 90); do curl -s localhost:8000/api/health | grep -q ok && break; sleep 2; done
fi

echo "Opening Cloudflare tunnel ..."
: > "$LOG"
tools/cloudflared tunnel --no-autoupdate --url http://localhost:8000 > "$LOG" 2>&1 &
TUN_PID=$!
trap 'kill $TUN_PID ${API_PID:-} 2>/dev/null; echo "Stopped. The site keeps serving precomputed pages."' EXIT

URL=""
for _ in $(seq 1 60); do
  URL=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' "$LOG" | head -1 || true)
  [ -n "$URL" ] && break; sleep 1
done
[ -z "$URL" ] && { echo "Tunnel did not start; see $LOG"; exit 1; }
for _ in $(seq 1 30); do curl -s "$URL/api/health" | grep -q ok && break; sleep 2; done
echo "Tunnel: $URL"

cd web
printf '%s' "$URL" | npx vercel env add SM_API_URL production --force > /dev/null 2>&1
cd ..
echo "Redeploying the website with live search ..."
./scripts/deploy_web.sh || true
echo
echo "LIVE: https://supervisormatch-hazel.vercel.app  (live search works while this window stays open)"
wait $TUN_PID
