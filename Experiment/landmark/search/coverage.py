"""Stationary MID-360 evidence, relative to sensor origin. Never grants clearance."""
import sys
from pathlib import Path
import numpy as np
from rosbag2_py import SequentialReader, StorageOptions, ConverterOptions
from cloud import unpack
from route import clearance
from pattern import PATROL, SWEEP


def report(folder):
    r=SequentialReader()
    r.open(StorageOptions(uri=str(folder/'lidar'),storage_id='mcap'),ConverterOptions('',''))
    threshold=int((folder/'first-ready').read_text())
    bins=[]
    ground=[]
    ceiling=[]
    n=0
    grid=set()
    gaps=[]
    while r.has_next():
        topic,data,t=r.read_next()
        if topic!='/livox/lidar' or t<threshold:continue
        n+=1
        x,y,z=unpack(data)
        gaps.append([clearance((x,y,z),i*np.pi/4) for i in range(8)])
        d=np.hypot(x,y)
        ok=np.isfinite(x+y+z)&(d>.12)&(d<5)
        ground.append(int((ok&(d<.48)&(z<-.15)).sum()))
        ceiling.append(int((ok&(d<.48)&(z>.15)).sum()))
        close=ok&(np.abs(z)<.35)
        pts=np.column_stack((-x[close],y[close]))
        for k in np.unique(np.floor(pts/.04).astype(int),axis=0):
            grid.add(tuple(k))
        dirs=(np.floor((np.degrees(np.arctan2(pts[:,1],pts[:,0]))+22.5)/45).astype(int)%8)
        ranges=np.hypot(*pts.T)
        bins.append([np.percentile(ranges[dirs==i],5) if np.sum(dirs==i)>=5 else np.nan for i in range(8)])
    if not n:raise ValueError('no lidar')
    print('scans',n,'ground/overhead median hits within 0.48m',
          np.median(ground),np.median(ceiling))
    print('sector p05 median m, from forward clockwise',np.round(np.nanmedian(bins,axis=0),3))
    a=np.array(gaps)
    print('EX6 8 headings min third return m',np.round(a.min(axis=0),3))
    print('EX6 missing or blocked headings',np.sum(~np.isfinite(a)|(a<.8),axis=0))
    print('occupied XY cells at sensor height ±0.35 m',len(grid))
    print('uncertified: ground-level samples cannot verify flight-height corridors')
    print('patrol and sweep nominal max axis',max(max(abs(z.real),abs(z.imag)) for z in PATROL+SWEEP))


if __name__=='__main__':report(Path(sys.argv[1]))
