"""Run on Jetson with Taskmgr route.py in PYTHONPATH. No output to PX4."""
import unittest
from types import SimpleNamespace
import numpy as np
from flat_route import FlatRoute

def ring(r):
    a=np.arange(720)*np.pi/360
    return (-r*np.cos(a),r*np.sin(a),np.zeros_like(a))

def run(case):
    plan=SimpleNamespace(height=1.45,height_only=False,route=[('landmark_search',0)])
    route=FlatRoute(plan,(0,0),0,0,lambda msg:None)
    c=SimpleNamespace(phase='route',h=1.45,v=0)
    route.site_verified=case=='flat'
    pts=ring(.65 if case=='wall' else 2.)
    history=[]
    for i in range(2200):
        t=i*.05
        route.cloud_stamp=t-(.4 if case=='stale' else 0)
        c.h=route.height
        if case=='book' and t>=60 and not 65<=t<67:
            route.observation=(t,-route.xy,0.)
        else:
            route.observation=None
        route.update(t,c,route.target[:2],0,pts,c.h,c.h)
        s=route.search
        if not history or history[-1]!=s.phase:history.append(s.phase)
        if case=='book' and 65<=t<67:
            assert abs(route.height-c.h)<1e-8 and s.phase=='recover', (t,route.height,c.h,s.phase)
        if c.phase=='land' or s.phase=='takeover':
            return history,s.landed_on,c.phase
    raise AssertionError('timeout')

class FlatTests(unittest.TestCase):
    def test_flat_no_down_returns(self):
        phases,goal,status=run('book')
        self.assertEqual((goal,status),('book','land'))
        self.assertIn('recover',phases)
        self.assertEqual(phases.count('descend'),2)
    def test_timeout(self):
        self.assertEqual(run('flat')[1:],('in_place','land'))
        self.assertEqual(run('unknown')[0][-1],'takeover')
    def test_horizontal(self):
        for case in ('wall','stale'):
            self.assertEqual(run(case)[1:],(None,'route'))

if __name__=='__main__':unittest.main()
