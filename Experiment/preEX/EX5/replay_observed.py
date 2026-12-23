"""Replay static EX5 scans, then model motion with the forward view occluded."""
from pathlib import Path
import json
import numpy as np
from observed import FlatReference, Memory, report
from obstacle_map import rotation


def replay(path):
    mem=Memory()
    ref=FlatReference()
    with np.load(path) as raw:
        for i,stamp in enumerate(raw['stamp']):
            mem.observe(stamp,raw[f'p{i}'],raw['pose'][i])
            ref.update(mem)
        pos=raw['pose'][-1].copy()
    frame=report(mem,ref)
    if 'error' in frame:
        raise RuntimeError(frame)
    print(path.name,'static',json.dumps(frame,ensure_ascii=False))
    forward=-rotation(pos[3:])[:2,0]
    forward/=np.linalg.norm(forward)
    # Only the rear sensor ray remains. This is synthetic, never a flight log.
    for j in range(1,53):
        pose=pos.copy()
        pose[2]+=min(.8,j*.04)
        pose[:2]+=forward*max(0,j-20)*.025
        mem.observe(stamp+.1*j,np.array([[5.],[0.],[0.]]),pose)
        result=report(mem,ref)
        if 'error' in result:
            raise RuntimeError(result)
        if j>=20 and result['history']['hit']:
            print('synthetic blind, rise 0.8 m, forward',round((j-20)*.025,3),
                  'm, live',result['live'],'map',result['history'])
            break
    else:
        print('synthetic blind, no history hit through 0.8 m')


if __name__=='__main__':
    folder=Path(__file__).resolve().parents[3]/'logs/261222/EX5-stool'
    for path in sorted(folder.glob('*.npz')):
        replay(path)
