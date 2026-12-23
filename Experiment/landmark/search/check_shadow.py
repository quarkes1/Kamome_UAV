"""Audit the stationary no-target case only. Never a flight authorization."""
import json
import math
from pathlib import Path
import sys

def check(folder):
    rows=[json.loads(x) for x in (folder/'shadow.jsonl').read_text().splitlines()]
    if not rows:
        raise ValueError('empty shadow log')
    phases=[]
    prev=None
    max_gap=0.
    for row in rows:
        t=row['elapsed']
        if not math.isfinite(t) or t<0:
            raise ValueError('invalid time')
        if prev is not None:
            gap=t-prev
            if not 0<gap<=.45:
                raise ValueError(f'invalid frame interval {gap}')
            max_gap=max(max_gap,gap)
        prev=t
        if not phases or row['phase']!=phases[-1][0]:
            phases.append((row['phase'],t))
        if row['observed'] or not 0<=row['cloud_age']<.25:
            raise ValueError(f'unexpected detection or stale cloud at {t}')
        if not all(abs(a)<=.621 for a in row['virtual_target'][:2]) or row['virtual_height']!=1.45:
            raise ValueError('unexpected virtual position or descent')
    print('transitions',phases)
    if [p for p,t in phases]!=['patrol','search','takeover']:
        raise ValueError('incorrect no-target sequence')
    if not 60<=phases[1][1]-phases[0][1]<60.45 or not 30<=rows[-1]['search_seconds']<30.45:
        raise ValueError('unexpected timer')
    print('ticks',len(rows),'max gap',max_gap,'max cloud age',max(r['cloud_age'] for r in rows))
    print('active search',rows[-1]['search_seconds'],'virtual descent absent')
if __name__=='__main__':
    check(Path(sys.argv[1]))
