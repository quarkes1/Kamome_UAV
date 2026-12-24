"""Check an end-to-end QR then T PX4 SITL run."""
import re
import sys
from pathlib import Path

log = Path(sys.argv[1]).read_text()
number = r'([\d.]+)'
locks = [float(t) for t in re.findall(r'^\s*'+number+r' lock height=', log, re.M)]
requests = [float(t) for t in re.findall(r'^\s*'+number+r' automatic one-shot rearm requested', log, re.M)]
errors = [float(x) for x in re.findall(r'landed error='+number, log)]
assert len(locks) == 2 and len(requests) == 1 and len(errors) == 2
assert locks[0] < requests[0] < locks[1]
assert requests[0]-locks[0] >= 1.95
assert log.count('CH5=2000') == log.count('CH8=2000') == 1
assert 'automatic second takeoff confirmed without changing RC' in log
assert 'duplicate rearm denied after final touchdown' in log
assert 'QR then T: both touchdowns and automatic rearm verified' in log
assert max(errors) < .15
print(f'QR error {errors[0]:.4f} m, T error {errors[1]:.4f} m, dwell about {requests[0]-locks[0]:.1f} s')
