#!/usr/bin/env bash
# One-time setup for Ubuntu 22.04 / 24.04 (also works on other Debian-based
# distributions). Run from anywhere:  bash setup_ubuntu.sh
set -euo pipefail
cd "$(dirname "$0")"

sudo apt-get update
sudo apt-get install -y python3 python3-venv python3-pip v4l-utils \
  libgl1 libglib2.0-0 ffmpeg

python3 -m venv venv
# shellcheck disable=SC1091
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install ultralytics                     # YOLO object detection

# Optional: Unitree R1 head camera over WebRTC (native wheels vary by distro).
# pip install "unitree-webrtc-sdk[video]"

# Allow the camera devices without sudo. Log out and back in afterwards.
if ! id -nG "$USER" | grep -qw video; then
  sudo usermod -aG video "$USER"
  echo "Added $USER to the 'video' group - log out and back in, then run:"
else
  echo "Camera permissions already configured. Start with:"
fi
echo "  source venv/bin/activate"
echo "  ./run_stereo.sh"
