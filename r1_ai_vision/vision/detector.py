"""Thin wrapper around Ultralytics YOLO with optional-import safety.

Without Ultralytics the detector simply yields no detections and the pipeline
falls back to whole-frame colour detection.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

import numpy as np


@dataclass
class Detection:
    """One detected object, in image pixel coordinates (x1, y1, x2, y2)."""

    label: str
    confidence: float
    box: tuple[int, int, int, int]
    color: str = "Unknown"
    color_coverage: float = 0.0


class ObjectDetector:
    def __init__(
        self,
        model: str = "yolo11n.pt",
        conf: float = 0.4,
        imgsz: int = 640,
        device: Optional[str] = None,
    ) -> None:
        self.model_name = model
        self.conf = conf
        self.imgsz = imgsz
        self.device = device
        self._model = None
        self._error: Optional[str] = None

    @property
    def available(self) -> bool:
        return self._model is not None

    @property
    def error(self) -> Optional[str]:
        return self._error

    def load(self) -> "ObjectDetector":
        """Import Ultralytics and load weights once, at startup."""
        if self._model is not None:
            return self
        try:
            from ultralytics import YOLO  # type: ignore[import-not-found]
        except ImportError:
            self._error = (
                "Ultralytics is not installed, so object detection is disabled. "
                "Install it with:  pip install ultralytics"
            )
            return self

        try:
            self._model = YOLO(self.model_name)
            # First inference downloads/compiles weights; do it now, not mid-demo.
            self._model.predict(
                np.zeros((self.imgsz, self.imgsz, 3), dtype=np.uint8),
                imgsz=self.imgsz,
                verbose=False,
                device=self.device,
            )
        except Exception as exc:  # missing weights, corrupt download, ...
            self._model = None
            self._error = f"Could not load YOLO model '{self.model_name}': {exc}"
        return self

    def detect(self, frame: np.ndarray, conf: Optional[float] = None) -> list[Detection]:
        if self._model is None:
            return []

        detections: list[Detection] = []
        for result in self._model.predict(
            frame,
            conf=self.conf if conf is None else conf,
            imgsz=self.imgsz,
            verbose=False,
            device=self.device,
        ):
            for box in result.boxes:
                x1, y1, x2, y2 = (int(v) for v in box.xyxy[0].tolist())
                cls_id = int(box.cls[0].item())
                names = result.names
                label = names[cls_id] if isinstance(names, dict) else names[cls_id]
                detections.append(
                    Detection(
                        label=str(label),
                        confidence=float(box.conf[0].item()),
                        box=(x1, y1, x2, y2),
                    )
                )
        return detections


def crop_roi(
    frame: np.ndarray,
    box: tuple[int, int, int, int],
    pad: float = 0.08,
    inset: float = 0.0,
) -> np.ndarray:
    """Crop a box out of a frame, padded a little and clamped to the image.

    ``inset`` additionally shaves a fraction off each side, which is useful for
    colour sampling: the border of a YOLO box often contains background.
    """
    height, width = frame.shape[:2]
    x1, y1, x2, y2 = box
    pad_x, pad_y = int((x2 - x1) * pad), int((y2 - y1) * pad)
    inset_x, inset_y = int((x2 - x1) * inset), int((y2 - y1) * inset)
    x1 = max(0, x1 - pad_x + inset_x)
    y1 = max(0, y1 - pad_y + inset_y)
    x2 = min(width, x2 + pad_x - inset_x)
    y2 = min(height, y2 + pad_y - inset_y)
    if x2 <= x1 or y2 <= y1:
        return frame[0:0, 0:0]
    return frame[y1:y2, x1:x2]
