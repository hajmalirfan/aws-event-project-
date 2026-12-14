"""Frame in -> detections + annotated frame out."""

from __future__ import annotations

import time
from collections import Counter, deque
from dataclasses import dataclass, field

import cv2
import numpy as np

from .colors import COLOR_BGR, detect_dominant_color
from .detector import Detection, ObjectDetector, crop_roi

# How many past frames vote on an object's colour. Enough to ride out a few
# bad frames (shadow, motion blur) without feeling laggy in the preview.
COLOR_VOTE_FRAMES = 8


@dataclass
class _ColorTrack:
    label: str
    box: tuple[int, int, int, int]
    votes: deque[str] = field(default_factory=lambda: deque(maxlen=COLOR_VOTE_FRAMES))


def _iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    """Intersection-over-union of two (x1, y1, x2, y2) boxes."""
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    if x2 <= x1 or y2 <= y1:
        return 0.0
    intersection = (x2 - x1) * (y2 - y1)
    area_a = (a[2] - a[0]) * (a[3] - a[1])
    area_b = (b[2] - b[0]) * (b[3] - b[1])
    return intersection / float(area_a + area_b - intersection)


@dataclass
class FrameResult:
    frame: np.ndarray
    detections: list[Detection] = field(default_factory=list)
    dominant_color: str = "Unknown"
    dominant_coverage: float = 0.0
    fps: float = 0.0

    def summary_lines(self) -> list[str]:
        """Human-readable result lines, e.g. the demo console output."""
        if self.detections:
            return [
                f"Object: {d.label:<12} | Colour: {d.color:<8} | "
                f"Confidence: {d.confidence:.2f}"
                for d in self.detections
            ]
        return [
            f"No object detected | Dominant colour: {self.dominant_color} "
            f"({self.dominant_coverage * 100:.0f}% of frame)"
        ]


class VisionPipeline:
    def __init__(
        self,
        detector: ObjectDetector | None = None,
        min_color_coverage: float = 0.12,
        draw: bool = True,
    ) -> None:
        self.detector = detector
        self.min_color_coverage = min_color_coverage
        self.draw = draw

        self._last_time = time.monotonic()
        self.fps = 0.0
        self._tracks: list[_ColorTrack] = []

    def _stabilize(self, detections: list[Detection]) -> None:
        """Majority-vote each object's colour over the last few frames.

        A single frame of motion blur or glare should not flip a red mug to
        "Unknown" for one log line and back again.
        """
        unmatched = list(self._tracks)
        tracks: list[_ColorTrack] = []

        for det in detections:
            track = max(
                (t for t in unmatched if t.label == det.label),
                key=lambda t: _iou(t.box, det.box),
                default=None,
            )
            if track is not None and _iou(track.box, det.box) < 0.25:
                track = None

            if track is None:
                track = _ColorTrack(label=det.label, box=det.box)
            else:
                unmatched.remove(track)

            track.box = det.box
            track.votes.append(det.color)

            winner, votes = Counter(track.votes).most_common(1)[0]
            # Once there is enough history, a clear majority overrides this
            # frame's (possibly noisy) answer.
            if len(track.votes) >= 3 and votes * 2 > len(track.votes):
                det.color = winner
            tracks.append(track)

        self._tracks = tracks

    def process(self, frame: np.ndarray) -> FrameResult:
        now = time.monotonic()
        elapsed = now - self._last_time
        self._last_time = now
        if elapsed > 0:
            # Smooth the readout so it does not flicker every frame.
            self.fps = 0.9 * self.fps + 0.1 * (1.0 / elapsed) if self.fps else 1.0 / elapsed

        detections: list[Detection] = []
        if self.detector is not None and self.detector.available:
            detections = self.detector.detect(frame)
            for det in detections:
                # Sample the middle of the object: box borders usually contain
                # some background, which skews the colour vote.
                roi = crop_roi(frame, det.box, pad=0.0, inset=0.15)
                det.color, det.color_coverage = detect_dominant_color(
                    roi, self.min_color_coverage
                )
                if det.color == "Unknown" and roi.size:
                    # Money shot may be patterned; retry with the whole box.
                    roi = crop_roi(frame, det.box, pad=0.05)
                    det.color, det.color_coverage = detect_dominant_color(
                        roi, self.min_color_coverage
                    )
            self._stabilize(detections)

        dominant_color, dominant_coverage = "Unknown", 0.0
        if not detections:
            # No object boxes, so describe the whole view instead of nothing.
            dominant_color, dominant_coverage = detect_dominant_color(
                frame, self.min_color_coverage
            )

        result = FrameResult(
            frame=frame,
            detections=detections,
            dominant_color=dominant_color,
            dominant_coverage=dominant_coverage,
            fps=self.fps,
        )

        if self.draw:
            result.frame = draw_result(result)
        return result


def draw_result(result: FrameResult) -> np.ndarray:
    """Return an annotated copy of the frame."""
    canvas = result.frame.copy()

    for det in result.detections:
        x1, y1, x2, y2 = det.box
        box_color = COLOR_BGR.get(det.color, COLOR_BGR["Unknown"])
        cv2.rectangle(canvas, (x1, y1), (x2, y2), box_color, 2)

        label = f"{det.label} {det.confidence:.2f} | {det.color}"
        (text_w, text_h), baseline = cv2.getTextSize(
            label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
        )
        top = max(0, y1 - text_h - baseline - 6)
        cv2.rectangle(canvas, (x1, top), (x1 + text_w + 8, y1), box_color, -1)
        cv2.putText(
            canvas,
            label,
            (x1 + 4, y1 - baseline - 3),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            (20, 20, 20),
            1,
            cv2.LINE_AA,
        )

    if not result.detections and result.dominant_color != "Unknown":
        text = f"Dominant colour: {result.dominant_color}"
        cv2.putText(
            canvas,
            text,
            (14, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            COLOR_BGR.get(result.dominant_color, COLOR_BGR["Unknown"]),
            2,
            cv2.LINE_AA,
        )

    cv2.putText(
        canvas,
        f"{result.fps:5.1f} FPS",
        (14, canvas.shape[0] - 14),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.55,
        (230, 230, 230),
        1,
        cv2.LINE_AA,
    )
    return canvas
