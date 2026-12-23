import json
import math
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'taskmgr'))
from kmgr import parse, Vertical
from orbit import front_target, vertical_gap, Orbit
from route import Route
from virtual import chair_scan, simulate
from klog import Recorder, lio_pose
from map_view import decode


def plan(body):
    return parse('lidar_init();takeoff(0.8m);hold(3s);'+body+'land();wait_for_lock();')


class EX6(unittest.TestCase):
    def test_arguments(self):
        for bad in ('altitude_to(1.61m);','altitude_to(-1m);','altitude_to(80cm);',
                    'altitude_to(1m,0m);','orbit_front(0);','orbit_front(1.5);',
                    'orbit_front(3);','orbit_front(2,1s);','orbit_front(2);hold(2s);',
                    'move_to(1m,0m);orbit_front(1);'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                plan(bad)
        self.assertEqual(plan('altitude_to(1.6m);orbit_front(2,1.0m);').route,
                         (('altitude_to',(1.6,.8)),('orbit_front',(2,1.))))

    def test_model(self):
        result = simulate(plan('altitude_to(1.6m);hold(3s);altitude_to(0.8m);orbit_front(2);'))
        self.assertLess(math.hypot(*result['final_xy']), .06)
        self.assertAlmostEqual(result['peak_m'],1.6,delta=.05)
        self.assertIn('end 3 orbit_front ok',result['events'][-1])

    def test_detection(self):
        self.assertIsNone(front_target(chair_scan(0j,0,.8,'missing')))
        self.assertAlmostEqual(front_target(chair_scan(0j,0,.8)),1+0j,delta=.01)
        def patch(z):
            return np.array([[.12,.13,.14],[0]*3,[z]*3])
        self.assertAlmostEqual(vertical_gap(patch(.7),1,.8),.7)
        self.assertTrue(math.isinf(vertical_gap(patch(-.8),-1,.8)))
        self.assertTrue(math.isinf(vertical_gap(patch(.4),-1,.8)))
        self.assertAlmostEqual(vertical_gap(patch(-.6),-1,1.5),.6)

    def test_blocked_descent_holds_until_clear(self):
        p = plan('altitude_to(0.4m);orbit_front(2);')
        route = Route(p,(0,0),0,0,lambda text:None)
        c = Vertical(p,0)
        c.phase,c.h = 'route',.8
        blocked = np.array([[.2]*3,[0]*3,[-.4]*3])
        clear = chair_scan(0j,0,.8)
        for i in range(1,55):
            route.update(i*.05,c,(0,0),0,blocked if i<=30 else clear,.8,.8)
            if i<51:
                self.assertEqual(c.phase,'route')
        self.assertEqual(c.phase,'land')
        self.assertIsNone(route.orbit)

    def test_missing_target(self):
        p = plan('orbit_front(2);')
        c = Vertical(p,0)
        c.phase,c.h = 'route',.8
        route = Route(p,(0,0),0,0,lambda text:None)
        for i in range(1,34):
            route.update(i*.05,c,(0,0),0,chair_scan(0j,0,.8,'missing'),.8,.8)
        self.assertEqual(c.phase,'land')
        self.assertEqual(route.xy,0j)

    def test_retrace(self):
        o = Orbit(1+0j,2,.8)
        r = SimpleNamespace(xy=0j, log=lambda text:None)
        for _ in range(100):
            o.step(r,r.xy,0,None,.05,lambda *_:2.)
        o.step(r,r.xy,0,None,.05,lambda *_:.7)
        self.assertTrue(o.returning)
        for _ in range(110):
            done,_ = o.step(r,r.xy,0,None,.05,lambda *_:2.)
        self.assertTrue(done)
        self.assertAlmostEqual(abs(r.xy),0.)

    def test_second_lap_and_blocked_return(self):
        o = Orbit(1+0j,2,.8)
        o.angle = math.tau+.5
        r = SimpleNamespace(xy=o.point(o.angle), log=lambda text:None)
        o.step(r,r.xy,0,None,.05,lambda *_:.79)
        self.assertAlmostEqual(o.angle,.5)
        self.assertFalse(o.step(r,r.xy,0,None,.05,lambda *_:.65)[0])
        self.assertTrue(o.paused)
        o.step(r,r.xy,0,None,.05,lambda *_:2.)
        self.assertFalse(o.paused)
        self.assertLess(o.angle,.5)

    def test_recorder(self):
        xyz,yaw,roll,pitch = lio_pose(SimpleNamespace(x=-1,y=2,z=3),
                                       SimpleNamespace(w=1,x=0,y=0,z=0))
        self.assertEqual(xyz,(1,2,3))
        with tempfile.TemporaryDirectory() as d:
            for live in (False,True):
                path = Path(d)/('latest.frame' if live else 'map.klog')
                log = Recorder(path,live=live)
                for dt in (0,.25):
                    log.push(time.monotonic()+dt,xyz,yaw,np.array([[-1.],[0.],[0.]]),'hold',roll,pitch)
                log.close()
                rows = path.read_text().splitlines()
                self.assertEqual(len(rows),1 if live else 2)
                self.assertEqual(decode(rows[0])[4],[200,200,300])

    def test_bad_frame(self):
        for data in ([0,[0,0,0],0,'hold',[1]], [0,[0,0,float('nan')],0,'hold',[]]):
            with self.assertRaises(ValueError):
                decode(json.dumps(data))
