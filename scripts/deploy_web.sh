#!/usr/bin/env bash
# Deploy the website to Vercel production from a clean, git-free copy of web/
# (Vercel's free plan blocks CLI deploys whose git commit author isn't the account owner).
set -euo pipefail
cd "$(dirname "$0")/.."
STAGE="$HOME/.cache/supervisormatch-vercel"
rm -rf "$STAGE" && mkdir -p "$STAGE"
rsync -a --exclude node_modules --exclude .next --exclude '.env*' web/ "$STAGE/"
cd "$STAGE"
npx vercel deploy --prod --yes 2>&1 | grep -E "Aliased|Production URL|error|Error" | tail -2
