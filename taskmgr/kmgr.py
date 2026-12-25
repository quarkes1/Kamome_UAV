"""KAMOME mission compiler and flight controllers. This module has no device access or dynamic code execution."""
from dataclasses import dataclass
import math
import re


@dataclass(frozen=True)
class Plan:
    height: float
    seconds: float
    route: tuple = ()
    qr_offset: tuple | None = None

    @property
    def height_only(self):
        return (any(name == 'altitude_to' for name, _ in self.route)
                and all(name in ('hold', 'altitude_to') for name, _ in self.route))

    @property
    def landmark(self):
        return bool(self.route and self.route[-1][0] == 'landmark_search')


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


def move_to(forward, right, stop_distance='0.8m'):
    # The point filter excludes returns at or below 10 cm.
    return (_signed(forward, 'm', 1), _signed(right, 'm', 1),
            _quantity(stop_distance, 'm', .11, 99.99))


def altitude_to(height, stop_distance='0.8m'):
    return _quantity(height, 'm', .4, 1.6), _quantity(stop_distance, 'm', .11, 99.99)


def orbit_front(turns, stop_distance='0.8m'):
    if turns not in ('1', '2'):
        raise ValueError('绕行圈数应为 1 或 2')
    return int(turns), _quantity(stop_distance, 'm', .11, 99.99)


def yaw_to(angle):
    return _signed(angle, 'deg', 180)


def qr_then_landmark(forward, right):
    return _signed(forward, "m", 1), _signed(right, "m", 1)


def landmark_search(site):
    if site not in ('', 'flat_site'):
        raise ValueError('仅接受 flat_site 或空参数')
    return site == 'flat_site'


_COMMANDS = {'qr_then_landmark': qr_then_landmark, 'altitude_to': altitude_to, 'orbit_front': orbit_front, 'lidar_init': _no_args, 'takeoff': takeoff, 'hold': hold,
             'move_to': move_to, 'yaw_to': yaw_to, 'landmark_search': landmark_search,
             'land': _no_args, 'wait_for_lock': _no_args}
_ARITY = {'qr_then_landmark': (2,), 'move_to': (2,3), 'altitude_to': (1,2), 'orbit_front': (1,2)}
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
        if len(args) not in _ARITY.get(name, (1,)):
            raise ValueError(f'第 {line} 行参数数量错误')
        try:
            calls.append((name, _COMMANDS[name](*args)))
        except ValueError as exc:
            raise ValueError(f'第 {line} 行 {name} {exc}') from exc
        pos = call.end()
    qr_offset = None
    if any(name == 'qr_then_landmark' for name, _ in calls):
        if len(calls) != 8 or calls[5][0] != 'qr_then_landmark':
            raise ValueError('二维码接续任务要求固定的起飞、升高、搜索及降落序列')
        qr_offset = calls[5][1]
        calls[5] = ('landmark_search', False)
    names = [name for name, _ in calls]
    if (names[:3] != ['lidar_init','takeoff','hold'] or names[-2:] != ['land','wait_for_lock']
            or any(n not in ('move_to','yaw_to','hold','altitude_to','orbit_front','landmark_search') for n in names[3:-2])):
        raise ValueError('需要初始化、起飞、保持、可选航段、降落和上锁确认')
    route = tuple(calls[3:-2])
    if len(route) > 24 or sum(v for n,v in route if n == 'hold') > 60:
        raise ValueError('航段过多或累计停留超限')
    if 'orbit_front' in names:
        if names.count('orbit_front') != 1 or names[-3] != 'orbit_front' or 'move_to' in names:
            raise ValueError('绕行必须从起点开始，完成后直接降落')
    if 'landmark_search' in names:
        allowed_heights = ((1., .8), (1.45, .8)) if qr_offset is not None else ((1.45, .8),)
        if (names[3:-2] != ['altitude_to', 'hold', 'landmark_search']
                or calls[1][1] != .8 or route[0][1] not in allowed_heights):
            raise ValueError('地标任务要求从起点起飞至 0.8 m、保持、升至任务规定的搜索高度、保持，再搜索和降落')
    return Plan(calls[1][1], calls[2][1], route, qr_offset)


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
    """LIO height feedback with rate-limited translation to PX4 local altitude."""
    def __init__(self, plan, start):
        self.plan = plan
        self.start = self.last = start
        self.h = self.v = self.lio_bias = 0.
        self.stable = self.hold = None
        self.phase = 'takeoff'

    def step(self, now, local_up, tof, acceleration, *, velocity_up, lio_up=None):
        dt = now-self.last
        if not 0 < dt <= .45 or not all(map(math.isfinite, (local_up, acceleration, velocity_up))):
            raise ValueError('采样超时或非有限数据')
        height = local_up if lio_up is None else lio_up
        outside = not math.isfinite(height) or not -.2 <= height <= 1.85
        shock = abs(acceleration) > 6
        if outside or shock:
            # This tick is rejected before flight.py writes the normal height CSV.
            trips = '+'.join(name for name, hit in (
                ('height', outside), ('accel', shock)) if hit)
            raise ValueError(
                f'超出垂直包线 trip={trips} t={now:.6f} '
                f'px4_m={local_up:.9f} lio_m={height:.9f} diff_m={local_up-height:.9f} '
                f'az_mps2={acceleration:.6f} vz_up_mps={velocity_up:.6f} bias_m={self.lio_bias:.6f}')
        self.last = now
        self.h, self.v = height, velocity_up
        error = local_up-height-self.lio_bias
        self.lio_bias += max(-.08*dt, min(.08*dt, error*min(1.,3*dt)))
        if self.phase == "route":
            return self.plan.height
        if now-self.start > 10+self.plan.height/.35+self.plan.seconds:
            raise ValueError('起飞或保持超时')
        feedback = self.h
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
        return target + self.lio_bias + max(-.12, min(.12, .35*(target-feedback)-.12*self.v))


def position_valid(flags):
    # PX4 v1.17 sets bit 128 for vehicle_at_rest as well as fake position
    # fusion. Bit 256 independently reports active horizontal aiding.
    required = 1 | 2 | 4 | 8 | 32 | 256
    return (flags & required) == required and not flags & (1024 | 2048)
