"""Check raw K230 negative samples and independently measured cover scale."""
import csv,sys,statistics
from pathlib import Path
import cv2 as cv
import numpy as np
from marker import detect

cv.setNumThreads(1)
p=Path(sys.argv[1])
rows=list(csv.DictReader((p/'frames.csv').open()))
if (p/'cover.csv').exists():
    cover=list(csv.DictReader((p/'cover.csv').open()))
    scale=statistics.median(float(r['h'])*.5*(float(r['tof_up'])+.1326)/.19 for r in cover)
    print('measured f in half-resolution pixels',scale,flush=True)
    assert abs(scale/584-1)<.06
    base=next(int(x['offset']) for x in rows if int(x['monotonic_ns'])>=1172000000000)
    samples=[(rows[int(r['frame'])],[float(r['tof_up'])]) for r in cover]
    f=(p/'flight.mjpg').open('rb')
else:
    samples=[(r,[.60,.8,1.1,1.45]) for r in rows]
    base=0
    f=(p/'camera.mjpg').open('rb')
hits=[]
for row,heights in samples:
    f.seek(int(row['offset'])-base)
    a=cv.imdecode(np.frombuffer(f.read(int(row['bytes'])),np.uint8),cv.IMREAD_REDUCED_COLOR_2)
    assert a.shape==(540,960,3)
    for h in heights:
        if detect(a[::-1,::-1],h):hits.append((row['index'],h))
print('frames',len(samples),'candidates',len(hits),hits[:5])
assert samples and not hits
