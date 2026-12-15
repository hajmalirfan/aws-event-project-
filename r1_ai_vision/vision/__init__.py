"""Reusable vision pieces for the R1 AI Vision demo.

camera backends -> detections -> drawn overlay
"""

from .cameras import CameraError, CameraSource, StereoCamera, create_camera
from .colors import detect_dominant_color, hsv_mask
from .detector import Detection, ObjectDetector

__all__ = [
    "CameraError",
    "CameraSource",
    "StereoCamera",
    "create_camera",
    "detect_dominant_color",
    "hsv_mask",
    "Detection",
    "ObjectDetector",
]
