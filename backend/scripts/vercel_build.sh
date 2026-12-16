#!/usr/bin/env bash
# One Vercel service: static portal in public/ + Django /api/v1 on the same host.
# Local parity: from backend/, run: bash scripts/vercel_build.sh
set -euo pipefail
BACKEND="$(cd "$(dirname "$0")/.." && pwd)"
FRONTEND="$(cd "$BACKEND/../frontend" && pwd)"

echo "==> [1/4] Frontend npm ci"
cd "$FRONTEND"
npm ci

echo "==> [2/4] Frontend production build (tsc + vite; CSS optimizer warnings are OK)"
npm run build

echo "==> [3/4] Copy dist to backend/spa_dist"
rm -rf "$BACKEND/spa_dist"
cp -r dist "$BACKEND/spa_dist"

echo "==> [4/4] Django migrate + demo seed"
cd "$BACKEND"
python manage.py migrate --noinput
python manage.py seed_demo_data --reset

echo "==> vercel_build.sh finished OK"