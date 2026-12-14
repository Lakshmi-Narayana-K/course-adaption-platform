#!/usr/bin/env bash
# One Vercel service: static portal in public/ + Django /api/v1 on the same host.
set -euo pipefail
BACKEND="$(cd "$(dirname "$0")/.." && pwd)"
FRONTEND="$(cd "$BACKEND/../frontend" && pwd)"

cd "$FRONTEND"
npm ci
npm run build

rm -rf "$BACKEND/spa_dist"
cp -r dist "$BACKEND/spa_dist"

cd "$BACKEND"
python manage.py migrate --noinput
python manage.py seed_demo_data --reset