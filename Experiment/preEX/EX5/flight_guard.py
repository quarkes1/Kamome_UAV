"""EX5 occupied-volume veto. No command output and no authority to clear other vetoes."""
import math
import numpy as np
from obstacle_map import CELL, PAD, RADIUS, centers
from sphere import floor_cells


def corridor(xyz, start, end, radius, mount=None):
    """Continuous XY projection times a conservative vertical interval.

    Full voxel half diagonal is added once. Bound tilt at the supervisor's
    cos(tilt) >= .96 interlock, including the unresolved vertical lever arm.
    """
    a,b=np.asarray(start,float),np.asarray(end,float)
    if not np.isfinite([*a,*b,radius]).all() or not xyz.shape[1]:
        return '航段或地图无效'
    lever=max(.30,mount.ground_height) if mount else .30
    if mount and mount.up is not None:
        lever=mount.up
    lateral=math.hypot(mount.forward,mount.right) if mount else 0.
    limit=max(RADIUS,radius)+PAD+.28*lever+lateral
    x,y,z=xyz
    dx,dy=b[:2]-a[:2]
    d=dx*dx+dy*dy
    u=x-a[0]; v=y-a[1]
    if d>0:
        t=np.clip((u*dx+v*dy)/d,0.,1.)
        u=u-dx*t
        v=v-dy*t
    dz=np.maximum(0.,np.maximum(min(a[2],b[2])-lever-z,z-max(a[2],b[2])))
    d2=u*u+v*v+dz*dz
    i=int(d2.argmin())
    if d2[i]<=limit*limit:
        return (f'航段占用 格心=({x[i]:.2f},{y[i]:.2f},{z[i]:.2f}) '
                f'距离下界={math.sqrt(d2[i]):.3f}m 阈值含余量={limit:.3f}m')
    return None


class FlightGuard:
    def __init__(self, plan):
        self.plan=plan
        self.launch=None
        self.cache=None

    def _frame(self, memory):
        pos,rot=memory.pose
        forward=-rot[:2,0].copy()
        norm=np.linalg.norm(forward)
        if norm<.95 or rot[2,2]<.96:
            raise ValueError('建图姿态超限')
        forward/=norm
        # In camera_init (+Z up), body right is clockwise from forward.
        return pos.copy(),forward,np.array([forward[1],-forward[0]])

    def _target(self, frame, f, r):
        origin,forward,right=frame
        target=origin.copy()
        target[:2]+=f*forward+r*right
        target[2]+=self.plan.height
        return target

    def evaluate(self, memory, mount, index=None, phase=None):
        if memory.fault or memory.pose is None or memory.frames<12 or not len(memory.ids):
            return memory.fault or '等待有效世界地图'
        if index is not None and self.launch is None:
            return '缺少交接时的世界坐标'
        key=(memory,memory.last,mount,index,phase)
        if self.cache and key==self.cache[0]:
            return self.cache[1]
        try:
            current=self._frame(memory)
            frame=current if index is None else self.launch
            xyz=centers(memory.ids)+memory.anchor[:,None]
            if mount:
                # Exclude only measured, independently identified floor cells.
                ground=floor_cells(mount,xyz-memory.anchor[:,None],memory.low,memory.high,CELL)
                xyz=xyz[:,~ground]
            result=self._evaluate(xyz,current[0],frame,mount,index,phase)
        except (ValueError,IndexError,FloatingPointError) as exc:
            result='航段预检无效 '+str(exc)
        self.cache=(key,result)
        if index is None:
            self.launch=frame if result is None else None
        return result

    def _evaluate(self, xyz, pos, frame, mount, index, phase):
        here=pos
        if index is None or phase in ('takeoff','hold'):
            above=self._target(frame,0,0)
            problem=corridor(xyz,here,above,RADIUS,mount)
            if problem:
                return '起飞 '+problem
            here=above
        steps=enumerate(self.plan.route) if index is None else [(index,self.plan.route[index])]
        for i,(name,args) in steps:
            if name=='move_to':
                f,r,radius=args
                target=self._target(frame,f,r)
            elif name in ('hold','yaw_to'):
                if index is None:
                    continue
                target,radius=here,RADIUS
            else:
                return '预检不支持 '+name
            problem=corridor(xyz,here,target,radius,mount)
            if problem:
                return f'第{i+1}条 {name} '+problem
            here=target
        if index is None or index==len(self.plan.route)-1:
            bottom=here.copy()
            bottom[2]=frame[0][2]
            problem=corridor(xyz,here,bottom,RADIUS,mount)
            if problem:
                return '降落路径 '+problem
        return None
