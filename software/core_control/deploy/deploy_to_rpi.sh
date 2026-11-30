#!/usr/bin/env bash
# Transfer core_control runtime, exported NCNN model, and pure-NumPy RL policy to Raspberry Pi Zero 2 W.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
CORE_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
REPO_ROOT="$(cd "$CORE_DIR/../.." && pwd)"

MODEL_DIR="$CORE_DIR/models/yolo11n_ncnn_model"
MODEL_EXPLICIT=false
POLICY_FILE="$REPO_ROOT/software/ai_training/policies/nav_dqn_salon.json"
REMOTE_DIR="robot_autonomo"
DRY_RUN=false
TARGET=""

usage() {
  cat <<EOF
Usage: $0 <user@pi-host> [options]

Options:
  --model-dir <path>    Exported NCNN directory (must contain model.ncnn.param & .bin)
  --policy <path>       Pure-NumPy RL policy JSON (default: software/ai_training/policies/nav_dqn_salon.json)
  --remote-dir <name>   Target directory inside remote \$HOME (default: robot_autonomo)
  --dry-run             Preview rsync transfers without modifying remote host
  -h, --help            Show this help message
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --model-dir)
      MODEL_DIR="$2"
      MODEL_EXPLICIT=true
      shift 2
      ;;
    --policy)
      POLICY_FILE="$2"
      shift 2
      ;;
    --remote-dir)
      REMOTE_DIR="$2"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=true
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    -*)
      echo "[ERROR] Unknown flag: $1" >&2
      usage
      exit 1
      ;;
    *)
      if [ -z "$TARGET" ]; then
        TARGET="$1"
      else
        echo "[ERROR] Unexpected positional argument: $1" >&2
        exit 1
      fi
      shift
      ;;
  esac
done

if [ -z "$TARGET" ]; then
  usage
  exit 1
fi

if [ ! -f "$POLICY_FILE" ]; then
  echo "[ERROR] RL policy not found: $POLICY_FILE" >&2
  echo "  Train it first: python software/ai_training/training/train_salon_nav_rl.py" >&2
  exit 1
fi

HAS_MODEL=false
if [ -d "$MODEL_DIR" ] && [ -f "$MODEL_DIR/model.ncnn.param" ] && [ -f "$MODEL_DIR/model.ncnn.bin" ]; then
  HAS_MODEL=true
elif [ "$MODEL_EXPLICIT" = true ]; then
  echo "[ERROR] Invalid NCNN model directory: $MODEL_DIR (missing model.ncnn.param or model.ncnn.bin)" >&2
  exit 1
else
  echo "[WARN] Default NCNN model not found at $MODEL_DIR."
  echo "       Export it with: python software/ai_training/training/03_optimize_export.py --weights yolo11n.pt --format ncnn --imgsz 256 --output-dir $MODEL_DIR"
  echo "       Proceeding with core_control + RL policy only."
fi

RSYNC_OPTS=(-avz --delete)
if [ "$DRY_RUN" = true ]; then
  RSYNC_OPTS+=(--dry-run)
fi

echo "[1/4] Ensuring remote directories on $TARGET:~/$REMOTE_DIR ..."
if [ "$DRY_RUN" = false ]; then
  ssh "$TARGET" "mkdir -p ~/$REMOTE_DIR/core_control ~/$REMOTE_DIR/models/yolo11n_ncnn_model ~/$REMOTE_DIR/policies ~/$REMOTE_DIR/deploy"
fi

echo "[2/4] Syncing software/core_control/ ..."
rsync "${RSYNC_OPTS[@]}" \
  --exclude '__pycache__/' \
  --exclude '*.pyc' \
  --exclude '.pytest_cache/' \
  --exclude 'tests/' \
  --exclude 'models/' \
  --exclude 'deploy/' \
  "$CORE_DIR/" "$TARGET:~/$REMOTE_DIR/core_control/"

echo "[3/4] Syncing deploy helpers and RL policy ($POLICY_FILE) ..."
rsync "${RSYNC_OPTS[@]}" "$SCRIPT_DIR/" "$TARGET:~/$REMOTE_DIR/deploy/"
POLICY_RSYNC_OPTS=(-avz)
if [ "$DRY_RUN" = true ]; then
  POLICY_RSYNC_OPTS+=(--dry-run)
fi
rsync "${POLICY_RSYNC_OPTS[@]}" "$POLICY_FILE" "$TARGET:~/$REMOTE_DIR/policies/nav_dqn_salon.json"

if [ "$HAS_MODEL" = true ]; then
  echo "[4/4] Syncing NCNN vision model ($MODEL_DIR) ..."
  rsync "${RSYNC_OPTS[@]}" "$MODEL_DIR/" "$TARGET:~/$REMOTE_DIR/models/yolo11n_ncnn_model/"
else
  echo "[4/4] Skipping NCNN vision model sync (not exported yet)."
fi

cat <<EOF

[DONE] Transfer finished. Next steps on the Raspberry Pi ($TARGET):
  ssh $TARGET
  chmod +x ~/$REMOTE_DIR/deploy/setup_rpi.sh
  ~/$REMOTE_DIR/deploy/setup_rpi.sh
  ~/$REMOTE_DIR/.venv_robot/bin/python ~/$REMOTE_DIR/core_control/robot_runtime.py \\
    --map ~/$REMOTE_DIR/core_control/maps/salon_4x4.json \\
    --model ~/$REMOTE_DIR/models/yolo11n_ncnn_model --imgsz 256 \\
    --nav-mode hybrid --nav-policy ~/$REMOTE_DIR/policies/nav_dqn_salon.json \\
    --port-uart /dev/serial0
EOF
