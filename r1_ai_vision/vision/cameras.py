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

    @property
    def fps(self) -> float:
        if self._cap is None:
            return 0.0
        return float(self._cap.get(cv2.CAP_PROP_FPS) or 0.0)


class WebcamCamera(_OpenCVCamera):
    """Local USB / built-in camera on this Windows PC.

    ``index=None`` means "auto": probe the available indices and use the first
    one that returns a non-black frame, because Windows machines often expose
    virtual / disconnected cameras at index 0.
    """

    def __init__(
        self,
        index: int | None = 0,
        width: int = 1280,
        height: int = 720,
        fps: int = 30,
    ) -> None:
        super().__init__()
        self.index = index
        self.width = width
        self.height = height
        self.fps_target = fps
        self.auto_selected = False

    def open(self) -> "WebcamCamera":
        if self.index is None:
            self.index = pick_webcam()
            self.auto_selected = True
            print(
                f"[camera] Auto-selected webcam {self.index} "
                "(lower indices were black or empty)."
            )

        # DirectShow opens much faster than the default backend on Windows and
        # does not stall for several seconds per missing device.
        backend = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
        backend_name = os.getenv("R1VISION_WEBCAM_BACKEND", "").upper()
        if backend_name == "MSMF":
            backend = cv2.CAP_MSMF

        self._open_capture(self.index, backend, name=f"webcam {self.index}")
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
    """RTSP / HTTP(Ubuntu bridge) stream over the LAN.

    On the Ubuntu PC2 bridge, relay the R1 frames as MJPEG (or RTSP) and point
    this at the URL, e.g. ``stream:http://192.168.1.20:8080/video``.
    """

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


class RobotCamera(CameraSource):
    """Unitree R1 head camera over the community WebRTC SDK.

    Kept behind a lazy import on purpose: the app must still run on a PC
    without the SDK installed. Connection details come from the environment
    (``UNITREE_ROBOT_IP``, ``UNITREE_AES_KEY``, ``UNITREE_ROBOT``); never
    hard-code the AES key.

    If the WebRTC SDK is unavailable and ``fallback_url`` is set, this
    transparently switches to :class:`StreamCamera` -- that is the
    "Ubuntu PC2 bridge" path.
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
                "Install it with:  pip install \"unitree-webrtc-sdk[video]\"",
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
            if frame.ndim == 2:
                return cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR)
            return frame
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
    """Offline test source: bouncing coloured balls.

    Lets the full pipeline run with no hardware, which makes it easy to check
    colour thresholds before wiring up the robot.
    """

    def __init__(self, width: int = 640, height: int = 480, fps: int = 30) -> None:
        self.width = width
        self.height = height
        self.fps_target = fps
        self._frame_index = 0
        rng = np.random.default_rng(7)
        palette = {
            "Red": (40, 40, 230),
            "Green": (60, 190, 60),
            "Blue": (230, 110, 40),
            "Yellow": (40, 210, 210),
        }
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
            for name, bgr in palette.items()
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
        self._frame_index += 1
        return frame

    def describe(self) -> str:
        return "synthetic test source"


def create_camera(spec: str, **kwargs) -> CameraSource:
    """Build a camera from a short string.

    Accepted specs::

        webcam            -> first camera that actually returns frames
        webcam:1          -> that exact index (no probing)
        video:clip.mp4    -> recorded file (append \"?loop\" to repeat)
        stream:http://... -> RTSP / MJPEG URL
        robot             -> R1 over WebRTC (env-configured)
        robot:R1          -> explicit robot model
        test              -> synthetic source, no hardware
    """
    spec = (spec or "webcam").strip()

    if spec.isdigit():  # "0", "1", ...
        spec = f"webcam:{spec}"

    kind, _, value = spec.partition(":")
    kind = kind.lower()

    if kind in {"webcam", "cam", "camera"}:
        return WebcamCamera(
            index=int(value) if value else None,
            width=int(kwargs.get("width", 1280)),
            height=int(kwargs.get("height", 720)),
            fps=int(kwargs.get("fps", 30)),
        )

    if kind in {"video", "file"}:
        loop = value.endswith("?loop")
        path = value.removesuffix("?loop")
        if not path:
            raise ValueError("Use video:<path>, for example video:demo.mp4")
        return VideoFileCamera(path, loop=loop)

    if kind in {"stream", "rtsp", "http", "https"}:
        # stream:rtsp://... -> take the part after the first colon;
        # bare http://... / rtsp://... -> take the whole spec.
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
        f"Unknown camera spec {spec!r}. Use webcam, webcam:1, video:file.mp4, "
        "stream:url, robot or test."
    )


_MIN_LIVE_BRIGHTNESS = 5.0
_MIN_LIVE_DETAIL = 10.0  # std-dev: flat "camera off" placeholders sit near 0

# Remembering the last good index makes startup instant next time: probing every
# index costs several seconds, and DirectShow can block while a device is busy.
_CACHE_PATH = Path(os.getenv("LOCALAPPDATA", os.path.expanduser("~"))) / "r1_ai_vision_camera.json"


def _probe_webcam(index: int, warmup_frames: int = 12) -> dict:
    """Open one index, read a few frames and report what it actually delivers."""
    backend = cv2.CAP_DSHOW if os.name == "nt" else cv2.CAP_ANY
    result = {
        "index": index,
        "resolution": "?",
        "mean_brightness": 0.0,
        "detail": 0.0,
        "live": False,
    }

    cap = cv2.VideoCapture(index, backend)
    try:
        if not cap.isOpened():
            return result

        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        ok = False
        mean = 0.0
        detail = 0.0
        for _ in range(warmup_frames):
            ok, frame = cap.read()
            if ok and frame is not None:
                height, width = frame.shape[:2]
                mean = float(frame.mean())
                detail = float(frame.std())
    finally:
        cap.release()

    result.update(
        resolution=f"{width}x{height}",
        mean_brightness=round(mean, 1),
        detail=round(detail, 1),
        live=bool(
            ok and mean >= _MIN_LIVE_BRIGHTNESS and detail >= _MIN_LIVE_DETAIL
        ),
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
    """Probe local webcam indices and report what each one actually returns.

    Each entry: ``{"index", "resolution", "mean_brightness", "detail", "live"}``.
    ``live`` is False for indices that open but deliver black frames or a flat
    "camera off" placeholder image - exactly what index 0 often is.
    """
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
    if cached is not None:
        probe = _probe_webcam(cached, warmup_frames=8)
        if probe["live"]:
            return cached

    for probe in list_webcams(max_index):
        if probe["live"]:
            _remember_webcam_index(int(probe["index"]))
            return int(probe["index"])

    raise CameraError(
        "No working webcam found. Check Windows Settings > Privacy > Camera, "
        "close any app using the camera, and try --source webcam:1."
    )

