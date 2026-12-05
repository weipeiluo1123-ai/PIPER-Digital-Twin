#!/usr/bin/env bash
# Run on a fresh AutoDL instance after the project has been synced.
# It is intentionally idempotent: existing datasets/runs are not overwritten.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
PYTHON="${PYTHON_BIN:-/root/miniconda3/bin/python}"
if [ ! -x "$PYTHON" ]; then PYTHON="python3"; fi

echo "[0/5] project: $ROOT"
echo "[1/5] GPU:"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader || true
"$PYTHON" -c "import torch; print('torch', torch.__version__, 'cuda', torch.cuda.is_available())" 2>/dev/null || true

echo "[2/5] dependencies"
"$PYTHON" -m pip install -q ultralytics==8.3.0 opencv-python-headless pybullet

echo "[3/5] synthetic data"
if [ ! -f /root/autodl-tmp/synth_5k/data.yaml ]; then
  "$PYTHON" training/generate_synth.py --out /root/autodl-tmp/synth_5k --num 5000 --workers 32
else
  echo "  exists: /root/autodl-tmp/synth_5k"
fi

echo "[4/5] real labels from 16 tracks"
if [ ! -f /root/autodl-tmp/piper_final/data.yaml ]; then
  rm -rf /root/autodl-tmp/piper_final
  cp -a /root/autodl-tmp/synth_5k /root/autodl-tmp/piper_final
  "$PYTHON" training/add_library_labels.py --dataset /root/autodl-tmp/piper_final --repeat 5 --val-ids ""
else
  echo "  exists: /root/autodl-tmp/piper_final"
fi

echo "[5/5] train (override with EPOCHS=...)"
EPOCHS="${EPOCHS:-15}"
BASE="${BASE_WEIGHTS:-models/piper_keypoint/round1.pt}"
if [ ! -f "$BASE" ]; then BASE="training/piper-pose.yaml"; fi
"$PYTHON" training/train.py \
  --data /root/autodl-tmp/piper_final/data.yaml \
  --model "$BASE" \
  --epochs "$EPOCHS" --batch 32 --workers 8 --name round3

echo "done: runs/round3/weights/best.pt"
