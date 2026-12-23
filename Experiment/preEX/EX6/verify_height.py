"""Check the isolated height mission against Gazebo pose and PX4 landing events."""
import math
from pathlib import Path
import re
import sys


def verify(raw):
    def require(ok, label):
        if not ok:
            raise ValueError(label)

    def stamp(event):
        return float(re.search(r'([0-9.]+) '+event, raw)[1])

    require('Disarmed by landing' in raw and 'lock height=0.0' in raw, 'missing touchdown or lock')
    require('blocked=' not in raw and 'Forced landing' not in raw, 'interrupted')
    require(re.findall(r'end (\d+) (\w+) ok ',raw) ==
            [('0','altitude_to'),('1','hold'),('2','altitude_to'),('3','hold')], 'route')
    rows = [line.split() for line in raw.splitlines() if ' trace ' in line]
    trace = [(float(t),int(i),math.hypot(float(x),float(y)),float(z)) for t,_,i,x,y,z,_,_ in rows]
    require(all(math.isfinite(x) for row in trace for x in row), 'non-finite trace')
    for i,start,end,target in [(0,'hold height','begin 0',.8),(1,'begin 1','end 1',1.6),(3,'begin 3','end 3',.8)]:
        a,b = stamp(start),stamp(end)
        z = [h for t,k,_,h in trace if i == k and a<=t<=b]
        require(b-a >= 2.89 and len(z)>30 and min(z)>=target-.080001 and max(z)<=target+.080001, start)
        print(f'{target:.1f} m hold {b-a:.1f} s, truth {min(z):.3f}..{max(z):.3f} m')
    error = float(re.search(r'landed error=([0-9.]+)',raw)[1])
    drift = max(row[2] for row in trace)
    peak = max(row[3] for row in trace)
    require(error<.15 and drift<.15 and peak<=1.68, 'position envelope')
    print(f'peak={peak:.3f} m, max_xy={drift:.4f} m, landing={error:.4f} m, disarmed')


if __name__=='__main__':
    path = Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name('evidence')/'height.log'
    verify(path.read_text())
