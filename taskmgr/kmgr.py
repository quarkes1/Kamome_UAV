"""KAMOME v1. This module has no device access or dynamic code execution."""
from dataclasses import dataclass
import math
import re


@dataclass(frozen=True)
class Plan:
    height: float
    seconds: float


def parse(source):
    if not 0 < len(source.encode()) <= 4096 or '\0' in source:
        raise ValueError('脚本为空、包含 NUL 或超过 4096 字节')
    steps = [(i, s.split('#', 1)[0].strip()) for i, s in enumerate(source.splitlines(), 1)]
    steps = [(i, s) for i, s in steps if s]
    patterns = ['lidar', r'takeoff[ \t]+([0-9]{1,2}(?:\.[0-9]{1,2})?)m',
                r'hold[ \t]+([0-9]{1,2}(?:\.[0-9]{1,2})?)s', 'land', 'lock']
    if len(steps) != len(patterns):
        raise ValueError('必须依次且仅执行 lidar / takeoff / hold / land / lock')
    args = []
    for (line, cmd), pattern in zip(steps, patterns):
        match = re.fullmatch(pattern, cmd)
        if not match:
            raise ValueError(f'第 {line} 行指令、顺序或单位不正确')
        if match.groups():
            args.append(float(match[1]))
    plan = Plan(*args)
    if not .4 <= plan.height <= 1.5 or not 1 <= plan.seconds <= 60:
        raise ValueError('首版范围为 0.4–1.5 m 和 1–60 s')
    return plan


def bench_check(plan):
    if plan.seconds + 6 * plan.height + 8 > 23:
        raise ValueError('预计超过 EX2 台架时间预算，请缩短任务')


class Trigger:
    """Require observed disarmed SA-low, manual arm and then a fresh SD edge."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.low = False
        self.since = None
        self.early_at = None

    def update(self, now, valid, armed, manual, sa, sd, *, offboard=False):
        if not valid or not manual:
            self.reset()
            return False
        if not armed:
            if self.since is not None:
                self.reset()
            if not sd and not sa:
                self.low = True
            if sd:
                self.reset()
            return False
        if not sa or not self.low:
            self.reset()
            return False
        # Never queue a premature edge. Allow only a bounded ground hold
        # while the pilot restores SD low and PX4 confirms manual mode.
        if self.early_at is not None:
            if now - self.early_at >= 4:
                self.reset()
            elif not sd and not offboard:
                self.early_at = None
                self.since = now
            return False
        if sd:
            if self.since is not None and now - self.since < 2:
                self.early_at = now
                return False
            fire = self.since is not None
            self.reset()
            return fire
        if self.since is None:
            self.since = now
        return False


class Vertical:
    """PX4 vertical feedback with an independent ToF consistency check."""
    def __init__(self, plan, start):
        self.plan = plan
        self.start = self.last = start
        self.h = self.v = 0.
        self.stable = self.hold = None
        self.phase = 'takeoff'

    def step(self, now, local_up, tof, acceleration, *, velocity_up):
        dt = now-self.last
        if not 0 < dt <= .45 or not all(map(math.isfinite, (local_up, tof, acceleration, velocity_up))):
            raise ValueError('采样超时或非有限数据')
        if abs(local_up-tof) > .35 or abs(acceleration) > 6 or not -.2 <= tof <= 1.85:
            raise ValueError('测距不一致或超出垂直包线')
        self.last = now
        self.h, self.v = local_up, velocity_up
        if now-self.start > 10+self.plan.height/.35+self.plan.seconds:
            raise ValueError('起飞或保持超时')
        if abs(self.h-self.plan.height) < .08 and abs(self.v) < .14:
            if self.stable is None:
                self.stable = now
            if self.hold is None and now-self.stable >= .5:
                self.phase, self.hold = 'hold', now
            if self.hold is not None and now-self.hold >= self.plan.seconds:
                self.phase = 'land'
        else:
            self.stable = self.hold = None
            self.phase = 'takeoff'
        target = min(self.plan.height, (now-self.start)*.35)
        return target + max(-.12, min(.12, .35*(target-self.h)-.12*self.v))


def position_valid(flags):
    # PX4 v1.17 sets bit 128 for vehicle_at_rest as well as fake position
    # fusion. Bit 256 independently reports active horizontal aiding.
    required = 1 | 2 | 4 | 8 | 32 | 256
    return (flags & required) == required and not flags & (1024 | 2048)
