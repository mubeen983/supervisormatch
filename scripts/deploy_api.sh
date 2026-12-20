#!/usr/bin/env bash
# Deploy the always-on cloud API (deploy/vercel-api) to Vercel as project "supervisormatch-api".
# Build its data first: PYTHONPATH=src .venv/bin/python scripts/build_cloud_api.py
# The function bundle (~650 MB with dependencies) uses Vercel large functions (VERCEL_SUPPORT_LARGE_FUNCTIONS=1).
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$HOME/.local/node/bin:$PATH"
STAGE="$HOME/.cache/deploy-stage/supervisormatch-api"
mkdir -p "$STAGE"
rsync -a --delete --exclude .vercel --exclude __pycache__ deploy/vercel-api/ "$STAGE/"
cd "$STAGE"
npx vercel deploy --prod --yes --build-env VERCEL_SUPPORT_LARGE_FUNCTIONS=1 --env VERCEL_SUPPORT_LARGE_FUNCTIONS=1 2>&1 | tail -15
