"""Check a completed SITL transcript, including loss and reacquisition."""
from pathlib import Path
import re,sys
text=Path(sys.argv[1]).read_text()
stages=re.findall(r'([\d.]+) search (\w+) elapsed=([\d.]+) result=(\w+) active_s=([\d.]+)',text)
legacy=stages[0][1]=='patrol'
if legacy:
    assert 60<=float(stages[1][2])<60.25
    stages=stages[1:]
expected=['search','align','descend','recover','align','descend','land']
assert [r[1] for r in stages]==expected,stages
assert float(stages[-1][4])<=(30 if legacy else 45) and stages[-1][3]=='book'
lost,relocked=[float(stages[k][0]) for k in (3,4)]
assert relocked-lost>=2
assert text.count('camera visible=False')>0
assert 'Disarmed by landing' in text and 'lock height=' in text
tracks=[list(map(float,[line.split()[0]]+line.split()[2:6])) for line in text.splitlines() if ' trace ' in line]
h=[z for t,_,x,y,z in tracks if lost<=t<relocked]
assert max(max(abs(x),abs(y)) for _,_,x,y,_ in tracks)<(1 if legacy else 1.25)
assert max(a[-1] for a in tracks)<1.6
assert max(h)-min(h)<.1
print('occlusion and recovery:',round(relocked-lost,2),'s, height range',min(h),max(h))
print('max absolute coordinate',max(max(abs(x),abs(y)) for _,_,x,y,_ in tracks))
print('total active search seconds',stages[-1][4])
