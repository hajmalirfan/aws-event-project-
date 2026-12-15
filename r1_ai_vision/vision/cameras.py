"""Camera backends behind one tiny interface.

Read a frame with ``camera.read()``; you get a BGR ``numpy`` array, or ``None``
when no frame is ready yet. That is the whole contract, so the webcam, a video
file, a LAN stream and the R1 head camera are interchangeable.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Optional

import cv2
import numpy as np


class CameraError(RuntimeError):
    """Camera could not be opened, or the connection died."""


class CameraSource:
    """Base class for every frame source."""

    def open(self) -> "CameraSource":
        return self

    def read(self) -> Optional[np.ndarray]:
        """Latest BGR frame, or None if this cycle produced nothing."""
        raise NotImplementedError

    def release(self) -> None:
        """Free the device / close the connection. Safe to call twice."""

    def describe(self) -> str:
        return type(self).__name__

    def __enter__(self) -> "CameraSource":
        return self.open()

    def __exit__(self, *exc_info) -> None:
        self.release()


class _OpenCVCamera(CameraSource):
    """Shared OpenCV plumbing for webcams, video files and network streams."""

    def __init__(self) -> None:
        self._cap: Optional[cv2.VideoCapture] = None

    def _open_capture(self, target, backend: int = cv2.CAP_ANY, name: str = "camera") -> None:
        cap = cv2.VideoCapture(target, backend)
        if not cap.isOpened():
            cap.release()
            raise CameraError(
                f"Could not open {name} ({target!r}). "
                "Is it connected, and is another app using it?"
            )
        self._cap = cap

    def read(self) -> Optional[np.ndarray]:
        if self._cap is None:
            raise CameraError("Camera is not open. Call open() first.")
        ok, frame = self._cap.read()
        return frame if ok else None

    def release(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None


class WebcamCamera(_OpenCVCamera):
    """Local USB / built-in camera.

    ``index=None`` means "auto": probe the available indices and use the first
    one that returns a real, non-black frame. A string (e.g. ``/dev/video2``)
    opens that device node directly, which is useful on Ubuntu.
    """

    def __init__(self, index: int | str | None = 0, width: int = 1280, height: int = 720, fps: int = 30) -> None:
        super().__init__()
        self.index = index
        self.width = width
        self.height = height
        self.fps_target = fps

    def open(self) -> "WebcamCamera":
        if self.index is None:
            self.index = pick_webcam()
            print(
                f"[camera] Auto-selected webcam {self.index} "
                "(lower indices were black or empty)."
            )

        # DirectShow on Windows, V4L2 on Linux: both open faster than the
        # generic backend and avoid multi-second stalls on missing devices.
        if os.name == "nt":
            backend = cv2.CAP_DSHOW
            if os.getenv("R1VISION_WEBCAM_BACKEND", "").upper() == "MSMF":
                backend = cv2.CAP_MSMF
        else:
            backend = getattr(cv2, "CAP_V4L2", cv2.CAP_ANY)
            if os.getenv("R1VISION_WEBCAM_BACKEND", "").upper() == "ANY":
                backend = cv2.CAP_ANY

        self._open_capture(self.index, backend, name=f"camera {self.index}")
        assert self._cap is not None
        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self._cap.set(cv2.CAP_PROP_FPS, self.fps_target)
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        # First frames are often black while auto-exposure settles.
        for _ in range(5):
            self._cap.read()
        return self

    def describe(self) -> str:
        if self._cap is None:
            return f"webcam {self.index} (closed)"
        w = int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        return f"webcam {self.index} ({w}x{h})"


class VideoFileCamera(_OpenCVCamera):
    """Recorded clip, handy for repeatable demos and offline testing."""

    def __init__(self, path: str, loop: bool = False) -> None:
        super().__init__()
        self.path = path
        self.loop = loop

    def open(self) -> "VideoFileCamera":
        self._open_capture(self.path, name="video file")
        return self

    def read(self) -> Optional[np.ndarray]:
        frame = super().read()
        if frame is None and self.loop and self._cap is not None:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            frame = super().read()
        return frame

    def describe(self) -> str:
        return f"video file {self.path}"


class StreamCamera(_OpenCVCamera):
    """RTSP / HTTP(MJPEG) stream over the LAN (the Ubuntu PC2 bridge)."""

    def __init__(self, url: str, timeout_seconds: float = 5.0) -> None:
        super().__init__()
        self.url = url
        self.timeout_seconds = timeout_seconds

    def open(self) -> "StreamCamera":
        if self.url.lower().startswith("rtsp://"):
            os.environ.setdefault(
                "OPENCV_FFMPEG_CAPTURE_OPTIONS",
                f"rtsp_transport;tcp|stimeout;{int(self.timeout_seconds * 1_000_000)}",
            )
        self._open_capture(self.url, name="stream")
        assert self._cap is not None
        self._cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        return self

    def describe(self) -> str:
        return f"network stream {self.url}"


class StereoCamera(CameraSource):
    """Binocular source: two cameras, or one side-by-side stereo frame.

    ``read()`` returns the two views combined horizontally, so the rest of the
    app keeps working unchanged. ``read_pair()`` gives the raw (left, right)
    frames for depth processing.
    """

    is_stereo = True

    def __init__(
        self,
        left: CameraSource,
        right: Optional[CameraSource] = None,
        split: bool = False,
    ) -> None:
        self.left_source = left
        self.right_source = right
        self.split = split or right is None
        self._matcher = None
        self._matcher_disparities = 0

    def open(self) -> "StereoCamera":
        self.left_source.open()
        if self.right_source is not None:
            try:
                self.right_source.open()
            except Exception:
                self.left_source.release()
                raise
        return self

    def read_pair(self) -> Optional[tuple[np.ndarray, np.ndarray]]:
        """Return ``(left, right)`` frames, or ``None`` if either is missing."""
        if self.right_source is None:
            frame = self.left_source.read()
            if frame is None:
                return None
            middle = frame.shape[1] // 2
            return frame[:, :middle], frame[:, middle : middle * 2]

        left = self.left_source.read()
        right = self.right_source.read()
        if left is None or right is None:
            return None
        return left, right

    def read(self) -> Optional[np.ndarray]:
        pair = self.read_pair()
        if pair is None:
            return None
        left, right = pair
        if right.shape[0] != left.shape[0]:
            right = cv2.resize(right, (right.shape[1], left.shape[0]))
        return np.hstack([left, right])

    def depth_map(
        self, left: np.ndarray, right: np.ndarray, num_disparities: int = 64
    ) -> np.ndarray:
        """Colourised disparity map (warm = near) from the left/right pair."""
        if right.shape[:2] != left.shape[:2]:
            right = cv2.resize(right, (left.shape[1], left.shape[0]))

        num_disparities = max(16, (int(num_disparities) // 16) * 16)
        # StereoSGBM requires numDisparities < image width.
        num_disparities = min(num_disparities, max(16, ((left.shape[1] - 1) // 16) * 16))
        if self._matcher is None or self._matcher_disparities != num_disparities:
            block = 5
            self._matcher = cv2.StereoSGBM_create(
                minDisparity=0,
                numDisparities=num_disparities,
                blockSize=block,
                P1=8 * 3 * block * block,
                P2=32 * 3 * block * block,
                disp12MaxDiff=1,
                uniquenessRatio=10,
                speckleWindowSize=100,
                speckleRange=2,
                mode=cv2.STEREO_SGBM_MODE_SGBM_3WAY,
            )
            self._matcher_disparities = num_disparities

        disparity = self._matcher.compute(
            cv2.cvtColor(left, cv2.COLOR_BGR2GRAY),
            cv2.cvtColor(right, cv2.COLOR_BGR2GRAY),
        ).astype(np.float32) / 16.0
        disparity = np.clip(disparity, 0, num_disparities)
        visual = cv2.normalize(disparity, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
        return cv2.applyColorMap(visual, cv2.COLORMAP_JET)

    def release(self) -> None:
        self.left_source.release()
        if self.right_source is not None:
            self.right_source.release()

    def describe(self) -> str:
        if self.right_source is None:
            return f"stereo split ({self.left_source.describe()})"
        return (
            f"stereo pair ({self.left_source.describe()} | "
            f"{self.right_source.describe()})"
        )


class RobotCamera(CameraSource):
    """Unitree R1 head camera over the community WebRTC SDK.

    Lazily imported so a PC without the SDK still runs the webcam path. If the
    SDK is unavailable and ``fallback_url`` is set, switches to a StreamCamera.
    """

    def __init__(
        self,
        robot: Optional[str] = None,
        ip: Optional[str] = None,
        aes_key: Optional[str] = None,
        timeout: float = 2.0,
        fallback_url: Optional[str] = None,
    ) -> None:
        self.robot = robot or os.getenv("UNITREE_ROBOT", "R1")
        self.ip = ip
        self.aes_key = aes_key
        self.timeout = timeout
        self.fallback_url = fallback_url
        self._conn = None
        self._stream = None
        self._stream_cm = None
        self._fallback: Optional[StreamCamera] = None

    def open(self) -> "RobotCamera":
        if self.ip:
            os.environ.setdefault("UNITREE_ROBOT_IP", self.ip)
        if self.aes_key:
            os.environ.setdefault("UNITREE_AES_KEY", self.aes_key)

        try:
            from unitree_webrtc_sdk import (  # type: ignore[import-not-found]
                ChannelFactoryInitialize,
                RobotConnection,
            )
            from unitree_webrtc_sdk.media import VideoStream  # type: ignore[import-not-found]
        except ImportError as exc:
            return self._open_fallback(
                "Unitree WebRTC SDK is not installed on this machine. "
                'Install it with:  pip install "unitree-webrtc-sdk[video]"',
                exc,
            )

        try:
            self._conn = RobotConnection.from_env(robot=self.robot).connect()
            ChannelFactoryInitialize(self._conn)
            self._stream_cm = VideoStream()
            self._stream = self._stream_cm.__enter__()
        except Exception as exc:  # SDK raises its own exception types
            self.release()
            return self._open_fallback(
                f"Could not open the {self.robot} camera over WebRTC "
                f"(check UNITREE_ROBOT_IP / UNITREE_AES_KEY): {exc}",
                exc,
            )
        return self

    def _open_fallback(self, message: str, exc: Exception) -> "RobotCamera":
        if not self.fallback_url:
            raise CameraError(
                message + "  Tip: set R1_STREAM_URL to use the Ubuntu bridge instead."
            ) from exc
        print(f"[camera] {message}")
        print(f"[camera] Falling back to network stream {self.fallback_url}")
        self._fallback = StreamCamera(self.fallback_url).open()
        return self

    def read(self) -> Optional[np.ndarray]:
        if self._fallback is not None:
            return self._fallback.read()
        if self._stream is None:
            raise CameraError("Robot camera is not open. Call open() first.")
        frame = self._stream.Read(timeout=self.timeout)
        if frame is None:
            return None
        if isinstance(frame, np.ndarray):
            return cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR) if frame.ndim == 2 else frame
        raise CameraError(f"Unexpected frame type from SDK: {type(frame)!r}")

    def release(self) -> None:
        if self._fallback is not None:
            self._fallback.release()
            self._fallback = None
        if self._stream_cm is not None:
            try:
                self._stream_cm.__exit__(None, None, None)
            finally:
                self._stream_cm = None
                self._stream = None
        if self._conn is not None:
            try:
                self._conn.close()
            finally:
                self._conn = None

    def describe(self) -> str:
        if self._fallback is not None:
            return self._fallback.describe()
        return f"{self.robot} head camera (WebRTC)"


class SyntheticCamera(CameraSource):
    """Offline test source: bouncing coloured balls, no hardware needed."""

    PALETTE = {
        "Red": (40, 40, 230),
        "Green": (60, 190, 60),
        "Blue": (230, 110, 40),
        "Yellow": (40, 210, 210),
    }

    def __init__(self, width: int = 640, height: int = 480, fps: int = 30) -> None:
        self.width = width
        self.height = height
        self.fps_target = fps
        rng = np.random.default_rng(7)
        self._balls = [
            {
                "name": name,
                "color": bgr,
                "x": float(rng.uniform(90, width - 90)),
                "y": float(rng.uniform(90, height - 90)),
                "vx": float(rng.choice([-3.5, -2.5, 2.5, 3.5])),
                "vy": float(rng.choice([-3.0, -2.0, 2.0, 3.0])),
                "r": 42,
            }
            for name, bgr in self.PALETTE.items()
        ]

    @property
    def balls(self) -> list[dict]:
        """Current ball positions - useful as ground truth in tests."""
        return [dict(ball) for ball in self._balls]

    def read(self) -> np.ndarray:
        frame = np.full((self.height, self.width, 3), 34, dtype=np.uint8)
        for ball in self._balls:
            ball["x"] += ball["vx"]
            ball["y"] += ball["vy"]
            if not ball["r"] <= ball["x"] <= self.width - ball["r"]:
                ball["vx"] *= -1
            if not ball["r"] <= ball["y"] <= self.height - ball["r"]:
                ball["vy"] *= -1
            cv2.circle(
                frame,
                (int(ball["x"]), int(ball["y"])),
                int(ball["r"]),
                ball["color"],
                -1,
                lineType=cv2.LINE_AA,
            )
        cv2.putText(
            frame,
            "SYNTHETIC TEST SOURCE",
            (14, self.height - 16),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            (190, 190, 190),
            1,
            cv2.LINE_AA,
        )
        return frame

    def describe(self) -> str:
        return "synthetic test source"


def create_camera(spec: str, **kwargs) -> CameraSource:
    """Build a camera from a short string.

    Accepted specs::

        webcam            -> first camera that actually returns frames
        webcam:1          -> that exact index (no probing)
        device:/dev/video2-> that Linux device node (same as webcam:/dev/video2)
        video:clip.mp4    -> recorded file (append "?loop" to repeat)
        stream:http://... -> RTSP / MJPEG URL
        robot             -> R1 over WebRTC (env-configured)
        test              -> synthetic source, no hardware
        stereo            -> two cameras (--left / --right, defaults 0 and 1)
        stereo:0,2        -> two explicit specs (indices, files, URLs, ...)
        stereo:robot      -> one side-by-side stereo frame, split in half
        stereo-split:test -> explicit side-by-side source
    """
    spec = (spec or "webcam").strip()
    if spec.isdigit():  # "0", "1", ...
        spec = f"webcam:{spec}"
    if spec.startswith("/dev/video"):
        spec = f"device:{spec}"

    kind, _, value = spec.partition(":")
    kind = kind.lower()

    if kind in {"webcam", "cam", "camera", "device", "dev"}:
        if kind in {"device", "dev"} and not value:
            raise ValueError("Use device:/dev/video0")
        index = int(value) if value.isdigit() else (value or None)
        return WebcamCamera(
            index=index,
            width=int(kwargs.get("width", 1280)),
            height=int(kwargs.get("height", 720)),
            fps=int(kwargs.get("fps", 30)),
        )

    if kind in {"stereo", "binocular", "stereo-split", "split-stereo"}:
        if kind in {"stereo-split", "split-stereo"}:
            return StereoCamera(create_camera(value, **kwargs), split=True)
        if value:
            if "," in value:
                left_spec, right_spec = value.split(",", 1)
                return StereoCamera(
                    create_camera(left_spec, **kwargs),
                    create_camera(right_spec, **kwargs),
                )
            return StereoCamera(create_camera(value, **kwargs), split=True)
        return StereoCamera(
            create_camera(kwargs.get("left") or "webcam:0", **kwargs),
            create_camera(kwargs.get("right") or "webcam:1", **kwargs),
        )

    if kind in {"video", "file"}:
        loop = value.endswith("?loop")
        path = value.removesuffix("?loop")
        if not path:
            raise ValueError("Use video:<path>, for example video:demo.mp4")
        return VideoFileCamera(path, loop=loop)

    if kind in {"stream", "rtsp", "http", "https"}:
        url = spec if kind in {"http", "https", "rtsp"} else value
        if not url.lower().startswith(("rtsp://", "http://", "https://")):
            raise ValueError("Use stream:rtsp://... or stream:http://...")
        return StreamCamera(url)

    if kind == "robot":
        return RobotCamera(
            robot=value or kwargs.get("robot"),
            ip=kwargs.get("ip"),
            aes_key=kwargs.get("aes_key"),
            fallback_url=kwargs.get("fallback_url") or os.getenv("R1_STREAM_URL"),
        )

    if kind in {"test", "synthetic", "demo"}:
        return SyntheticCamera(
            width=int(kwargs.get("width", 640)),
            height=int(kwargs.get("height", 480)),
        )

    raise ValueError(
        f"Unknown camera spec {spec!r}. Use webcam, webcam:1, device:/dev/video2, "
        "video:file.mp4, stream:url, robot, stereo or test."
    )


_MIN_LIVE_BRIGHTNESS = 5.0
_MIN_LIVE_DETAIL = 10.0  # std-dev: flat "camera off" placeholders sit near 0

# Remembering the last good index makes startup instant next time: probing every
# index costs several seconds, and DirectShow can block while a device is busy.
_CACHE_PATH = Path(
    os.getenv("LOCALAPPDATA")
    or os.getenv("XDG_CACHE_HOME")
    or os.path.expanduser("~/.cache")
) / "r1_ai_vision_camera.json"


def _probe_webcam(index: int, warmup_frames: int = 12) -> dict:
    """Open one index, read a few frames and report what it actually delivers."""
    backend = (
        cv2.CAP_DSHOW
        if os.name == "nt"
        else getattr(cv2, "CAP_V4L2", cv2.CAP_ANY)
    )
    result = {"index": index, "resolution": "?", "mean_brightness": 0.0, "detail": 0.0, "live": False}

    cap = cv2.VideoCapture(index, backend)
    try:
        if not cap.isOpened():
            return result
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        ok, mean, detail = False, 0.0, 0.0
        for _ in range(warmup_frames):
            ok, frame = cap.read()
            if ok and frame is not None:
                height, width = frame.shape[:2]
                mean, detail = float(frame.mean()), float(frame.std())
    finally:
        cap.release()

    result.update(
        resolution=f"{width}x{height}",
        mean_brightness=round(mean, 1),
        detail=round(detail, 1),
        live=bool(ok and mean >= _MIN_LIVE_BRIGHTNESS and detail >= _MIN_LIVE_DETAIL),
    )
    return result


def _cached_webcam_index() -> Optional[int]:
    try:
        return int(json.loads(_CACHE_PATH.read_text(encoding="utf-8"))["index"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _remember_webcam_index(index: int) -> None:
    try:
        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        _CACHE_PATH.write_text(json.dumps({"index": int(index)}), encoding="utf-8")
    except OSError:
        pass


def list_webcams(max_index: int = 5) -> list[dict]:
    """Probe local webcam indices and report what each one actually returns."""
    found: list[dict] = []
    for index in range(max_index):
        found.append(_probe_webcam(index))
        time.sleep(0.05)
    return found


def pick_webcam(max_index: int = 5) -> int:
    """Index of the first webcam that returns a real, detailed frame.

    The last working index is tried first, so normal starts skip probing.
    """
    cached = _cached_webcam_index()
    if cached is not None and _probe_webcam(cached, warmup_frames=8)["live"]:
        return cached

    for probe in list_webcams(max_index):
        if probe["live"]:
            _remember_webcam_index(int(probe["index"]))
            return int(probe["index"])

    raise CameraError(
        "No working webcam found. Check Windows Settings > Privacy > Camera, "
        "close any app using the camera, and try --source webcam:1."
    )
