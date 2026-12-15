"""Colour classification in HSV space.

Takes a BGR image (OpenCV default) and returns a colour name plus how much of
the image that colour covers (0.0 - 1.0).
"""

from __future__ import annotations

import cv2
import numpy as np

# Pixels duller than this are grey/white/black noise, not a real colour.
MIN_SATURATION = 60
MIN_VALUE = 30

# Hue is 0-179 in OpenCV. Red wraps around the end of the hue circle.
HSV_RANGES: dict[str, list[tuple[tuple[int, int, int], tuple[int, int, int]]]] = {
    "Red": [((0, 80, 40), (10, 255, 255)), ((170, 80, 40), (180, 255, 255))],
    "Orange": [((11, 80, 40), (24, 255, 255))],
    "Yellow": [((25, 80, 40), (34, 255, 255))],
    "Green": [((35, 70, 35), (85, 255, 255))],
    "Blue": [((90, 70, 35), (130, 255, 255))],
    "Purple": [((131, 70, 35), (165, 255, 255))],
}

# BGR used when drawing boxes / labels for a given colour name.
COLOR_BGR: dict[str, tuple[int, int, int]] = {
    "Red": (60, 60, 255),
    "Orange": (60, 165, 255),
    "Yellow": (60, 220, 220),
    "Green": (80, 200, 80),
    "Blue": (255, 120, 60),
    "Purple": (220, 80, 200),
    "Unknown": (200, 200, 200),
}


def hsv_mask(hsv_image: np.ndarray, name: str) -> np.ndarray:
    """Full-resolution mask of one colour inside an HSV image."""
    mask = np.zeros(hsv_image.shape[:2], dtype=np.uint8)
    for lower, upper in HSV_RANGES[name]:
        mask |= cv2.inRange(hsv_image, np.array(lower, np.uint8), np.array(upper, np.uint8))
    return mask


def _scores(bgr_image: np.ndarray) -> tuple[dict[str, float], dict[str, float]]:
    """Per colour: plain coverage and saturation/value-weighted evidence."""
    empty = {name: 0.0 for name in HSV_RANGES}
    if bgr_image is None or bgr_image.size == 0:
        return empty, dict(empty)

    hsv = cv2.cvtColor(bgr_image, cv2.COLOR_BGR2HSV)
    hue, saturation, value = cv2.split(hsv)
    valid = (saturation >= MIN_SATURATION) & (value >= MIN_VALUE)
    weights = (
        saturation[valid].astype(np.float32) * value[valid].astype(np.float32)
    ) / 65025.0
    histogram = np.bincount(hue[valid].ravel(), weights=weights.ravel(), minlength=180)
    total = float(bgr_image.shape[0] * bgr_image.shape[1])

    coverage: dict[str, float] = {}
    evidence: dict[str, float] = {}
    for name, ranges in HSV_RANGES.items():
        coverage[name] = cv2.countNonZero(hsv_mask(hsv, name)) / total
        evidence[name] = sum(
            float(histogram[lower[0] : upper[0] + 1].sum()) for lower, upper in ranges
        ) / total
    return coverage, evidence


def color_scores(bgr_image: np.ndarray) -> dict[str, float]:
    """Coverage (0.0 - 1.0) of every known colour in the image."""
    return _scores(bgr_image)[0]


def weighted_color_scores(bgr_image: np.ndarray) -> dict[str, float]:
    """Evidence per colour, weighted by how saturated and bright pixels are."""
    return _scores(bgr_image)[1]


def detect_dominant_color(
    bgr_image: np.ndarray, min_coverage: float = 0.12
) -> tuple[str, float]:
    """Return ``(colour_name, coverage)``, or ``("Unknown", x)`` if inconclusive.

    The winner comes from weighted evidence (stable under shadows and
    highlights); coverage is the plain share of pixels, so ``min_coverage``
    still means "this colour covers N% of the image".
    """
    coverage, evidence = _scores(bgr_image)
    if max(evidence.values()) <= 0.0:
        return "Unknown", 0.0
    name = max(evidence, key=evidence.get)
    if coverage[name] < min_coverage:
        return "Unknown", coverage[name]
    return name, coverage[name]
