#!/usr/bin/env bash
# Start the FastAPI backend (serves the built frontend too, if present).
set -e
cd "$(dirname "$0")/backend"

# NOTE: this project may live on an NTFS/exFAT mount that cannot map compiled
# Python extensions. Keep the virtualenv on a normal Linux filesystem.
VENV="${ARIMA_VENV:-$HOME/.arima-venv}"
if [ ! -d "$VENV" ]; then
  python3 -m venv "$VENV"
fi
source "$VENV/bin/activate"
pip install -q -r requirements.txt
exec uvicorn main:app --host 0.0.0.0 --port 8000 --reload