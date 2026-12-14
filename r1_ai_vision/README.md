# R1 AI Vision

Realtime **object + colour detection** on this Windows PC, with a camera layer
built so the laptop webcam can be swapped for the Unitree R1 head camera
without touching the detection code.

```
camera backend  ->  VisionPipeline  ->  detections + annotated frame
(webcam / file / LAN stream / R1)      (YOLO + HSV colour)
```

The camera contract is one method:

```python
frame = camera.read()   # BGR numpy array, or None if no frame is ready
```

Everything downstream only knows that.

## 1. Install

Python 3.10-3.12 is fine (3.11 recommended).

```powershell
cd r1_ai_vision
python -m venv venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
pip install -r requirements.txt

# optional, for object detection:
pip install ultralytics
```

`ultralytics` is optional on purpose. If it is missing, the app prints a note
and continues in colour-only mode instead of crashing.

## 2. Check it works (no hardware needed)

```powershell
python selftest.py
```

This tests colour thresholds, camera spec parsing and the full pipeline against
a synthetic source. Expected ending: `All checks passed.`

Then check your real camera:

```powershell
python app.py --list-cameras     # marks which indices actually show a picture
python camera_test.py            # live window, q to quit
```

Bare `--source webcam` probes the indices and picks the first one that returns a
real, detailed frame. This matters on Windows: index 0 is often a black or
"camera off" placeholder device, and the physical camera is index 1. Explicit
`webcam:N` skips the probe.

## 3. Run

The easiest way: **double-click `run_live.cmd`** in this folder. It opens the
live window on your local camera and keeps it on top of other windows.

Or from PowerShell:

```powershell
python app.py                                  # webcam 0 + YOLO + colour
python app.py --no-yolo                        # colour only (fast)
python app.py --source webcam:1                # second camera
python app.py --source video:clip.mp4          # recorded file
python app.py --source test                    # synthetic, no hardware
python app.py --record out.mp4                 # save annotated video
python app.py --json                          # machine-readable output
python app.py --headless --frames 100          # no window, stop after 100
python app.py --topmost --window-size 1280x720 # pinned, bigger preview
```

Press **q** or Esc in the preview window to stop. If the window opens behind
other apps, Alt-Tab to **R1 AI Vision**.

Console output (logged once per `--log-interval`, default 1s):

```
--- frame 87 | 24.1 FPS
    Object: bottle      | Colour: Red      | Confidence: 0.94
    Object: cup         | Colour: Blue     | Confidence: 0.89
```

When YOLO is off or finds nothing, it falls back to the dominant colour of the
whole frame, so the app still says something useful.

Useful flags: `--conf 0.5` (stricter), `--imgsz 416` (faster), `--min-color 0.2`
(less colour false-positives).

## 4. Switch to the Unitree R1 camera

Nothing in the detection code changes. Only the source switch changes.

```powershell
$env:UNITREE_ROBOT_IP="192.168.123.161"     # your real R1 IP
$env:UNITREE_AES_KEY="your_32_char_key"     # never commit this
$env:UNITREE_ROBOT="R1"

pip install "unitree-webrtc-sdk[video]"
python app.py --source robot
```

The R1 path uses `unitree_webrtc_sdk` → `RobotConnection` → `VideoStream`,
whose `Read()` returns a BGR frame. That SDK is imported lazily, so a machine
without it still runs the webcam path.

Notes for this machine specifically:

- `unitree_sdk2py` is installed locally (`C:\Users\kingh\Downloads\unitree_sdk2_python`),
  but its `r1` package only contains **loco** (movement) — there is no R1 video
  module in it. Video for R1 comes from the WebRTC SDK or an RTSP/MJPEG bridge.
- If the WebRTC SDK fails on Windows (native PyAV/WebRTC wheels sometimes do),
  use the Ubuntu PC2 bridge instead and point the app at it:

```powershell
$env:R1_STREAM_URL="http://192.168.1.20:8080/video"
python app.py --source robot        # auto-falls back to the stream
```

or explicitly:

```powershell
python app.py --source stream:http://192.168.1.20:8080/video
python app.py --source stream:rtsp://192.168.1.20:8554/cam
```

### Ubuntu bridge sketch

Either run the same `app.py` on PC2 with `--source robot`, or relay frames with
OpenCV's MJPEG server so Windows needs no Unitree packages at all:

```python
# ubuntu: mjpeg_bridge.py  (sketch)
import cv2
cap = cv2.VideoCapture("rtsp://<r1-ip>/stream")   # or the SDK VideoStream
while True:
    ok, frame = cap.read()
    if not ok:
        continue
    cv2.imshow("bridge", frame)
    if cv2.waitKey(1) & 0xFF == ord("q"):
        break
```

For production, use `ffmpeg -f v4l2 -i /dev/video0 -listen 1 -f mjpeg http://0.0.0.0:8080/video`
or an RTSP relay, then run `--source stream:...` on Windows.

## 5. Colour detection

HSV ranges live in `vision/colors.py`:

| Colour | Hue range (OpenCV 0-179) |
| ------ | ------------------------ |
| Red    | 0-10 and 170-180         |
| Orange | 11-24                    |
| Yellow | 25-34                    |
| Green  | 35-85                    |
| Blue   | 90-130                   |
| Purple | 131-165                  |

A colour must cover `--min-color` (default 12%) of the object box before it is
reported, otherwise the result is `Unknown`. Lighting, white balance, glossy
surfaces and coloured backgrounds all affect this — tune the ranges in one
place, they are used everywhere.

## 6. Files

```
r1_ai_vision/
  app.py              main realtime app (CLI)
  camera_test.py      minimal live-feed check
  selftest.py         offline tests, no camera needed
  requirements.txt
  vision/
    cameras.py        webcam / video / stream / R1 / synthetic backends + factory
    colors.py         HSV ranges, masks, dominant colour
    detector.py       YOLO wrapper (optional import) + ROI crop
    pipeline.py       frame -> detections -> annotated frame
```

## 7. Troubleshooting

| Problem | Check |
| ------- | ----- |
| `Could not open webcam 0` | Windows Settings → Privacy → Camera; close Teams/Zoom/Camera app; try `--source webcam:1` |
| Black first frames | Normal while auto-exposure settles; the app skips 5 warm-up frames |
| `Ultralytics is not installed` | `pip install ultralytics`, or keep using `--no-yolo` |
| Model download stalls | Pre-download `yolo11n.pt` into the project folder and pass `--model yolo11n.pt` |
| `Unitree WebRTC SDK is not installed` | `pip install "unitree-webrtc-sdk[video]"`, or use the bridge |
| Robot auth/connection error | `UNITREE_ROBOT_IP`, `UNITREE_AES_KEY`, same subnet, robot camera service running |
| Low FPS | `--imgsz 416`, `--no-yolo`, or run YOLO on the GPU build of PyTorch |
| Colours wrong indoors | Raise `--min-color`, add light, or tighten the HSV ranges |
| Nothing detected | YOLO only knows its 80 pretrained classes; custom objects need training |

## 8. AES key safety

The key is read from `UNITREE_AES_KEY` only. Do not put it in source, a
notebook, a screenshot or a commit. `RobotCamera(ip=..., aes_key=...)` exists
for one-off scripts, not for anything you share.
