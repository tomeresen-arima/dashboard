#!/usr/bin/env bash
# Start the FastAPI backend (port 8000) and the Vite dev server (port 5173) together.
set -e
ROOT="$(cd "$(dirname "$0")" && pwd)"
VENV="${ARIMA_VENV:-/tmp/arima-venv}"

if [ ! -x "$VENV/bin/python" ]; then
  python3 -m venv "$VENV"
fi
"$VENV/bin/pip" install -q -r "$ROOT/backend/requirements.txt"

if [ ! -d "$ROOT/frontend/node_modules" ]; then
  (cd "$ROOT/frontend" && npm install)
fi

(cd "$ROOT/backend" && exec "$VENV/bin/python" -m uvicorn main:app --host 127.0.0.1 --port 8000) &
BACKEND_PID=$!
trap 'kill $BACKEND_PID 2>/dev/null' EXIT INT TERM

cd "$ROOT/frontend"
npx vite --host 0.0.0.0 --port 5173
