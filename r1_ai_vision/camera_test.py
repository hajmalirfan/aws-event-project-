"""Minimal camera check - run this before the full AI app.

    python camera_test.py              # webcam 0
    python camera_test.py --source test
    python camera_test.py --source robot

Shows the live feed with resolution and FPS. Press 'q' or Esc to quit.
"""

from __future__ import annotations

import argparse
import time

import cv2

from vision.cameras import CameraError, create_camera


def main() -> int:
    parser = argparse.ArgumentParser(description="Check a camera feed.")
    parser.add_argument("--source", default="webcam")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    args = parser.parse_args()

    try:
        with create_camera(args.source, width=args.width, height=args.height) as camera:
            print(f"Connected: {camera.describe()}")
            print("Press 'q' or Esc to stop.")

            last = time.monotonic()
            fps = 0.0
            while True:
                frame = camera.read()
                if frame is None:
                    continue

                height, width = frame.shape[:2]
                now = time.monotonic()
                if now > last:
                    fps = 0.9 * fps + 0.1 * (1.0 / (now - last)) if fps else 1.0 / (now - last)
                last = now

                cv2.putText(
                    frame,
                    f"{width}x{height}  {fps:4.1f} FPS  ({args.source})",
                    (12, height - 14),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.55,
                    (0, 255, 0),
                    1,
                    cv2.LINE_AA,
                )
                cv2.imshow("Camera test", frame)
                if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                    break
    except CameraError as exc:
        print(f"Camera error: {exc}")
        return 1
    except KeyboardInterrupt:
        pass
    finally:
        cv2.destroyAllWindows()

    print("Camera stopped.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
