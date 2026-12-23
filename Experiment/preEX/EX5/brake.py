"""EX5 isolated forward braking trial. No actuator or transport interface."""
from collections import deque
import math
import numpy as np
from observed import FlatReference, proximity
from obstacle_map import centers, PAD
from sphere import Mount, RADIUS
from route import Route, wrap
from flight_guard import corridor

# The swept route must remain clear even if the test trigger never fires.
LEAD=.30


def front_surface(scan):
    """Require real returns from a broad front surface at flight height."""
    x,y,z=scan
    take=(np.isfinite(scan).all(axis=0)&(x<0)&(np.abs(y)<.22)&(z>.28)&(z<.72)&(-x<1.80))
    if take.sum()<12:
        return None
    distance=-x[take]
    d=float(np.percentile(distance,10))
    same=np.abs(distance-d)<.08
    if (same.sum()<4 or np.ptp(y[take])<.15 or np.ptp(z[take])<.10):
        return None
    return d


class TrialReference:
    """Ground qualification only for the fixed one-leg trial. Never mask any point."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.flat=FlatReference()
        self.window=deque(maxlen=12)
        self.last=self.mount=self.distance=None
        self.reason='等待静止点云和前方实物'

    def sample_allowed(self,gate,sa):
        # A high SA alone must never qualify a mission at startup or after a fault.
        return not sa or (gate.low and gate.since is None and self.mount is not None)

    def observe(self,mem,tof):
        if mem.fault or mem.pose is None:
            self.reset()
            return None
        if self.last==mem.last:
            return self.mount
        pos,rot=mem.pose
        if (not math.isfinite(tof) or not .04<tof<.50 or rot[2,2]<.99 or
            np.linalg.norm(pos-mem.anchor)>.04 or
            self.last is not None and not 0<mem.last-self.last<.35):
            self.reset()
            return None
        self.last=mem.last
        self.mount=None
        self.flat.update(mem)
        d=front_surface(mem.scan)
        if d is None or not 1.29<=d<=1.37:
            self.window.clear()
            self.reason='未确认前方固定实物或距离超出试验窗口'
            return None
        self.window.append((d,tof))
        self.reason=f'实物稳定采样 {len(self.window)}/12'
        if len(self.window)<12:
            return None
        distances,heights=zip(*self.window)
        if np.ptp(distances)>.06 or np.ptp(heights)>.02:
            self.reason='目标或辅助测距不稳定'
            return None
        if self.flat.level is None or not .20<=-self.flat.level<=.36:
            self.reason='缺少稳定平地高度层'
            return None
        self.distance=float(np.median(distances))
        self.mount=Mount(0.,0.,None,max(.30,-self.flat.level))
        self.reason=f'实物 {self.distance:.3f}m 平地格 {self.flat.support}'
        return self.mount


def _hit(scan,lever,lead=0.,margin=0.):
    valid=np.isfinite(scan).all(axis=0)&(np.sum(scan**2,axis=0)>.001**2)
    if not valid.any():
        return '无有效雷达回波'
    body=scan[:,valid].copy()
    body[0]+=lead
    nearest=proximity(body,margin,lever)
    if nearest['hit']:
        return f"d={nearest['distance']:.3f}m R={RADIUS:.2f}m 余量={margin:.3f}m"
    return None


def phase_check(mem,raw,mount,tof_rise,*,airborne,phase,index):
    """The flight supervisor supplies PX4's confirmed in-air state each tick."""
    if airborne:
        return check(mem,raw,mount,tof_rise,moving=phase=='route' and index==0)
    if phase=='route':
        return '未确认在空中，禁止平移'
    # Before liftoff, check the launch column including any unpaired scan.
    # The separate FlightGuard still checks the complete map and both legs.
    if mem.fault or not mount or mem.pose is None or mem.frames<12 or not len(mem.ids):
        return mem.fault or '起飞通道地图或参考无效'
    pos,rot=mem.pose
    if rot[2,2]<.96 or not math.isfinite(tof_rise) or abs(pos[2]-mem.anchor[2]-tof_rise)>.12:
        return '起飞姿态或测距不一致'
    for scan in ((raw,) if raw is mem.scan else (raw,mem.scan)):
        valid=np.isfinite(scan).all(axis=0)&(np.sum(scan**2,axis=0)>.001**2)
        if not valid.any():
            return '起飞通道无有效点云'
        remaining=max(0.,.80-(pos[2]-mem.anchor[2]))
        issue=corridor(rot@scan[:,valid],(0.,0.,0.),(0.,0.,remaining),RADIUS,mount)
        if issue:
            return '起飞通道 '+issue
    return None


def check(mem,raw,mount,tof_rise,*,moving=False):
    """Check the live and historical body sphere before any predictive test."""
    if mem.fault or mem.pose is None or mem.frames<12 or not len(mem.ids) or not mount:
        return mem.fault or '试验地图或参考无效'
    pos,rot=mem.pose
    if rot[2,2]<.96 or not math.isfinite(tof_rise):
        return '试验姿态或测距无效'
    lever=mount.ground_height
    for points in ((raw,) if raw is mem.scan else (raw,mem.scan)):
        issue=_hit(points,lever)
        if issue:
            return '当前球实时 '+issue
    world=centers(mem.ids)+mem.anchor[:,None]
    body=rot.T@(world-pos[:,None])
    issue=_hit(body,lever,margin=PAD)
    if issue:
        return '当前球历史 '+issue
    if abs(pos[2]-mem.anchor[2]-tof_rise)>.12:
        return '测距与起飞地面不一致'
    if moving:
        issue=_hit(raw,lever,LEAD)
        if issue:
            return Prediction(f'前探球实时 前探={LEAD:.2f}m '+issue)
        issue=_hit(body,lever,LEAD,PAD)
        if issue:
            return Prediction(f'前探球历史 前探={LEAD:.2f}m '+issue)
    return None


class Prediction(str):
    """Only this event can initiate the planned braking sequence."""


class TrialRoute(Route):
    """Only one outbound leg. A safety failure always overrides normal return."""
    state='前移'
    speed=None
    lio_offset=None
    phase_start=None
    settled=None

    def _switch(self,state,now):
        self.state=state
        self.phase_start=now
        self.settled=None
        self.log(f'制动试验 {state} t={now:.3f}')

    def _hold(self,now,ok,seconds):
        if not ok:
            self.settled=None
        elif self.settled is None:
            self.settled=now
        return self.settled is not None and now-self.settled>=seconds

    def update(self,now,controller,pos,yaw,points,tof,ref,*,problem='缺少球形检测结果'):
        dt=now-self.last
        self.last=now
        p=(complex(*pos)-self.origin)/self.rotation
        heading=wrap(yaw-self.initial)
        if not all(map(math.isfinite,(*pos,yaw,tof))) or abs(p)>1.8 or abs(p-self.xy)>.65:
            raise ValueError('航迹偏离或定位无效')
        predicted=isinstance(problem,Prediction)
        fault=None if predicted else problem
        in_route=controller.phase=='route'
        if not 0<dt<=.20:
            fault=fault or '试验控制间隔异常'
        if self.speed is None or not math.isfinite(self.speed) or self.speed>.25:
            fault=fault or '试验水平速度无效或超限'
        if abs(p.imag)>.12 or abs(heading)>.15 or abs(p-self.xy)>.15 or p.real>.32:
            fault=fault or '试验跟踪偏差超限'
        if in_route:
            if self.lio_offset is None or not math.isfinite(abs(self.lio_offset)) or abs(p-self.lio_offset)>.10:
                fault=fault or '试验定位不一致'
            if max(abs(tof-.8),abs(controller.h-.8))>.25:
                fault=fault or '试验高度偏离'
            if self.phase_start is None:
                self._switch('前移',now)
            if now-self.phase_start>8:
                fault=fault or '试验阶段超时'
            if not predicted and not self.index and (p.real>=.26 or self.xy.real>=.28):
                fault=fault or '试验行程用尽，未命中'
        if predicted and (not in_route or self.index or p.real<.04):
            fault=fault or '前探命中过早或阶段错误'
        if self.stop.reason is None and fault:
            self.stop_height=controller.h
        if self.stop.check(self,pos,yaw,fault):
            return self.stop_height
        if not in_route:
            return ref
        if predicted:
            self.xy=p
            self.index=1
            self.log(f'实物触发 前移={p.real:.3f}m 高度={controller.h:.3f}m {problem}')
            self._switch('制动悬停',now)
        stable=self.speed<.05 and abs(controller.v)<.08 and abs(controller.h-.8)<.10
        if self.state=='前移':
            self.xy=complex(min(.28,self.xy.real+.08*dt),0.)
        elif self.state=='制动悬停':
            if self._hold(now,stable and abs(p-self.xy)<.05,2.):
                self._switch('原路返回',now)
        elif self.state=='原路返回':
            distance=abs(self.xy)
            self.xy=self.xy*max(0.,1.-.08*dt/distance) if distance else 0j
            home=not self.xy and abs(p)<.05 and abs(self.lio_offset)<.06
            if self._hold(now,stable and home,1.):
                self._switch('起点降落',now)
                controller.phase='land'
        return .8
