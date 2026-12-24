"""Locate the centre of a single QR symbol from a level down-facing view."""
import cv2
import numpy as np


class QRMarker:
    def __init__(self):
        self.detector = cv2.QRCodeDetector()

    def __call__(self, frame, height):
        if frame.shape != (540, 960, 3) or not .3 < height < 1.7:
            return None
        found, corners = self.detector.detect(frame)
        if not found or corners.shape != (1, 4, 2):
            return None
        corners = corners[0]
        if not np.isfinite(corners).all():
            return None
        x, y = corners.T
        if min(x) < 4 or max(x) > 955 or min(y) < 4 or max(y) > 535:
            return None
        edges = np.linalg.norm(corners - np.roll(corners, 1, axis=0), axis=1)
        if min(edges) < 24 or max(edges) > 1.5 * min(edges):
            return None
        a, b, c, d = corners
        try:
            t, _ = np.linalg.solve(np.column_stack((c-a, b-d)), b-a)
        except np.linalg.LinAlgError:
            return None
        if not 0 < t < 1:
            return None
        u, v = a + t*(c-a)
        scale = 584/(height+.1326)
        return complex((269.5-v)/scale+.0808, (u-479.5)/scale+.0024), 0.
