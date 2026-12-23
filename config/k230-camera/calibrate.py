"""Offline/bench calibration on nose-up K230 images. No flight interfaces."""
import argparse
from pathlib import Path
import time
import urllib.request

from body_frame import nose_up, SIZE
import cv2 as cv
import numpy as np


def snapshot():
    with urllib.request.urlopen('http://127.0.0.1:8766/snapshot.jpg', timeout=5) as r:
        return nose_up(cv.imdecode(np.frombuffer(r.read(), np.uint8), cv.IMREAD_COLOR))


def corners(frame):
    gray = cv.cvtColor(frame, cv.COLOR_BGR2GRAY)
    ok, pts = cv.findChessboardCornersSB(cv.resize(gray, (960, 540)), (9, 6))
    if not ok:
        return None
    return cv.cornerSubPix(gray, pts * 2 + .5, (6, 6), (-1, -1),
                           (cv.TERM_CRITERIA_EPS | cv.TERM_CRITERIA_COUNT, 30, .01))


def collect(folder, seconds):
    folder.mkdir(parents=True, exist_ok=True)
    previous = [np.load(p) for p in folder.glob('*.npy')]
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        image = snapshot()
        pts = corners(image)
        if pts is None:
            print('No complete board', flush=True)
        elif all(min(np.mean(np.linalg.norm(pts-q, axis=2)),
                     np.mean(np.linalg.norm(pts-q[::-1], axis=2))) > 40 for q in previous):
            name = folder / str(time.time_ns())
            if not cv.imwrite(str(name)+'.png', image):
                raise IOError(name)
            np.save(name, pts)
            previous.append(pts)
            print(len(previous), cv.boundingRect(pts), flush=True)
        time.sleep(.4)


def solve(folder, width):
    views = [np.load(p) for p in sorted(folder.glob('*.npy'))]
    if len(views) < 15:
        raise ValueError('Need at least 15 distinct views including tilts')
    grid = np.zeros((54, 3), np.float32)
    grid[:, :2] = np.mgrid[:9, :6].T.reshape(-1, 2) * (width / 10)
    rms, K, D, _, _, std, _, errors = cv.calibrateCameraExtended(
        [grid]*len(views), views, SIZE, None, None)
    print('RMS px', rms, 'per view', errors.ravel(), 'K', K, 'D', D,
          'intrinsic std', std.ravel())
    np.savez(folder/'candidate.npz', K=K, D=D, rms=rms, errors=errors, width_mm=width)


def locate(folder, side):
    # Tag plane axes: right, arrow-forward, up. Camera: right, down, optical.
    data = np.load(folder/'candidate.npz')
    K, D = data['K'], data['D']
    detector = cv.aruco.ArucoDetector(cv.aruco.getPredefinedDictionary(cv.aruco.DICT_APRILTAG_36h11))
    pts, ids, _ = detector.detectMarkers(snapshot())
    if ids is None or np.count_nonzero(ids == 0) != 1:
        raise ValueError('Expected one tag 0')
    square = np.array([[-1,1,0],[1,1,0],[1,-1,0],[-1,-1,0]],float)*side/2
    _, rotations, translations, errors = cv.solvePnPGeneric(
        square, pts[ids.ravel().tolist().index(0)].reshape(4,2).astype(float), K, D,
        flags=cv.SOLVEPNP_IPPE_SQUARE)
    for r,t,e in zip(rotations,translations,errors):
        R = cv.Rodrigues(r)[0].T
        pos = -R @ t
        forward = -R[:,1]
        print('candidate camera mm (right, forward, up)', pos.ravel(),
              'clockwise deg', np.degrees(np.arctan2(*forward[:2])), 'error px', e)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['collect','solve','locate'])
    parser.add_argument('folder', type=Path)
    parser.add_argument('value', type=float, help='seconds / board width mm / tag black side mm')
    a = parser.parse_args()
    if not np.isfinite(a.value) or a.value <= 0:
        parser.error('value must be finite and positive')
    globals()[a.action](a.folder, a.value)
