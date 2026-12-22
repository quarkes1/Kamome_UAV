"""KAMOME mission compiler and flight controllers. This module has no device access or dynamic code execution."""
from dataclasses import dataclass
import math
import re


@dataclass(frozen=True)
class Plan:
    height: float
    seconds: float
    route: tuple = ()


def _no_args(text):
    if text:
        raise ValueError('不接受参数')


def _quantity(text, unit, minimum, maximum):
    match = re.fullmatch(r'([0-9]{1,2}(?:\.[0-9]{1,2})?)' + unit, text)
    if not match or not minimum <= float(match[1]) <= maximum:
        raise ValueError(f'需要 {minimum:g}{unit} 至 {maximum:g}{unit}，最多两位小数')
    return float(match[1])


def takeoff(height):
    return _quantity(height, 'm', .4, 1.5)


def hold(duration):
    return _quantity(duration, 's', 1, 60)


def _signed(text, unit, limit):
    sign = -1 if text.startswith('-') else 1
    value = text[1:] if sign < 0 else text
    if unit == 'deg':
        if not re.fullmatch(r'[0-9]{1,3}(?:\.[0-9]{1,2})?deg', value) or float(value[:-3]) > limit:
            raise ValueError('航向范围 -180deg 至 180deg')
        return sign * math.radians(float(value[:-3]))
    return sign * _quantity(value, unit, 0, limit)


def move_to(forward, right):
    return (_signed(forward, 'm', 1), _signed(right, 'm', 1))


def yaw_to(angle):
    return _signed(angle, 'deg', 180)


_COMMANDS = {'lidar_init': _no_args, 'takeoff': takeoff, 'hold': hold,
             'move_to': move_to, 'yaw_to': yaw_to, 'land': _no_args, 'wait_for_lock': _no_args}
_COMMENTS = re.compile(r'//[^\r\n]*|/\*.*?\*/', re.S)
_CALL = re.compile(r'([a-z_][a-z_0-9]*)\s*\(([^();]*)\)\s*;')


def read_mission(path):
    if path.suffix != '.kmgr':
        raise ValueError('需要 .kmgr 文件')
    with path.open('rb') as stream:
        raw = stream.read(4097)
    return raw, parse(raw.decode())


def parse(source):
    if not 0 < len(source.encode()) <= 4096 or '\0' in source:
        raise ValueError('脚本为空、包含 NUL 或超过 4096 字节')
    source = _COMMENTS.sub(lambda m: ' ' + '\n' * m[0].count('\n'), source)
    pos = 0
    calls = []
    while source[pos:].strip():
        pos = len(source) - len(source[pos:].lstrip())
        line = source.count('\n', 0, pos) + 1
        call = _CALL.match(source, pos)
        if not call or call[1] not in _COMMANDS:
            raise ValueError(f'第 {line} 行指令或分号错误')
        name = call[1]
        args = [a.strip() for a in call[2].split(',')]
        if len(args) != (2 if name == 'move_to' else 1):
            raise ValueError(f'第 {line} 行参数数量错误')
        try:
            calls.append((name, _COMMANDS[name](*args)))
        except ValueError as exc:
            raise ValueError(f'第 {line} 行 {name} {exc}') from exc
        pos = call.end()
    names = [name for name, _ in calls]
    if (names[:3] != ['lidar_init','takeoff','hold'] or names[-2:] != ['land','wait_for_lock']
            or any(n not in ('move_to','yaw_to','hold') for n in names[3:-2])):
        raise ValueError('需要初始化、起飞、保持、可选航段、降落和上锁确认')
    route = tuple(calls[3:-2])
    if len(route) > 24 or sum(v for n,v in route if n == 'hold') > 60:
        raise ValueError('航段过多或累计停留超限')
    return Plan(calls[1][1], calls[2][1], route)


def bench_check(plan):
    if plan.route or plan.seconds + 6 * plan.height + 8 > 23:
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
        if self.phase == "route":
            return self.plan.height
        if now-self.start > 10+self.plan.height/.35+self.plan.seconds:
            raise ValueError('起飞或保持超时')
        feedback = tof if self.plan.route else self.h
        if abs(feedback-self.plan.height) < .08 and abs(self.v) < .14:
            if self.stable is None:
                self.stable = now
            if self.hold is None and now-self.stable >= .5:
                self.phase, self.hold = 'hold', now
            if self.hold is not None and now-self.hold >= self.plan.seconds:
                self.phase = 'route' if self.plan.route else 'land'
        else:
            self.stable = self.hold = None
            self.phase = 'takeoff'
        target = min(self.plan.height, (now-self.start)*.35)
        return target + max(-.12, min(.12, .35*(target-feedback)-.12*self.v))


def position_valid(flags):
    # PX4 v1.17 sets bit 128 for vehicle_at_rest as well as fake position
    # fusion. Bit 256 independently reports active horizontal aiding.
    required = 1 | 2 | 4 | 8 | 32 | 256
    return (flags & required) == required and not flags & (1024 | 2048)
