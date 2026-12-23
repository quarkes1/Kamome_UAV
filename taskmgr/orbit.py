"""Front target acquisition and retrace on obstruction. Coordinates are forward/right/up."""
import cmath
import math
import numpy as np


def vertical_gap(points, direction, height):
    x,y,z = points
    dz = z*direction
    mask = (np.hypot(x,y) < .48) & (dz > .10) & np.isfinite(dz)
    if direction < 0:
        # Exclude the known floor, not objects above it.
        mask &= dz < height-.08
    hits = dz[mask]
    return float(np.partition(hits,2)[2]) if hits.size >= 3 else math.inf


def front_target(points):
    x,y,z = points
    forward = -x
    mask = (forward >= .75) & (forward <= 1.2) & (abs(y)<.35) & (abs(z)<.42)
    if mask.sum() < 8:
        return None
    f = np.median(forward[mask])
    band = mask & (abs(forward-f) < .09)
    if band.sum() < 8:
        return None
    left,right = np.percentile(y[band],[3,97])
    if right-left < .09 or abs(left+right) > .35:
        return None
    return complex(float(f),float((left+right)/2))


class Orbit:
    def __init__(self, center, turns, threshold):
        self.center = center
        self.limit = turns*math.tau
        self.threshold = threshold
        self.angle = 0.
        self.returning = False
        self.paused = False

    def point(self, angle):
        return self.center*(1-cmath.exp(-1j*angle))

    def step(self, route, p, heading, points, dt, clearance):
        sign = -1 if self.returning else 1
        tangent = 1j*(self.center-route.xy)*sign
        gap = clearance(points, cmath.phase(tangent)-heading)
        if gap < self.threshold:
            if self.returning:
                if not self.paused:
                    route.log(f'return blocked={gap:.3f} holding for clear path or manual takeover')
                    route.xy = p
                    self.paused = True
                return False, 'ok'
            self.returning = True
            # Resume on the nearest phase of the arc already traversed.
            error = cmath.phase((self.center-p)/(self.center-route.xy))
            self.angle = max(0., min(self.angle,self.angle-error)) % math.tau
            route.xy = p
            route.log(f'orbit blocked={gap:.3f} retrace angle={self.angle:.3f}')
            return False, 'ok'
        if self.paused:
            self.paused = False
            route.log('return clear, resume retrace')
        if abs(p-route.xy) < .32:
            self.angle = min(self.limit, max(0., self.angle + sign*.22*dt/abs(self.center)))
        route.xy = self.point(self.angle)
        finished = self.angle == (0. if self.returning else self.limit)
        return finished and abs(p)<.06, 'ok'
