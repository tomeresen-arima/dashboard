#!/usr/bin/env bash
# Start the Vite dev server (proxies /api to the backend on :8000).
set -e
cd "$(dirname "$0")/frontend"
if [ ! -d "node_modules" ]; then
  npm install
fi
exec npm run dev