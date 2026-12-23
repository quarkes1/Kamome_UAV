"""Check EX5 against Gazebo truth, independently of the PX4 controller."""
import math
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
CROSS = [(0,-1),None,(0,0),(0,1),None,(0,0),(-1,0),None,(0,0),(1,0),None,(0,0)]
SQUARE = [(1,0),90,(1,1),180,(-1,1),-90,(-1,-1),0,(1,-1),90,(1,0),180,(0,0)]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(name, raw):
    goals = SQUARE if name == 'square' else CROSS
    rows = [line.split() for line in raw.splitlines() if ' trace ' in line]
    trace = [(float(t),int(i),float(f),float(r),float(h),float(a)) for t,_,i,f,r,h,a,_ in rows]
    begin = re.findall(r'([\d.]+) begin (\d+) (\w+)',raw)
    end = re.findall(r'([\d.]+) end (\d+) (\w+) (\S+)',raw)
    require('lock height=0.0' in raw and 'Disarmed by landing' in raw, 'missing disarm')
    require(len(begin)==len(end)==len(goals), 'incomplete sequence')
    landed = float(re.search(r'landed error=([\d.]+)',raw)[1])
    require(landed < .15, 'landing offset')
    hold = float(re.findall(r'([\d.]+) hold height=',raw)[-1])
    require(float(begin[0][0])-hold >= 2.9, 'initial hold')
    flight = [row for row in trace if row[0] >= float(begin[0][0])]
    low,high = min(row[4] for row in flight),max(row[4] for row in flight)
    require(.72 <= low <= high <= .88, f'height {low}..{high}')
    heading = 0
    max_error = max_heading = 0.
    events = []
    for i, goal in enumerate(goals):
        t,idx,kind,result = end[i]
        expected = 'hold' if goal is None else 'move_to' if isinstance(goal,tuple) else 'yaw_to'
        require(int(idx)==int(begin[i][1])==i and kind==begin[i][2]==expected, f'wrong step {i}')
        sample = next(row for row in trace if row[1]==i+1)
        f,r = sample[2:4]
        # The left post is also in the path when returning from the right.
        if name in ('posts','distance') and i in (0,3,5):
            threshold = 1.0 if name=='distance' and i==3 else .8
            if name=='distance':
                require(f'end {i} move_to {result} threshold={threshold:.2f} ' in raw, 'wrong threshold')
            require(result.startswith('blocked=') and float(result.split('=')[1]) < threshold, 'no obstacle')
            post = 1.45 if i==3 else -.78
            distance = math.hypot(f,r-post)-.12
            require(abs(distance-float(result.split('=')[1])) < .025, 'range differs from geometry')
            require(math.hypot(f,r) < .06 if i==0 else threshold-.06 < distance < threshold, 'wrong blocking position')
            events.append((i,result,round(r,3)))
        else:
            require(result=='ok', f'unexpected stop {i}')
            if kind=='move_to':
                max_error = max(max_error, math.dist((f,r),goal))
            elif kind=='yaw_to':
                heading = goal
            else:
                require(float(t)-float(begin[i][0]) >= .9, f'short hold {i}')
        positions = [sample] if kind=='yaw_to' else [row for row in flight if row[1]==i]
        for row in positions:
            max_heading = max(max_heading, abs((row[5]-heading+180)%360-180))
    require(max_error < .15 and max_heading < 10, f'position {max_error}, yaw {max_heading}')
    print(f'{name}: height={low:.3f}..{high:.3f} m, waypoint={max_error:.3f} m, '
          f'heading={max_heading:.2f} deg, landing={landed:.4f} m, blocked={events}')
    return flight


if __name__ == '__main__':
    location = Path(sys.argv[1]) if len(sys.argv)>1 else HERE/'evidence'
    for case in ('cross','square','posts','distance'):
        check(case, (location/(case+'.log')).read_text())
