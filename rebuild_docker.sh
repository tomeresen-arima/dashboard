#!/usr/bin/env bash
# Rebuild the arima Docker image from the working tree and restart the container.
# Run from anywhere:  bash rebuild_docker.sh
set -euo pipefail

SRC="/run/media/tome/DISK24/Arima-internet-bot"
BUILD="$HOME/arima-build"
STATE="/run/media/tome/DISK24/arima-state"
DATA="/run/media/tome/DISK24/arima-data"
ENV_FILE="$HOME/arima.env"

# 1. Sync source into ~/arima-build (snap Docker can't read the NTFS mount).
tar cf - \
  --exclude=.git --exclude=.pytest_cache \
  --exclude='*/node_modules' --exclude='frontend/dist' \
  --exclude='__pycache__' --exclude='*.pyc' \
  --exclude=data --exclude='.env*' \
  -C "$SRC" . | tar xf - -C "$BUILD"

# 2. Build image
docker build -t arima "$BUILD"

# 3. Recreate container (all state is in bind mounts, safe to recreate)
docker rm -f arima >/dev/null 2>&1 || true
docker run -d --name arima --restart unless-stopped \
  -p 127.0.0.1:8000:8000 \
  -v "$DATA:/app/data" \
  -v "$STATE/alerts.json:/app/backend/alerts.json" \
  -v "$STATE/autolearn_state.json:/app/backend/autolearn_state.json" \
  -v "$STATE/ensemble_state.json:/app/backend/ensemble_state.json" \
  -v "/home/tome/Documents/NEW_TRADING-BOT_GPT/futures/trading_bot.db:/home/tome/Documents/NEW_TRADING-BOT_GPT/futures/trading_bot.db:ro" \
  -v "/home/tome/Documents/NEW_TRADING-BOT_GPT/futures/signal_trace.json:/home/tome/Documents/NEW_TRADING-BOT_GPT/futures/signal_trace.json:ro" \
  --env-file "$ENV_FILE" \
  arima

echo "Done — http://localhost:8000   logs: docker logs -f arima"
