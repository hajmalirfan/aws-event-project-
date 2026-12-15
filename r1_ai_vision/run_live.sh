#!/usr/bin/env bash
# Single-camera live preview (webcam 0 by default).
#   ./run_live.sh
#   SOURCE=webcam:2 ./run_live.sh
#   SOURCE=stereo-split:robot ./run_live.sh --depth
set -euo pipefail
cd "$(dirname "$0")"
PY=python3
[[ -x venv/bin/python ]] && PY=venv/bin/python
exec "$PY" -u app.py --source "${SOURCE:-webcam}" "$@"
