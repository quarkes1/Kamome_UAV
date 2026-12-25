"""Locate the centre of a single QR symbol from a level down-facing view."""
import cv2
import numpy as np


class QRMarker:
    def __init__(self):
        from qr_yolo import configured_proposal

        self.detector = cv2.QRCodeDetector()
        self.proposal = configured_proposal()
        self.proposal_enabled = self.proposal is not None

    def candidate_regions(self, reduced):
        if self.proposal_enabled:
            try:
                proposed = self.proposal(reduced)
                if proposed:
                    display = self.display_regions(reduced)
                    return proposed + [box for box in display if not any(
                        a<=box[0] and b<=box[1] and box[2]<=c and box[3]<=d
                        for a,b,c,d in proposed)]
            except (RuntimeError, ValueError) as exc:
                self.proposal_enabled = False
                print(f'QR YOLO disabled after inference error: {exc}', flush=True)
        return self.display_regions(reduced)

    def close(self):
        if self.proposal is not None:
            self.proposal.close()

    def __call__(self, frame, height):
        if frame.shape != (540, 960, 3) or not .3 < height < 1.7:
            return None
        found, corners = self.detector.detect(frame)
        return self.locate(corners, height) if found else None

    def detect_native(self, frame, reduced, height):
        return self.detect_display(frame, reduced, height, regions=self.candidate_regions(reduced)) or self(reduced, height)

    @staticmethod
    def display_regions(reduced):
        # Gate the expensive native JPEG decode on the display surround.
        hsv = cv2.cvtColor(reduced, cv2.COLOR_BGR2HSV)
        green = cv2.inRange(hsv, (38, 65, 55), (103, 255, 255))
        green = cv2.dilate(green, np.ones((9, 9), np.uint8))
        contours, _ = cv2.findContours(green, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        regions = []
        for contour in sorted(contours, key=cv2.contourArea, reverse=True)[:4]:
            x, y, w, h = cv2.boundingRect(contour)
            if 24 <= w <= 280 and 24 <= h <= 280:
                regions.append((max(0,x-18), max(0,y-18), min(960,x+w+18), min(540,y+h+18)))
        return regions

    def detect_display(self, frame, reduced, height, *, regions=None):
        if not .3 < height < 1.7:
            return None
        if regions is None:
            regions = self.display_regions(reduced)
        for x0,y0,x1,y1 in regions:
            roi = frame[2*y0:2*y1, 2*x0:2*x1]
            found, corners = self.detector.detect(roi)
            if found:
                hit = self.locate(corners*.5 + (x0,y0), height)
                if hit is not None:
                    return hit
        return None

    def locate(self, corners, height):
        if corners.shape != (1, 4, 2):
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
