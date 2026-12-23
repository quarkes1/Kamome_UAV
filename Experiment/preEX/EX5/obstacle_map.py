"""Per-sortie EX5 memory in FAST-LIO camera_init coordinates. No control I/O."""
import math
import numpy as np
from sphere import floor_cells, RADIUS, hazard

CELL = .05
PAD = math.sqrt(3)*CELL/2
LIMIT = 90000


def rotation(q):
    if not .98 < math.hypot(*q) < 1.02:
        raise ValueError('定位姿态无效')
    w,x,y,z = np.asarray(q)/math.hypot(*q)
    return np.array([[1-2*(y*y+z*z),2*(x*y-z*w),2*(x*z+y*w)],
                     [2*(x*y+z*w),1-2*(x*x+z*z),2*(y*z-x*w)],
                     [2*(x*z-y*w),2*(y*z+x*w),1-2*(x*x+y*y)]])


def keys(p):
    i,j,k = np.floor(p/CELL).astype(np.int32)
    return ((i+128)*256+j+128)*256+k+128


def centers(ids):
    return (np.array([ids//65536,ids//256%256,ids%256])-127.5)*CELL


def angles(p):
    x,y,z=p
    # Half-degree bins. A missing bin never constitutes negative evidence.
    return (np.floor((np.arctan2(y,x)+np.pi)*360/np.pi).astype(int)%720*361+
            np.floor((np.arctan2(z,np.hypot(x,y))+np.pi/2)*360/np.pi).astype(int))


class Memory:
    def __init__(self):
        self.anchor = self.last = self.pose = self.scan = None
        self.ids = np.empty(0,np.int32)
        self.misses = np.empty(0,np.uint8)
        self.low = self.high = np.empty(0)
        self.frames = 0
        self.fault = None

    def observe(self, stamp, points, pose):
        if self.fault or stamp == self.last:
            return
        pos=np.array(pose[:3],dtype=float)
        if not np.isfinite([stamp,*pose]).all() or not .98 < math.hypot(*pose[3:]) < 1.02:
            self.fault='地图位姿无效'
            return
        if self.last is not None and (not 0 < stamp-self.last < .35 or
                                      math.dist(pos,self.pose[0])>.35):
            self.fault='地图时间或位置跳变'
            return
        rot=rotation(pose[3:])
        if self.anchor is None:
            self.anchor=pos.copy()
        origin=pos-self.anchor
        dist=np.sqrt(np.sum(points*points,axis=0))
        valid=np.isfinite(dist)&(dist>.001)&(dist<100)
        rays=points[:,valid]
        if not rays.size:
            self.fault='地图无有效点'
            return
        world=rot@rays+origin[:,None]
        local=world[:,(np.sum(world[:2]**2,axis=0)<3.2**2)&(world[2]>-.6)&(world[2]<2.1)]
        hits=np.unique(keys(local))
        if len(self.ids):
            old=centers(self.ids)-origin[:,None]
            depth=np.linalg.norm(old,axis=0)
            body=rot.T@old
            # A closer or same-bin return vetoes clearing. Demand a ray through
            # the inner part of the cell, beyond its far face, on three scans.
            bins=angles(rays)
            nearest=np.full(720*361,np.inf,dtype=np.float32)
            np.minimum.at(nearest,bins,dist[valid])
            b=angles(body)
            clear=(depth<2.0)&np.isfinite(nearest[b])&(nearest[b]>depth+PAD+.10)
            idx=np.flatnonzero(clear)
            if idx.size:
                lookup=np.full(720*361,-1,np.int32)
                lookup[bins]=np.arange(len(bins))
                through=rays[:,lookup[b[idx]]]
                along=np.sum(body[:,idx]*through,axis=0)/np.sum(through**2,axis=0)
                clear[idx] &= np.linalg.norm(body[:,idx]-through*along,axis=0)<CELL*.30
            self.misses=np.where(clear,self.misses+1,0).astype(np.uint8)
            keep=self.misses<3
            self.ids,self.misses=self.ids[keep],self.misses[keep]
            self.low,self.high=self.low[keep],self.high[keep]
        merged,inv=np.unique(np.concatenate((self.ids,hits)),return_inverse=True)
        if len(merged)>LIMIT:
            self.fault='地图容量不足，禁止继续'
            return
        votes=np.zeros(len(merged),np.uint8)
        votes[inv[:len(self.ids)]]=self.misses
        votes[inv[len(self.ids):]]=0
        low,high=np.full(len(merged),np.inf),np.full(len(merged),-np.inf)
        low[inv[:len(self.ids)]]=self.low
        high[inv[:len(self.ids)]]=self.high
        cells=np.searchsorted(merged,keys(local))
        np.minimum.at(low,cells,local[2])
        np.maximum.at(high,cells,local[2])
        self.low,self.high=low,high
        self.ids,self.misses=merged,votes
        self.last,self.pose,self.scan=stamp,(pos,rot),points
        self.frames+=1

    def history(self, mount, requested=.8):
        """Independent map evidence for ground tests. No hit does not certify clearance."""
        if self.fault or self.pose is None or mount is None:
            return self.fault or '等待地图及地面标定'
        pos,rot=self.pose
        return self._history(mount,requested,pos-self.anchor,rot,False)

    def check(self, mount, tof_rise, requested=.8):
        if self.fault:
            return self.fault
        if self.pose is None or mount is None:
            return '等待地图及地面标定'
        pos,rot=self.pose
        origin=pos-self.anchor
        live=hazard(self.scan,mount,rot[2],origin[2],tof_rise,requested,pose=(origin,rot))
        if live and live!='下方地面覆盖不足':
            return live
        return self._history(mount,requested,origin,rot,live is not None)

    def _history(self,mount,requested,origin,rot,require_floor):
        world=centers(self.ids)
        # Only a calibrated fixed floor may be excluded. The measured floor
        # samples are kept separately so voxel quantisation cannot lift it.
        off=world-origin[:,None]
        body=rot.T@off
        x,y,z=body
        lever=np.clip(-z,0,mount.ground_height) if mount.up is None else mount.up
        d2=(mount.forward-x)**2+(mount.right+y)**2+(z+lever)**2
        ground=floor_cells(mount,world,self.low,self.high,CELL)
        hits=(d2<=(max(RADIUS,requested)+PAD)**2)&~ground
        if hits.any():
            return f'记忆障碍 d={math.sqrt(float(d2[hits].min())):.3f}m'
        if self.frames<12:
            return '等待静态地图'
        if require_floor:
            # Historical floor coverage may bridge an occlusion, never invent it.
            near=ground&(np.sum(off[:2]**2,axis=0)<=RADIUS**2)
            bins=np.floor((np.arctan2(off[1,near],off[0,near])+np.pi)*4/np.pi).astype(int)%8
            if np.any(np.bincount(bins,minlength=8)<3):
                return '历史及实时下方覆盖不足'
        return None


class WorldSnapshot:
    """Frozen FAST-LIO map for uncalibrated, read-only proximity checks."""
    def __init__(self, memory):
        if memory.fault or memory.frames < 12 or not len(memory.ids):
            raise ValueError(memory.fault or '初始地图证据不足')
        self.xyz = centers(memory.ids) + memory.anchor[:,None]
        self.xyz.flags.writeable = False

    def nearest(self, pose, radius=RADIUS):
        # Horizontal mount is centred. Without a measured lever arm, protect
        # the whole segment up to 30 cm below the optical centre. No floor mask.
        if len(pose)!=7 or not np.isfinite(pose).all() or not math.isfinite(radius):
            raise ValueError('世界坐标位姿或半径无效')
        axis = rotation(pose[3:])[:,2]
        off = self.xyz-np.asarray(pose[:3])[:,None]
        lever = np.clip(-np.einsum('i,ij->j',axis,off),0.,.30)
        delta = off+axis[:,None]*lever
        d2 = np.einsum('ij,ij->j',delta,delta)
        i = int(np.argmin(d2))
        distance = math.sqrt(d2[i])
        return distance<=max(RADIUS,radius)+PAD, distance, self.xyz[:,i].copy()

    def segment(self, start, end, radius=RADIUS):
        """Read-only swept sphere against occupied cells; no claim on unknown space.

        Linear optical-centre translation with fixed body up (yaw may change).
        Bound the unknown vertical lever arm by sampling it every 5 cm and
        enlarging the test by half that spacing. Translation is continuous.
        """
        p,q=np.asarray(start,dtype=float),np.asarray(end,dtype=float)
        if p.shape!=(7,) or q.shape!=(7,) or not np.isfinite([p,q]).all() or not math.isfinite(radius):
            raise ValueError('航段输入无效')
        axis=rotation(p[3:])[:,2]
        if not np.allclose(axis,rotation(q[3:])[:,2],atol=1e-7,rtol=0):
            raise ValueError('姿态倾角发生变化，须分段复核')
        step=q[:3]-p[:3]
        length2=float(step@step)
        delta=self.xyz-p[:3,None]
        best=np.inf
        for lever in np.linspace(0.,.30,7):
            off=delta+lever*axis[:,None]
            if length2:
                t=np.clip(np.einsum('i,ij->j',step,off)/length2,0.,1.)
                off=off-step[:,None]*t
            sq=np.einsum('ij,ij->j',off,off)
            i=int(np.argmin(sq))
            if sq[i]<best:
                best,index=float(sq[i]),i
        d=math.sqrt(best)
        return d<=max(RADIUS,radius)+PAD+.025,d,self.xyz[:,index].copy()
