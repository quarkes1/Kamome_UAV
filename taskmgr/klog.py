"""Bounded async recorder. Frame axes are forward, right, up in metres."""
import json
import queue
import threading
import time
from pathlib import Path


class Recorder:
    def __init__(self, path, live=False):
        self.live = live
        self.path = Path(path)
        self.start = time.monotonic()
        self.last = -1
        self.frames = queue.Queue(4)
        self.worker = threading.Thread(target=self.write,daemon=True)
        self.worker.start()

    def push(self, now, pos, yaw, points, phase, roll=0., pitch=0.):
        if now-self.last < .19:
            return
        self.last = now
        try:
            self.frames.put_nowait((now-self.start,pos,yaw,points,phase,roll,pitch))
        except queue.Full:
            pass

    def write(self):
        import numpy as np
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            from contextlib import nullcontext
            output = nullcontext() if self.live else self.path.open('x',buffering=1)
            with output as f:
                while True:
                    item = self.frames.get()
                    if item is None:
                        return
                    t,pos,yaw,points,phase,roll,pitch = item
                    x,y,z = points[:,::max(1,points.shape[1]//600)]
                    cr,sr = np.cos(roll),np.sin(roll)
                    cp,sp = np.cos(pitch),np.sin(pitch)
                    ca,sa = np.cos(yaw),np.sin(yaw)
                    # Sensor (-X,Y,-Z) -> body FRD -> local FRD -> display up.
                    right,down = cr*y+sr*z,sr*y-cr*z
                    forward,up = -cp*x+sp*down,-sp*x-cp*down
                    xyz = np.column_stack((ca*forward-sa*right,sa*forward+ca*right,up))
                    r = np.linalg.norm(xyz,axis=1)
                    xyz = xyz[(r>.1)&(r<15)]+pos
                    frame = [round(t,3),[round(float(v),3) for v in pos],round(yaw,4),
                             phase,np.rint(xyz*100).astype(int).ravel().tolist()]
                    line = json.dumps(frame,separators=(',',':'),allow_nan=False)+'\n'
                    if self.live:
                        temp = self.path.with_suffix('.tmp')
                        temp.write_text(line)
                        temp.replace(self.path)
                    else:
                        f.write(line)
        except (ValueError,OSError) as exc:
            print(f'klog: {exc}',flush=True)

    def close(self):
        if self.worker.is_alive():
            try:
                self.frames.put(None,timeout=.5)
            except queue.Full:
                return
            self.worker.join(1)


def lio_pose(p, q):
    """Map camera_init/Livox orientation into the same FRD convention as ev.py."""
    import math
    w,x,y,z = q.w,-q.x,q.y,-q.z
    yaw = math.atan2(2*(w*z+x*y),1-2*(y*y+z*z))
    roll = math.atan2(2*(w*x+y*z),1-2*(x*x+y*y))
    pitch = math.asin(max(-1., min(1.,2*(w*y-z*x))))
    return (-p.x,p.y,p.z),yaw,roll,pitch


def stream():
    """Read the latest complete frame, without owning a ROS node or serial port."""
    import os
    path = Path(os.environ.get('XDG_RUNTIME_DIR',f'/run/user/{os.getuid()}'))/'uav-taskmgr/lidar.frame'
    last = 0
    while True:
        try:
            stamp = path.stat().st_mtime_ns
            if stamp != last and time.time_ns()-stamp < 2_000_000_000:
                print(path.read_text(), end='',flush=True)
                last = stamp
        except FileNotFoundError:
            pass
        time.sleep(.08)


if __name__ == '__main__':
    stream()
