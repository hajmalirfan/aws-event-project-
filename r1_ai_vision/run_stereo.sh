#!/usr/bin/env bash
# Binocular preview on Ubuntu: left | right | depth.
#
# Defaults are /dev/video0 and /dev/video2 (many laptops expose a metadata
# node at /dev/video1). Override with LEFT / RIGHT:
#   LEFT=webcam:0 RIGHT=webcam:4 ./run_stereo.sh
#   LEFT=device:/dev/video0 RIGHT=device:/dev/video4 ./run_stereo.sh
#   DEPTH=0 ./run_stereo.sh                  # side-by-side only, no depth
#   LEFT=stream:http://PC2:8080/left \
#   RIGHT=stream:http://PC2:8080/right ./run_stereo.sh
#
# For a single side-by-side R1 stream:
#   python3 app.py --source stereo-split:robot --depth
set -euo pipefail
cd "$(dirname "$0")"

PY=python3
[[ -x venv/bin/python ]] && PY=venv/bin/python

LEFT="${LEFT:-webcam:0}"
RIGHT="${RIGHT:-webcam:2}"
args=(--source stereo --left "$LEFT" --right "$RIGHT")
if [[ "${DEPTH:-1}" != "0" ]]; then
  args+=(--depth)
fi
exec "$PY" -u app.py "${args[@]}" "$@"
