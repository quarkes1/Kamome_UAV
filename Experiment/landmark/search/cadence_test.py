"""Bench regression for camera frames reused across faster control ticks."""
from pattern import Search

def trial(freeze):
    s = Search()
    obs = None
    phases = []
    for i in range(2100):
        now = i / 20
        if now >= 60 and i % 2 == 0 and not (freeze and now >= 65):
            obs = (now, -s.xy, 0.)
        s.update(now, s.xy, s.yaw, s.height, obs,
                 path_clear=True, site_clear=False, below_clear=True)
        if not phases or phases[-1] != s.phase:
            phases.append(s.phase)
        if s.phase in ('land','takeover'):
            break
    print('freeze',freeze,'phases',phases[:10],'losses',s.losses,'result',s.landed_on)
    return s

if __name__ == '__main__':
    normal = trial(False)
    stalled = trial(True)
    assert normal.landed_on == 'book' and normal.losses == 0
    assert stalled.landed_on is None and stalled.phase == 'takeover'
