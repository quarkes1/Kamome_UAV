"""Offline full flight review. Never assume a target exists on the first frame."""
import csv
import json
from pathlib import Path
import sys
import cv2 as cv
import numpy as np
from marker import detect
from pattern import wrap

def review(video, aligned, output):
    history=[]
    locked=False
    with (video/'camera.mjpg').open('rb') as f, (video/'frames.csv').open() as idx, aligned.open() as tel, output.open('x') as out:
        for row,x in zip(csv.DictReader(tel),csv.DictReader(idx),strict=True):
            assert row['frame']==x['index']
            t=float(row['monotonic_s'])
            if not row['tof_up_m']:
                history=[]
                locked=False
                continue
            f.seek(int(x['offset']))
            frame=cv.imdecode(np.frombuffer(f.read(int(x['bytes'])),np.uint8),cv.IMREAD_REDUCED_COLOR_2)
            if frame is None:raise IOError(x['index'])
            h=float(row['tof_up_m'])
            result=detect(frame[::-1,::-1],h)
            data=dict(frame=int(x['index']),time=t,height=h)
            if result:
                z,a=result
                if history:
                    prev,delta,angle=history[-1]
                    if t-prev>.2 or abs(z-delta)>.09 or abs(wrap(angle-a))>.17:history=[]
                history=(history+[(t,z,a)])[-6:]
                data.update(forward=z.real,right=z.imag,yaw_rad=a)
            else:
                history=[]
            now=len(history)==6
            data['event']='acquired' if now and not locked else 'lost' if locked and not now else 'tracking' if now else 'candidate' if result else 'unseen'
            locked=now
            out.write(json.dumps(data)+'\n')

if __name__=='__main__':
    review(*map(Path,sys.argv[1:]))
