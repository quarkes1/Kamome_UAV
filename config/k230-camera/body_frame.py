"""K230 raw pixels to nose-up image pixels, calibrated 2026-12-23."""
import cv2
import numpy as np

SIZE = (1920, 1080)
CENTER = (959.5, 539.5)
ANGLE_DEG = 180.0


def nose_up(frame):
    """Rotate once after decoding, preserving the full frame."""
    if frame.shape[:2] != SIZE[::-1]:
        raise ValueError("Expected raw 1920x1080 K230 image")
    return cv2.rotate(frame, cv2.ROTATE_180)


def nose_up_pixels(points):
    """Map raw (..., 2) pixel coordinates without resampling the image."""
    return 2 * np.asarray(CENTER) - np.asarray(points, dtype=float)
