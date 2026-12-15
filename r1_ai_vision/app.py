"""R1 AI Vision - realtime object + colour detection.

Runs on Windows or Ubuntu with a webcam, and on the Unitree R1 with its head
camera or a binocular rig. Swap --source and nothing else changes.

Examples
--------
    python app.py                          # webcam, YOLO + colour
    python app.py --no-yolo                # colour only, fast
    python app.py --source test            # no hardware needed
    python app.py --source webcam:1        # second camera
    python app.py --source video:demo.mp4  # recorded clip
    python app.py --source robot           # Unitree R1 head camera
    python app.py --source stream:http://192.168.1.20:8080/video
    python app.py --source stereo --left webcam:0 --right webcam:2 --depth
    python app.py --source stereo-split:robot --depth
    python app.py --list-cameras           # which webcams exist
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

from vision.cameras import CameraError, create_camera, list_webcams
from vision.detector import ObjectDetector
from vision.pipeline import VisionPipeline

WINDOW_NAME = "R1 AI Vision"


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Realtime object + colour detection (webcam or Unitree R1)."
    )
    parser.add_argument("--source", default="webcam",
                        help="webcam | webcam:N | stereo | stereo:0,2 | stereo-split:robot | video:file | stream:url | robot | test")
    parser.add_argument("--left", default="webcam:0", help="stereo left source (with --source stereo)")
    parser.add_argument("--right", default="webcam:1", help="stereo right source (with --source stereo)")
    parser.add_argument("--model", default="yolo11n.pt", help="YOLO weights file")
    parser.add_argument("--no-yolo", action="store_true", help="colour detection only")
    parser.add_argument("--conf", type=float, default=0.4, help="YOLO confidence floor")
    parser.add_argument("--imgsz", type=int, default=640, help="YOLO input size")
    parser.add_argument("--min-color", type=float, default=0.12,
                        help="minimum colour coverage inside a box (0.0-1.0)")
    parser.add_argument("--depth", action="store_true",
                        help="show a stereo disparity map (needs a stereo source)")
    parser.add_argument("--num-disparities", type=int, default=64,
                        help="stereo SGBM disparity levels, multiple of 16")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=720)
    parser.add_argument("--frames", type=int, default=0, help="stop after N frames")
    parser.add_argument("--headless", action="store_true", help="no preview window (CI / SSH)")
    parser.add_argument("--topmost", action="store_true",
                        help="keep the preview window above other windows (good for demos)")
    parser.add_argument("--window-size", default="960x540",
                        help="preview window size, e.g. 960x540 ('auto' also works)")
    parser.add_argument("--record", metavar="PATH", help="save annotated video")
    parser.add_argument("--json", action="store_true", help="print results as JSON lines")
    parser.add_argument("--log-interval", type=float, default=1.0,
                        help="seconds between console result lines")
    parser.add_argument("--list-cameras", action="store_true", help="probe local webcams and exit")
    return parser.parse_args(argv)


def make_detector(args: argparse.Namespace) -> ObjectDetector | None:
    if args.no_yolo:
        print("[vision] YOLO disabled (--no-yolo); colour detection only.")
        return None

    print(f"[vision] Loading {args.model} ...")
    started = time.monotonic()
    detector = ObjectDetector(model=args.model, conf=args.conf, imgsz=args.imgsz).load()
    if not detector.available:
        print(f"[vision] {detector.error}")
        print("[vision] Continuing with colour detection only.")
        return None
    print(f"[vision] Model ready in {time.monotonic() - started:.1f}s")
    return detector


def create_preview_window(args: argparse.Namespace) -> None:
    """Create/resize the preview window, optionally pinned above other apps."""
    cv2.namedWindow(WINDOW_NAME, cv2.WINDOW_NORMAL)

    size = (args.window_size or "").lower()
    if size != "auto":
        try:
            width, height = (int(part) for part in size.split("x", 1))
            cv2.resizeWindow(WINDOW_NAME, width, height)
        except ValueError:
            print(f"[vision] Ignoring --window-size {args.window_size!r}")

    if args.topmost:
        try:
            cv2.setWindowProperty(WINDOW_NAME, cv2.WND_PROP_TOPMOST, 1)
            print("[vision] Requested always-on-top preview (best effort).")
        except Exception as exc:
            print(f"[vision] Could not pin window: {exc}")


def print_cameras() -> int:
    cams = list_webcams()
    if not cams:
        print("[vision] No webcam answered. Check Windows camera privacy settings.")
        return 1
    for cam in cams:
        status = "live" if cam["live"] else "no real image (black / camera-off placeholder)"
        print(
            f"[vision] webcam:{cam['index']}  {cam['resolution']:<9} "
            f"brightness {cam['mean_brightness']:>5}  detail {cam['detail']:>5}  {status}"
        )
    live = [c["index"] for c in cams if c["live"]]
    if live:
        print(f"[vision] Use --source webcam:{live[0]} (or just --source webcam).")
    else:
        print("[vision] No live camera found. Close other camera apps and retry.")
    return 0


def log_result(result, frame_count: int, as_json: bool) -> None:
    if as_json:
        print(json.dumps({
            "fps": round(result.fps, 1),
            "detections": [
                {
                    "label": d.label,
                    "color": d.color,
                    "confidence": round(d.confidence, 3),
                    "box": list(d.box),
                }
                for d in result.detections
            ],
            "dominant_color": result.dominant_color,
        }))
        return
    print(f"--- frame {frame_count} | {result.fps:.1f} FPS")
    for line in result.summary_lines():
        print(f"    {line}")


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.list_cameras:
        return print_cameras()

    detector = make_detector(args)
    pipeline = VisionPipeline(detector=detector, min_color_coverage=args.min_color)

    try:
        camera = create_camera(
            args.source,
            width=args.width,
            height=args.height,
            ip=None,
            left=args.left,
            right=args.right,
        )
    except (ValueError, CameraError) as exc:
        print(f"[camera] {exc}", file=sys.stderr)
        return 2

    is_stereo = hasattr(camera, "read_pair")
    if args.depth and not is_stereo:
        print("[vision] --depth needs a stereo source; ignoring it.")

    writer: cv2.VideoWriter | None = None
    record_path = Path(args.record) if args.record else None
    frame_count = dropped = 0
    last_log = 0.0

    print(f"[camera] Opening {args.source} ...")
    try:
        with camera:
            hint = "" if args.headless else "  Press 'q' to quit."
            print(f"[camera] {camera.describe()} ready.{hint}")
            if not args.headless:
                create_preview_window(args)

            while True:
                pair = camera.read_pair() if is_stereo else None
                frame = None if is_stereo else camera.read()
                if (is_stereo and pair is None) or (not is_stereo and frame is None):
                    dropped += 1
                    if dropped == 1:
                        print("[camera] Waiting for a frame ...")
                    if dropped > 300:  # give up instead of hanging forever
                        print("[camera] No frames received. Stopping.", file=sys.stderr)
                        return 3
                    time.sleep(0.01)
                    continue
                dropped = 0

                left = pair[0] if is_stereo else frame
                result = pipeline.process(left)
                frame_count += 1

                now = time.monotonic()
                if now - last_log >= args.log_interval:
                    last_log = now
                    log_result(result, frame_count, args.json)

                # Detect on the left frame, then show left | right (| depth).
                view = result.frame
                if is_stereo and (not args.headless or record_path is not None):
                    right = pair[1]
                    if right.shape[0] != result.frame.shape[0]:
                        right = cv2.resize(
                            right, (right.shape[1], result.frame.shape[0])
                        )
                    panels = [result.frame, right]
                    if args.depth:
                        panels.append(
                            camera.depth_map(left, right, args.num_disparities)
                        )
                    view = np.hstack(panels)

                if record_path is not None:
                    if writer is None:
                        height, width = view.shape[:2]
                        writer = cv2.VideoWriter(
                            str(record_path),
                            cv2.VideoWriter_fourcc(*"mp4v"),
                            20.0,
                            (width, height),
                        )
                        if not writer.isOpened():
                            print(f"[record] Could not open {record_path} for writing",
                                  file=sys.stderr)
                            writer = record_path = None
                    if writer is not None:
                        writer.write(view)

                if not args.headless:
                    cv2.imshow(WINDOW_NAME, view)
                    if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                        break

                if args.frames and frame_count >= args.frames:
                    print(f"[vision] Reached {args.frames} frames. Stopping.")
                    break

    except CameraError as exc:
        print(f"[camera] {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\n[vision] Interrupted by user.")
    finally:
        if writer is not None:
            writer.release()
            print(f"[record] Saved {record_path}")
        if not args.headless:
            cv2.destroyAllWindows()

    print(f"[vision] Done. {frame_count} frames processed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
