#!/usr/bin/env bash
# Build the frontend into frontend/dist so the backend serves it on :8000.
set -e
cd "$(dirname "$0")/frontend"
npm install
npm run build
echo "Built frontend/dist — start the backend and open http://localhost:8000"