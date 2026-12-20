"""MID-360 initial-frame odometry to PX4 local FRD. No arming or mode requests."""
import math
import time


class ExternalVision:
    def __init__(self):
        self.last = self.zero = None
        self.samples = 0
        self.reset = 0
        self.accepted = None
        self.epoch = time.time() - time.monotonic()

    def forward(self, mav, stamp, xyz, quat, now=None):
        now = time.monotonic() if now is None else now
        if not all(map(math.isfinite,(*xyz,*quat,stamp))) or not .98 < math.hypot(*quat) < 1.02:
            raise ValueError('invalid LIO pose')
        if self.last:
            prev, p, received = self.last
            dt = stamp-prev
            if not 0 < dt < .35 or now-received > .4 or math.dist(xyz,p) > min(.35,.08+2*dt):
                self.reset = (self.reset+1)%256
                self.samples = 0
                self.last = self.zero = None
                self.accepted = None
                raise ValueError(f'LIO gap or jump dt={dt:.3f} rx={now-received:.3f} distance={math.dist(xyz,p):.3f}')
        if self.zero is None:
            self.zero = (*xyz,stamp,now)
        if abs((stamp-self.zero[3])-(now-self.zero[4])) > .35:
            self.last = self.zero = self.accepted = None
            self.samples = 0
            self.reset = (self.reset+1)%256
            raise ValueError('LIO timestamp drift')
        self.last = stamp,tuple(xyz),now
        self.samples += 1
        if self.samples < 12:
            return False
        x,y,z=(a-b for a,b in zip(xyz,self.zero))
        w,i,j,k=quat
        cov=[0.]*21
        for n in (0,6,11,15,18,20):
            cov[n]=.01
        from pymavlink import mavutil
        m=mavutil.mavlink
        # D R D^T with D=diag(-1,1,-1); local, not compass-aligned.
        # PX4 v1.17 accepts VISION for the external vision input, not LIDAR.
        nan=float('nan')
        mav.odometry_send(int((self.epoch+now)*1e6),m.MAV_FRAME_LOCAL_FRD,m.MAV_FRAME_BODY_FRD,
                          -x,y,-z,[w,-i,j,-k],*([nan]*6),cov,[nan]*21,
                          self.reset,m.MAV_ESTIMATOR_TYPE_VISION,0)
        self.accepted=now
        return True
