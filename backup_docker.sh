#!/usr/bin/env bash
# Snapshot arima runtime state: DB (consistent via sqlite .backup), bot state, secrets.
# Usage: bash backup_docker.sh [dest_dir]   (default ~/arima-backups/<timestamp>)
set -euo pipefail

DATA="/run/media/tome/DISK24/arima-data"
STATE="/run/media/tome/DISK24/arima-state"
ENV_FILE="$HOME/arima.env"
DEST="${1:-$HOME/arima-backups/$(date +%Y%m%d-%H%M%S)}"

mkdir -p "$DEST"

# Consistent SQLite snapshot — safe while the app is running.
sqlite3 "$DATA/app.db" ".backup '$DEST/app.db'"

# Bot/ML state + secrets
rsync -a "$STATE/" "$DEST/state/"
# Learned ML model weights (river online learners)
[ -d "$DATA/ml_models" ] && rsync -a "$DATA/ml_models/" "$DEST/ml_models/"
cp "$ENV_FILE" "$DEST/arima.env"
chmod 600 "$DEST/arima.env"

# Keep only the last 14 snapshots
ls -1dt "$HOME"/arima-backups/*/ 2>/dev/null | tail -n +15 | xargs -r rm -rf

echo "Backup written to $DEST"
echo "Move/copy this folder somewhere off DISK24 (USB, cloud drive) for real safety."
