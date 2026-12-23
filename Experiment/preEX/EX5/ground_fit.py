"""Gravity-aligned, preflight-only floor fit in the FAST-LIO map frame."""
from collections import deque
from dataclasses import replace
import math
import numpy as np


def columns(points):
    """One vote per horizontal cell. Discard vertical stacks before fitting."""
    x,y,z=points
    rho2=x*x+y*y
    valid=((rho2>.15**2)&(rho2<6.**2)&(z<-.03)&(z>-2.)&
           np.isfinite(points).all(axis=0))
    x,y,z=points[:,valid]
    key=np.floor(x/.08).astype(int)*256+np.floor(y/.08).astype(int)
    ids,inv=np.unique(key,return_inverse=True)
    inv=inv.ravel()
    low=np.full(len(ids),np.inf)
    high=-low.copy()
    np.minimum.at(low,inv,z)
    np.maximum.at(high,inv,z)
    return ids,low,high


def constrained_plane(x,y,z):
    # z = a*x + b*y - h. Sample well-separated triplets deterministically.
    n=len(x)
    rng=np.random.default_rng(5821)
    i,j,k=rng.integers(0,n,(3,256))
    dx,dy,dz=x[j]-x[i],y[j]-y[i],z[j]-z[i]
    ex,ey,ez=x[k]-x[i],y[k]-y[i],z[k]-z[i]
    det=dx*ey-dy*ex
    good=np.abs(det)>.12
    a=(dz[good]*ey[good]-dy[good]*ez[good])/det[good]
    b=(dx[good]*ez[good]-dz[good]*ex[good])/det[good]
    idx=i[good]
    h=a*x[idx]+b*y[idx]-z[idx]
    valid=(np.hypot(a,b)<.04)&(h>.04)
    if not valid.any():
        return None
    a,b,h=a[valid],b[valid],h[valid]
    best=-1
    for start in range(0,len(a),24):
        s=slice(start,start+24)
        residual=np.abs(x[:,None]*a[s]+y[:,None]*b[s]-h[s]-z[:,None])
        votes=(residual<=.015).sum(axis=0)
        j=int(votes.argmax())
        if votes[j]>best:
            best=votes[j]
            mask=residual[:,j]<=.015
    design=np.column_stack((x,y,-np.ones(n)))
    for _ in range(3):
        if mask.sum()<24:
            return None
        coeff,_,rank,_=np.linalg.lstsq(design[mask],z[mask],rcond=None)
        if rank<3:
            return None
        err=design@coeff-z
        mask=np.abs(err)<=.015
    if mask.sum()<24:
        return None
    return coeff,mask,float(np.sqrt(np.mean(err[mask]**2)))


class StaticGround:
    def __init__(self,nominal):
        self.nominal=nominal
        self.scans=deque(maxlen=12)
        self.reset()

    def reset(self):
        self.scans.clear()
        self.last=self.mount=self.fit=None
        self.support=0
        self.reason='等待静止采样'

    def observe(self,stamp,points,rot,tof,origin):
        """rot and origin map a scan to the same frame used by Memory."""
        if (not np.isfinite([stamp,tof,*origin,*rot.ravel()]).all() or
                not .04<tof<.5 or rot[2,2]<.96 or np.linalg.norm(origin)>.08):
            self.reset()
            self.reason='静止位姿或辅助测距无效'
            return None
        if self.last==stamp:
            return self.mount
        if self.last is not None and not 0<stamp-self.last<.35:
            self.reset()
        self.last=stamp
        cols=columns(rot@points+origin[:,None])
        if len(cols[0])<24:
            self.reset()
            self.reason='地面候选回波不足'
            return None
        self.scans.append((tof,*cols))
        if len(self.scans)<12:
            self.reason=f'静止采样 {len(self.scans)}/12'
            return None
        # ToF is independent of proposal, scoring, plane height and inlier selection.
        if np.ptp([s[0] for s in self.scans])>.02:
            self.reset()
            self.reason='辅助 ToF 不稳定'
            return None
        self.mount=self.fit=None
        self.support=0
        keys,lo,hi=(np.concatenate([s[i] for s in self.scans]) for i in (1,2,3))
        ids,inv,counts=np.unique(keys,return_inverse=True,return_counts=True)
        inv=inv.ravel()
        low=np.full(len(ids),np.inf)
        high=-low.copy()
        np.minimum.at(low,inv,lo)
        np.maximum.at(high,inv,hi)
        keep=(counts>=3)&(high-low<=.03)
        ids=ids[keep]
        if len(ids)<24:
            self.reason='稳定水平网格不足'
            return None
        y=((ids+128)%256-128+.5)*.08
        # keys use signed Y offsets; remove the borrow for cells with negative Y.
        x=((ids+128)//256+.5)*.08
        z=.5*(low[keep]+high[keep])
        plane=constrained_plane(x,y,z)
        if plane is None:
            self.reason='无可信重力约束平面'
            return None
        (a,b,h),mask,rms=plane
        angle=np.floor((np.arctan2(y,x)+np.pi)*4/np.pi).astype(int)%8
        radius=np.hypot(x,y)
        for i in range(8):
            part=mask&(angle==i)
            if part.sum()>=4 and np.ptp(radius[part])>=.25:
                self.support+=1
        self.fit=(float(h),self.support,rms,float(mask.mean()))
        self.reason=f'地面候选 {h:.3f}m 支持 {self.support}/8 残差 {rms:.3f}m'
        if (self.support<6 or mask.mean()<.55 or math.hypot(a,b)>.025
                or rms>.012 or h<=.04 or (self.nominal.up is not None and h<=self.nominal.up)):
            return None
        # Check broad spatial support and reject competing lower layers.
        spread=np.linalg.eigvalsh(np.cov(np.vstack((x[mask],y[mask]))))
        if spread[0]<.20**2 or np.count_nonzero(z<a*x+b*y-h-.04)>=max(8,.05*len(z)):
            self.reason+=' 地面分层或分布退化'
            return None
        self.mount=replace(self.nominal,ground_height=float(h),slope_x=float(a),slope_y=float(b))
        return self.mount
