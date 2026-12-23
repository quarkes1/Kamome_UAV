"""EX5 flat-floor guard. Distances in metres, mount offset in body forward/right/up."""
from dataclasses import dataclass
import math
import numpy as np

RADIUS = .8
FLOOR_BAND = .025


@dataclass(frozen=True)
class Mount:
    forward: float
    right: float
    up: float | None
    ground_height: float  # optical centre above the floor while resting

    slope_x: float = 0.
    slope_y: float = 0.

    def __post_init__(self):
        if not math.hypot(self.slope_x,self.slope_y)<=.025:
            raise ValueError('地面倾角无效')
        if not all(math.isfinite(v) for v in (self.forward,self.right,self.ground_height)) or self.ground_height <= 0 or (self.up is not None and not 0 <= self.up < self.ground_height):
            raise ValueError('无效雷达安装标定')


def floor_cells(mount,world,low,high,cell):
    # Bound the change in plane height across each cell, including mixed returns.
    plane=mount.slope_x*world[0]+mount.slope_y*world[1]-mount.ground_height
    band=FLOOR_BAND-.5*cell*(abs(mount.slope_x)+abs(mount.slope_y))
    return (low>=plane-band)&(high<=plane+band)


def hazard(points, mount, normal, rise, tof_rise, requested=RADIUS, *, pose=None):
    """Return a stop reason, or None. Never infer a floor from the nearest object."""
    if mount is None:
        return '未标定雷达杆臂和离地高度'
    if not all(map(math.isfinite, (*normal, rise, tof_rise, requested))) or abs(math.hypot(*normal)-1) > .001 or normal[2] < .96:
        return '姿态或高度无效'
    x,y,z = points
    valid = np.isfinite(x) & np.isfinite(y) & np.isfinite(z) & ((x!=0)|(y!=0)|(z!=0))
    if not valid.any():
        return '无有效回波'
    x,y,z = x[valid],y[valid],z[valid]
    # Sensor axes are (-forward,right,up). normal is world up in sensor axes.
    # Unknown vertical lever arm: union of spheres, centre from floor to optical centre at rest.
    offset = np.clip(-z,0.,mount.ground_height) if mount.up is None else mount.up
    f,r,u = mount.forward-x, mount.right+y, offset+z
    d2 = f*f+r*r+u*u
    vertical = normal[0]*x + normal[1]*y + normal[2]*z
    # Fixed takeoff floor + LIO rise. A shortened ToF ray must not lift this plane.
    residual = vertical + mount.ground_height + rise
    if mount.slope_x or mount.slope_y:
        if pose is None:
            return '缺少地面坐标变换'
        origin,rot=pose
        xyz=rot@np.array([x,y,z])+origin[:,None]
        residual=xyz[2]+mount.ground_height-mount.slope_x*xyz[0]-mount.slope_y*xyz[1]
    floor = np.abs(residual) <= FLOOR_BAND
    radius = max(RADIUS, requested)
    inside = (d2 <= radius*radius+1e-7) & ~floor
    if inside.any():
        return f'球内非地面回波 d={math.sqrt(float(d2[inside].min())):.3f}m R={radius:.2f}m'
    if abs(rise-tof_rise) > .12:
        return '测距与起飞地面不一致'
    # Require nearby floor evidence around the vehicle, not a single patch or far walls.
    rho2 = f*f+r*r
    near = floor & (rho2 >= .15**2) & (rho2 <= RADIUS**2)
    sector = np.floor((np.arctan2(r[near],f[near])+np.pi)*(4/np.pi)).astype(int)%8
    if np.any(np.bincount(sector,minlength=8)<3):
        return '下方地面覆盖不足'
    return None


class Stop:
    """Latch the first position target. Never silently resume or skip to landing."""
    def __init__(self):
        self.reason = None

    def check(self, route, pos, yaw, reason):
        if self.reason is None and reason:
            self.reason = reason
            route.xy = (complex(*pos)-route.origin)/route.rotation
            route.yaw = yaw-route.initial
            route.log('球形保护，暂停航线，需人工接管 · '+reason)
        return self.reason


class GroundReference:
    """Fit a gravity-constrained plane from consecutive disarmed scans only."""
    def __init__(self, nominal):
        from collections import deque
        self.nominal = nominal
        self.samples = deque(maxlen=12)
        self.last = None
        self.mount = None

    def reset(self):
        self.samples.clear()
        self.last = self.mount = None

    def observe(self, stamp, points, normal):
        from dataclasses import replace
        if self.last == stamp:
            return self.mount
        if self.last is not None and not 0 < stamp-self.last < .35:
            self.reset()
        self.last = stamp
        x,y,z = points
        depth = -(normal[0]*x+normal[1]*y+normal[2]*z)
        rho = np.hypot(x,y)
        select = (rho>.15)&(rho<5.)&(np.abs(depth-self.nominal.ground_height)<.07)
        x,y,rho,depth = (v[select] for v in (x,y,rho,depth))
        # A wall intersects the height band in a line. Require radial support
        # in multiple directions, not just a ring of wall or stool returns.
        bins = (np.floor((np.arctan2(y,x)+np.pi)*(4/np.pi)).astype(int)%8)
        estimates = []
        for i in range(8):
            hit = bins==i
            if hit.sum()<8:
                continue
            h = np.median(depth[hit])
            support = hit & (np.abs(depth-h)<=.015)
            if support.sum() < max(8,.65*hit.sum()):
                continue
            lo,hi = np.percentile(rho[support],[10,90])
            if hi-lo >= .25:
                estimates.append(h)
        if len(estimates)<6 or np.ptp(estimates)>.03:
            self.reset()
            return None
        self.samples.append(float(np.median(estimates)))
        self.mount = None
        if len(self.samples)==12 and np.ptp(self.samples)<=.02:
            h = float(np.median(self.samples))
            if self.nominal.up is None or h>self.nominal.up:
                self.mount = replace(self.nominal,ground_height=h)
        return self.mount
