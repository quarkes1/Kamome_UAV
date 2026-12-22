"""Horizontal targets in the takeoff heading frame, independent of MAVLink."""
import math
import cmath


def wrap(angle):
    return math.atan2(math.sin(angle), math.cos(angle))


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

    @property
    def target(self):
        p = self.origin + self.xy * self.rotation
        return p.real, p.imag, wrap(self.initial + self.yaw)

    def update(self, now, controller, pos, yaw, tof, ref):
        dt = now - self.last
        self.last = now
        p = (complex(*pos)-self.origin) / self.rotation
        heading = wrap(yaw-self.initial)
        if not all(map(math.isfinite, (*pos, yaw, tof))) or abs(p-self.xy) > .65 or abs(p) > 1.8:
            raise ValueError('航迹偏离或定位无效')
        # Compensate slow barometric drift on a flat floor. Vertical keeps checking both sensors.
        self.bias += min(.08*dt, max(-.08*dt, .15*(controller.h-tof-self.bias)))
        if controller.phase == 'route':
            if abs(tof-self.plan.height) > .25:
                raise ValueError('航段高度偏离')
            self.advance(now, dt, p, heading, controller)
        return ref + self.bias

    def advance(self, now, dt, p, heading, controller):
        name, value = self.plan.route[self.index]
        if self.start is None:
            self.start = now
            self.log(f'begin {self.index} {name} {value} at={p.real:.3f},{p.imag:.3f}')
        elapsed = now-self.start
        if elapsed > (value + 6 if name == 'hold' else 22):
            raise ValueError(f'{name} 超时')
        done = False
        if name == 'move_to':
            forward, right = value
            dest = complex(forward, right)
            delta = dest-p
            step = dest-self.xy
            if abs(step):
                self.xy += step * min(1., .25*dt/abs(step))
            done = abs(delta) < .06 and abs(self.xy-dest) < .001
        elif name == 'yaw_to':
            self.yaw = wrap(self.yaw + max(-.7*dt, min(.7*dt, wrap(value-self.yaw))))
            done = abs(wrap(value-heading)) < .055 and abs(wrap(value-self.yaw)) < .001
        elif name == 'hold':
            done = abs(p-self.xy) < .09
        if not done:
            self.stable = None
            return
        if self.stable is None:
            self.stable = now
        if now-self.stable < (value if name == 'hold' else .35):
            return
        self.log(f'end {self.index} {name} ok at={p.real:.3f},{p.imag:.3f} yaw={math.degrees(heading):.1f}')
        self.index += 1
        self.start = self.stable = None
        if self.index == len(self.plan.route):
            controller.phase = 'land'
