"""Evaluate Gazebo truth independently of the mission controller."""
import cmath
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent


def check(ok, label):
    if not ok:
        raise ValueError(label)


def verify(case, raw):
    check('Disarmed by landing' in raw and 'lock height=0.0' in raw, 'missing touchdown/disarm')
    landing = float(re.search(r'landed error=([\d.]+)',raw)[1])
    check(landing < .15, 'landing error')
    rows = [line.split() for line in raw.splitlines() if ' trace ' in line]
    trace = [(float(t),int(i),complex(float(x),float(y)),float(h)) for t,_,i,x,y,h,_,_ in rows]
    def stamp(pattern):
        return float(re.search(r'([\d.]+) '+pattern,raw)[1])
    check(stamp('begin 0')-stamp('hold height') >= 2.89, 'initial hold')
    peak = max(h for t,i,p,h in trace)
    print(f'{case}: peak={peak:.3f} landing={landing:.4f}',end=' ')
    if case=='ceiling':
        check('altitude blocked=' in raw and 'begin 1' not in raw and peak<1.3,'climb obstruction')
        print('climb cancelled')
        return
    upper = [h for t,i,p,h in trace if i==1]
    check(stamp('end 1')-stamp('begin 1')>=2.89 and min(upper)>=1.52 and max(upper)<=1.68,'high hold')
    print(f'hold={min(upper):.3f}..{max(upper):.3f}',end=' ')
    if case=='below':
        check(stamp('descent clear')-stamp('descent blocked')>=1.0 and 'begin 3' not in raw,'descent guard')
        print('held until clear')
        return
    orbit = [(p,h) for t,i,p,h in trace if i==3]
    check(abs(orbit[0][1]-.8)<.08,'return altitude')
    positions = [p-1 for p,h in orbit]
    low,high = min(h for p,h in orbit),max(h for p,h in orbit)
    check(low>=.72 and high<=.88,'orbit altitude')
    radial = max(abs(abs(z)-1) for z in positions)
    turns = -sum(cmath.phase(b/a) for a,b in zip(positions,positions[1:]))/math.tau
    check(radial<.16,'radius deviation')
    if case=='normal':
        check(abs(turns-2)<.025 and 'blocked=' not in raw,'two full turns')
    elif case=='blocked':
        check('orbit blocked=' in raw and 'retrace angle=' in raw and 'return blocked' not in raw,'retrace')
        check(abs(turns)<.025 and max(abs(p) for p,h in orbit)>.5,'blocked return')
    print(f'orbit={low:.3f}..{high:.3f} radial_error={radial:.3f} net_turns={turns:.4f}')


if __name__=='__main__':
    root = Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'evidence'
    for scenario in ('normal','blocked','ceiling','below'):
        verify(scenario,(root/(scenario+'.log')).read_text())
