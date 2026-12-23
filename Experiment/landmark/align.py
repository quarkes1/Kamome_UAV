"""Offline join with Jetson height CSV and LIO klog, preserving missing data."""
import bisect
import csv
import json
from pathlib import Path
import sys

def nearest(rows, t, limit, width):
    i = bisect.bisect_left(rows, (t,))
    row = min(rows[max(i-1,0):i+1], key=lambda r:abs(r[0]-t), default=None)
    if row is None or abs(row[0]-t)>limit:
        return ['']*width
    return [round((row[0]-t)*1000,2), *row[1:]]

def align(folder, height, klog):
    meta = json.loads((folder/'meta.json').read_text())
    start = (int(klog.stem)-meta['unix_ns']+meta['monotonic_ns'])/1e9
    with height.open() as f:
        h = sorted((float(r['monotonic_s']),r['px4_up_m'],r['tof_up_m'],r['tof_raw_cm'])
                   for r in csv.DictReader(f))
    with klog.open() as f:
        pose = sorted((start+t,*xyz,yaw,phase) for t,xyz,yaw,phase,_ in map(json.loads,f))
    with (folder/'frames.csv').open() as f:
        frames = list(csv.DictReader(f))
    out = []
    for frame in frames:
        t = int(frame['monotonic_ns'])/1e9
        out.append([frame['index'],t,*nearest(h,t,.10,4),*nearest(pose,t,.25,6)])
    if not any(r[2]!='' and r[6]!='' for r in out):
        raise ValueError('No common time interval')
    with (folder/'aligned.csv').open('x',newline='') as f:
        w = csv.writer(f)
        w.writerow('frame,monotonic_s,height_dt_ms,px4_up_m,tof_up_m,tof_raw_cm,lio_dt_ms,forward_m,right_m,up_m,yaw_rad,phase'.split(','))
        w.writerows(out)

if __name__=='__main__':
    align(*map(Path,sys.argv[1:]))
