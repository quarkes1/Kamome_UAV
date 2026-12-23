"""Check permanent loss, no return leg, and simulated touchdown near timeout point."""
import math
import re
import sys
from pathlib import Path

log=Path(sys.argv[1]).read_text()
events=re.findall(r'([\d.]+) search (\w+) elapsed=([\d.]+) result=(\w+) active_s=([\d.]+)',log)
assert [e[1] for e in events]==['patrol','search','align','descend','recover','settle','land'],events
assert 60<=float(events[1][2])<60.45
assert 30<=float(events[-1][4])<30.45 and events[-1][3]=='in_place'
assert float(events[-1][2])-float(events[-2][2])>=.999
assert 'Disarmed by landing' in log and 'lock height=' in log
x,y=map(float,re.search(r'fallback hold at ([-.\d]+),([-.\d]+)',log).groups())
assert math.hypot(x,y)>.30
tracks=[list(map(float,[line.split()[0]]+line.split()[2:6])) for line in log.splitlines() if ' trace ' in line]
assert max(max(abs(x1),abs(y1)) for _,_,x1,y1,_ in tracks)<1
assert max(row[-1] for row in tracks)<1.6
err=float(re.search(r'landed error=([.\d]+)',log).group(1))
assert err<.15
print('simulated hold point',x,y,'active search',events[-1][4],'s, touchdown displacement',err,'m')
