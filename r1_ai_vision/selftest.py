"""Offline self-test - no camera, no internet, no robot required.

    python selftest.py

Verifies colour classification, camera spec parsing and the full pipeline on
the synthetic source. Run it after installing, and after any edit here.
"""

from __future__ import annotations

import sys

import numpy as np

from vision.cameras import SyntheticCamera, create_camera
from vision.colors import detect_dominant_color
from vision.detector import Detection, ObjectDetector
from vision.pipeline import VisionPipeline

failures: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    status = "PASS" if condition else "FAIL"
    print(f"[{status}] {name}{f' - {detail}' if detail else ''}")
    if not condition:
        failures.append(name)


def solid(bgr: tuple[int, int, int], size: int = 120) -> np.ndarray:
    image = np.zeros((size, size, 3), dtype=np.uint8)
    image[:] = bgr
    return image


print("1. Colour detection")
for expected, bgr in [
    ("Red", (30, 30, 220)),
    ("Green", (40, 170, 40)),
    ("Blue", (220, 40, 40)),
    ("Yellow", (30, 220, 220)),
    ("Orange", (40, 140, 240)),
    ("Red", (20, 20, 80)),        # dim / shadowed red
    ("Blue", (90, 50, 40)),       # dark navy
    ("Yellow", (30, 150, 150)),   # dull yellow
    ("Green", (30, 90, 30)),      # dark green
]:
    got, coverage = detect_dominant_color(solid(bgr))
    check(f"{expected} patch -> {expected}", got == expected, f"got {got} ({coverage:.0%})")

for bgr in [(20, 20, 20), (235, 235, 235), (128, 128, 128), (200, 220, 235)]:
    got, _ = detect_dominant_color(solid(bgr))
    check(f"{bgr} neutral -> Unknown", got == "Unknown", f"got {got}")

print("\n2. Colour smoothing")
pipeline = VisionPipeline(detector=None)
detection = Detection(label="mug", confidence=0.9, box=(0, 0, 10, 10))
for seen in ("Red", "Red", "Unknown"):
    detection.color = seen
    pipeline._stabilize([detection])
check("majority vote keeps Red", detection.color == "Red", detection.color)

print("\n3. Camera specs")

for spec, expected_type in [
    ("webcam", "WebcamCamera"),
    ("1", "WebcamCamera"),
    ("webcam:2", "WebcamCamera"),
    ("test", "SyntheticCamera"),
    ("synthetic", "SyntheticCamera"),
    ("video:clip.mp4", "VideoFileCamera"),
    ("stream:rtsp://192.168.1.20:8554/cam", "StreamCamera"),
    ("robot", "RobotCamera"),
    ("stereo", "StereoCamera"),
    ("stereo:test,test", "StereoCamera"),
    ("stereo-split:test", "StereoCamera"),
    ("device:/dev/video0", "WebcamCamera"),
]:
    camera = create_camera(spec)
    check(f"create_camera({spec!r})", type(camera).__name__ == expected_type,
          type(camera).__name__)

try:
    create_camera("nonsense")
    check("bad spec raises", False)
except ValueError:
    check("bad spec raises ValueError", True)

print("\n4. Pipeline on synthetic frames")
source = SyntheticCamera(width=640, height=480)
pipeline = VisionPipeline(detector=None, min_color_coverage=0.12)
for _ in range(40):
    result = pipeline.process(source.read())
check("frames are 480x640x3", result.frame.shape == (480, 640, 3),
      str(result.frame.shape))
check("no YOLO -> no detections", not result.detections)

# Objects are small, so whole-frame dominance stays Unknown by design. The real
# detection path crops each object box and classifies that - test it directly.
for ball in source.balls:
    x, y, r = int(ball["x"]), int(ball["y"]), int(ball["r"])
    roi = source.read()[y - r : y + r, x - r : x + r]
    got, coverage = detect_dominant_color(roi, 0.12)
    check(f"ball ROI -> {ball['name']}", got == ball["name"],
          f"got {got} ({coverage:.0%})")

print("\n5. Stereo / binocular")
with create_camera("stereo:test,test") as stereo:
    pair = stereo.read_pair()
check("stereo returns two frames", pair is not None)
left, right = pair
check("left + right are 480x640", left.shape == right.shape == (480, 640, 3),
      str(left.shape))
depth = stereo.depth_map(left, right)
check("depth map matches frame", depth.shape == left.shape, str(depth.shape))

with create_camera("stereo-split:test") as split_stereo:
    pair = split_stereo.read_pair()
check("side-by-side split", pair is not None)
left, right = pair
check("split halves are 480x320", left.shape == right.shape == (480, 320, 3),
      f"{left.shape} / {right.shape}")

print("\n6. YOLO availability")
detector = ObjectDetector().load()
if detector.available:
    frame = source.read()
    detections = detector.detect(frame)
    check("model loaded and ran", True, f"{len(detections)} detections on test frames")
else:
    print(f"[SKIP] {detector.error}")
    print("       (This is fine: colour mode works without it.)")

print()
if failures:
    print(f"FAILED {len(failures)} check(s): {', '.join(failures)}")
    sys.exit(1)

print("All checks passed.")
