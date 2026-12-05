#!/usr/bin/env bash
# Run locally. Sync project to a GPU host, train, pull best.pt back.
# Usage: bash tools/cloud/sync_and_train.sh <host> <port> [user]
set -euo pipefail
HOST="${1:?host required}"
PORT="${2:-22}"
USER_NAME="${3:-root}"
REMOTE="${REMOTE:-/root/autodl-tmp/PiPER-Digital-Twin}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

echo "[1/3] sync code/data/models -> $HOST:$REMOTE"
rsync -az --info=progress2 \
  --exclude uploads --exclude jobs --exclude outputs \
  --exclude docs --exclude '*.pyc' --exclude '__pycache__' \
  -e "ssh -p $PORT" \
  ./ "$USER_NAME@$HOST:$REMOTE/"

echo "[2/3] bootstrap + train on GPU"
ssh -p "$PORT" "$USER_NAME@$HOST" \
  "cd $REMOTE && bash tools/cloud/bootstrap_autodl.sh"

echo "[3/3] pull weights"
mkdir -p models/piper_keypoint
scp -P "$PORT" \
  "$USER_NAME@$HOST:$REMOTE/runs/round3/weights/best.pt" \
  models/piper_keypoint/round3.pt

echo "done: models/piper_keypoint/round3.pt"
