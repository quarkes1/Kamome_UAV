"""Horizontal targets in the takeoff heading frame, independent of MAVLink."""
import math
import cmath


def wrap(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


def clearance(points, bearing):
    # MID-360 axes to body FRD: forward = -X, right = Y.
    import numpy as np
    x, y, z = points
    f = -x * math.cos(bearing) + y * math.sin(bearing)
    side = x * math.sin(bearing) + y * math.cos(bearing)
    r = np.hypot(x, y)
    hits = r[(f > 0) & (abs(side) < .48) & (abs(z) < .45) & (r > .10) & np.isfinite(r)]
    return float(np.partition(hits, 2)[2]) if len(hits) >= 3 else math.inf


class Route:
    def __init__(self, plan, origin, yaw, now, log):
        self.plan, self.origin, self.initial = plan, complex(*origin), yaw
        self.rotation = cmath.exp(1j*yaw)
        self.xy, self.yaw = 0j, 0.
        self.last = now
        self.index = 0
        self.start = self.stable = None
        self.log = log
        self.bias = 0.
        self.height = plan.height
        self.orbit = None
        self.wait_clear = None
        self.radius_limit = 2.8 if any(n=='orbit_front' for n,_ in plan.route) else 1.8

    @property
    def target(self):
        p = self.origin + self.xy * self.rotation
        return p.real, p.imag, wrap(self.initial + self.yaw)

    def update(self, now, controller, pos, yaw, points, height_up, ref):
        dt = now - self.last
        self.last = now
        p = (complex(*pos)-self.origin) / self.rotation
        heading = wrap(yaw-self.initial)
        if not all(map(math.isfinite, (*pos, yaw, height_up))) or abs(p-self.xy) > .65 or abs(p) > self.radius_limit:
            raise ValueError('航迹偏离或定位无效')
        # Convert a corrected altitude command back to the PX4 local frame.
        self.bias = getattr(controller, 'lio_bias', 0.)
        if controller.phase == 'route':
            if abs(height_up-self.height) > .25:
                raise ValueError('航段高度偏离')
            if self.wait_clear is not None:
                from orbit import vertical_gap
                if vertical_gap(points,-1,height_up) < self.wait_clear:
                    self.stable = None
                elif self.stable is None:
                    self.stable = now
                elif now-self.stable >= 1.:
                    self.log('descent clear, land')
                    controller.phase = 'land'
            else:
                self.advance(now, dt, p, heading, points, controller, height_up)
            ref = self.height
        return ref + self.bias if controller.phase in ('route', 'land') else ref

    def advance(self, now, dt, p, heading, points, controller, height_up):
        name, value = self.plan.route[self.index]
        if self.start is None:
            self.start = now
            self.log(f'begin {self.index} {name} {value} at={p.real:.3f},{p.imag:.3f}')
        elapsed = now-self.start
        timeout = 165 if name == 'orbit_front' else (value + 6 if name == 'hold' else 22)
        if elapsed > timeout:
            raise ValueError(f'{name} 超时')
        done = False
        reason = 'ok'
        if name == 'altitude_to':
            from orbit import vertical_gap
            height, threshold = value
            direction = 1 if height > height_up else -1
            gap = vertical_gap(points, direction, height_up) if abs(height-height_up) > .06 else math.inf
            if gap < threshold:
                self.height = height_up
                self.log(f'altitude blocked={gap:.3f} at={height_up:.3f} cancel remaining route')
                if direction < 0:
                    self.wait_clear = threshold
                    self.stable = None
                    self.log('descent blocked, hold for clear path or manual takeover')
                else:
                    controller.phase = 'land'
                return
            self.height += max(-.18*dt, min(.18*dt, height-self.height))
            done = abs(self.height-height)<.001 and abs(height-height_up)<.06 and abs(controller.v)<.12
        elif name == 'orbit_front':
            from orbit import Orbit, front_target
            if self.orbit is None:
                target = front_target(points)
                if target is None:
                    if elapsed < 1.5:
                        return
                    self.log('no front target, cancel orbit')
                    controller.phase = 'land'
                    return
                center = p + target*cmath.exp(1j*heading)
                self.orbit = Orbit(center, *value)
                self.log(f'center {center.real:.4f} {center.imag:.4f}')
            done, reason = self.orbit.step(self,p,heading,points,dt,clearance)
        elif name == 'move_to':
            forward, right, stop_distance = value
            dest = complex(forward, right)
            delta = dest-p
            gap = clearance(points, cmath.phase(delta)-heading) if abs(delta) > .06 else math.inf
            if gap < stop_distance:
                reason = f'blocked={gap:.3f} threshold={stop_distance:.2f}'
                self.xy = p
                done = True
            else:
                step = dest-self.xy
                if abs(step):
                    self.xy += step * min(1., .25*dt/abs(step))
                done = abs(delta) < .06 and abs(self.xy-dest) < .001
        elif name == 'yaw_to':
            self.yaw = wrap(self.yaw + max(-.7*dt, min(.7*dt, wrap(value-self.yaw))))
            done = abs(wrap(value-heading)) < .055 and abs(wrap(value-self.yaw)) < .001
        elif name == 'hold':
            done = abs(p-self.xy) < .09
            if any(n=='altitude_to' for n,_ in self.plan.route):
                done = done and abs(height_up-self.height)<.08 and abs(controller.v)<.14
        if not done:
            self.stable = None
            return
        if self.stable is None:
            self.stable = now
        if reason == 'ok' and now-self.stable < (value if name == 'hold' else .35):
            return
        self.log(f'end {self.index} {name} {reason} at={p.real:.3f},{p.imag:.3f} yaw={math.degrees(heading):.1f}')
        self.index += 1
        self.start = self.stable = None
        if self.index == len(self.plan.route):
            controller.phase = 'land'
