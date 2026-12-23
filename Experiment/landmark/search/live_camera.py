"""Asynchronous K230 observations in the PX4 local horizontal frame."""
import cmath
from dataclasses import dataclass
import hashlib
from http.client import HTTPException
import math
from threading import Event, Thread
import time
from urllib.request import urlopen

import cv2 as cv
import numpy as np

from marker import detect


@dataclass(frozen=True)
class Pose:
    stamp: float
    position: complex
    yaw: float
    height: float
    level: bool


class LiveCamera:
    def __init__(self):
        self.pose = None
        self.samples = ()
        self.stopped = Event()
        cv.setNumThreads(1)
        self.thread = Thread(target=self._receive, daemon=True)
        self.thread.start()

    def _receive(self):
        previous = None
        while not self.stopped.is_set():
            stamp = time.monotonic()
            pose = self.pose
            try:
                with urlopen('http://127.0.0.1:8766/snapshot.jpg', timeout=.25) as response:
                    raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    continue
                fingerprint = hashlib.sha256(raw).digest()
                if fingerprint == previous:
                    continue
                previous = fingerprint
                frame = cv.imdecode(np.frombuffer(raw, np.uint8), cv.IMREAD_REDUCED_COLOR_2)
                if frame is None or frame.shape != (540, 960, 3):
                    continue
                target = None
                if pose and 0 <= stamp-pose.stamp < .10 and pose.level:
                    found = detect(frame[::-1, ::-1], pose.height)
                    if found:
                        delta, angle = found
                        target = (pose.position + delta * cmath.exp(1j*pose.yaw), pose.yaw + angle)
                self.samples = (*self.samples[-1:], (stamp, target))
            except (OSError, HTTPException, ValueError, cv.error):
                pass
            finally:
                self.stopped.wait(.055)

    def ready(self, now):
        return any(0 <= now-stamp < .25 for stamp, _ in self.samples)

    def observation(self, pose):
        if not pose.level:
            return None
        sample = next((s for s in reversed(self.samples) if 0 <= pose.stamp-s[0] < .15), None)
        if sample is None or sample[1] is None:
            return None
        stamp, target = sample
        position, yaw = target
        angle = yaw-pose.yaw
        return (stamp, (position-pose.position)*cmath.exp(-1j*pose.yaw),
                math.atan2(math.sin(angle), math.cos(angle)))

    def close(self):
        self.stopped.set()
        self.thread.join(.5)
