"""Asynchronous K230 observations in the PX4 local horizontal frame."""
import cmath
from dataclasses import dataclass
import hashlib
from http.client import HTTPException
import math
from threading import Event, Lock, Thread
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
    def __init__(self, detector=detect):
        self.detector = detector
        self.detector_lock = Lock()
        self.pose = None
        self.samples = ()
        self.last_skip = None
        self.observation_reason = 'no_frame'
        self.observation_age_s = None
        self.stopped = Event()
        cv.setNumThreads(1)
        self.thread = Thread(target=self._receive, daemon=True)
        self.thread.start()

    def select_detector(self, detector):
        with self.detector_lock:
            self.detector = detector
            self.samples = ()
            self.last_skip = None

    def _receive(self):
        previous = None
        previous_detector = None
        while not self.stopped.is_set():
            stamp = time.monotonic()
            pose = self.pose
            detector = self.detector
            if previous_detector is not detector:
                previous = None
                previous_detector = detector
            try:
                with urlopen('http://127.0.0.1:8766/snapshot.jpg', timeout=.25) as response:
                    raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    self.last_skip = (stamp, 'oversize')
                    continue
                fingerprint = hashlib.sha256(raw).digest()
                if fingerprint == previous:
                    self.last_skip = (stamp, 'duplicate')
                    continue
                previous = fingerprint
                frame = cv.imdecode(np.frombuffer(raw, np.uint8), cv.IMREAD_REDUCED_COLOR_2)
                if frame is None or frame.shape != (540, 960, 3):
                    self.last_skip = (stamp, 'decode')
                    continue
                target = None
                if not pose:
                    reason = 'no_pose'
                elif not 0 <= stamp-pose.stamp < .10:
                    reason = 'stale_pose'
                elif not pose.level:
                    reason = 'tilt_capture'
                else:
                    found = detector(frame[::-1, ::-1], pose.height)
                    reason = 'ok' if found else 'no_detection'
                    if found:
                        delta, angle = found
                        target = (pose.position + delta * cmath.exp(1j*pose.yaw), pose.yaw + angle)
                with self.detector_lock:
                    if self.detector is detector:
                        self.samples = (*self.samples[-1:], (stamp, target, reason))
            except (OSError, HTTPException, ValueError, cv.error):
                self.last_skip = (stamp, 'error')
            finally:
                self.stopped.wait(max(0., .055 - (time.monotonic() - stamp)))

    def ready(self, now):
        return any(0 <= now-s[0] < .25 for s in self.samples)

    def observation(self, pose):
        # Snapshot the producer's immutable tuple once so age and reason refer
        # to the same sample used by the controller.
        samples = self.samples
        sample = next((s for s in reversed(samples) if 0 <= pose.stamp-s[0] < .15), None)
        latest = sample or (samples[-1] if samples else None)
        self.observation_age_s = pose.stamp-latest[0] if latest else None
        if not pose.level:
            self.observation_reason = 'tilt_now'
            return None
        if sample is None:
            reason = 'no_frame' if not latest else ('future_frame' if latest[0] > pose.stamp else 'stale_frame')
            skip = self.last_skip
            if skip and skip[0] <= pose.stamp and (not latest or skip[0] > latest[0]):
                reason += '/' + skip[1]
            self.observation_reason = reason
            return None
        stamp, target, self.observation_reason = sample
        if target is None:
            return None
        position, yaw = target
        angle = yaw-pose.yaw
        return (stamp, (position-pose.position)*cmath.exp(-1j*pose.yaw),
                math.atan2(math.sin(angle), math.cos(angle)))

    def close(self):
        self.stopped.set()
        self.thread.join(.5)
