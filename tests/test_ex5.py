import math
from pathlib import Path
import sys
import unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'taskmgr'))
from kmgr import parse, Vertical, bench_check
from route import clearance, Route, wrap
from virtual import room_scan, simulate


def mission(body):
    return parse('lidar_init(); takeoff(0.8m); hold(3s);' + body + 'land(); wait_for_lock();')


class TestEX5(unittest.TestCase):
    def test_grammar(self):
        for bad in ['move_to(1m);','move_to(0,1m);','move_to(1.01m,0m);','move_to(0m,0m,1m,1m);',
                    'yaw_to(-181deg);','yaw_to(90);','yaw_to(nandeg);','yaw_to(0deg);'*25,
                    'hold(60s);hold(1s);','takeoff(1m);','land();','move_to(0m,0m)']:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                mission(bad)
        plan = mission('move_to(-1m, 1m);yaw_to(-90deg);hold(1s);')
        self.assertEqual(plan.route, (('move_to',(-1,1,.8)),('yaw_to',-math.pi/2),('hold',1)))
        with self.assertRaises(ValueError):
            bench_check(plan)

    def test_stop_distance_input(self):
        for distance in ('', '0m', '0.10m', '-1m', '1', '100m', '1s', '0.801m', 'nan'):
            with self.subTest(distance=distance), self.assertRaises(ValueError):
                mission(f'move_to(1m,0m,{distance});')
        plan = mission('move_to(1m,0m,1.20m);move_to(0m,0m);')
        self.assertEqual([args[2] for _,args in plan.route], [1.2,.8])

    def test_per_leg_stop_distance(self):
        plan = mission('move_to(1m,0m,1.2m);move_to(1m,0m);')
        c = Vertical(plan, 0)
        c.phase, c.h = 'route', .8
        events = []
        route = Route(plan,(0,0),0,0,events.append)
        points = np.array([[-1.]*3,[0]*3,[0]*3])
        route.update(.05,c,(0,0),0,points,.8,.8)
        self.assertEqual(route.index, 1)
        self.assertIn('blocked=1.000 threshold=1.20', events[-1])
        route.update(.10,c,(0,0),0,points,.8,.8)
        self.assertGreater(route.target[0], 0)
        self.assertEqual(route.index, 1)

    def test_direction_and_filter(self):
        for angle in np.arange(-math.pi, math.pi, .25):
            points = room_scan(0j, angle, True)
            self.assertAlmostEqual(clearance(points, -math.pi/2-angle), .66, delta=.01)
            self.assertGreater(clearance(points, math.pi/2-angle), 1.3)
            self.assertGreater(clearance(points, -angle), 3.9)
        self.assertTrue(math.isinf(clearance(np.array([[-.1,-.2,-.3,-.5],[0]*4,[0,0,0,1]]),0)))

    def test_blocked(self):
        for distance, expected in [(.79,1),(.8,0),(.81,0)]:
            plan = mission('move_to(1m,0m);hold(1s);')
            c = Vertical(plan, 0)
            c.phase, c.h = 'route', .8
            events = []
            route = Route(plan,(2,3),math.pi/2,0,events.append)
            points = np.array([[-distance]*3,[0]*3,[0]*3])
            route.update(.05,c,(2,3),math.pi/2,points,.8,.8)
            self.assertEqual(route.index, expected)
            self.assertAlmostEqual(route.target[0], 2)
            self.assertAlmostEqual(route.target[1], 3 if expected else 3.0125)
            self.assertEqual(c.phase, 'route')
            with self.assertRaises(ValueError):
                route.update(.1,c,(3,3),0,points,.8,.8)

    def test_yaw_wrap_and_stop(self):
        self.assertAlmostEqual(math.degrees(wrap(math.radians(-358))),2)
        plan = mission('yaw_to(90deg);move_to(0m,1m);move_to(0m,0m);')
        result = simulate(plan)
        self.assertLess(math.hypot(*result['final_xy']), .06)
        self.assertFalse(result['armed'])
        self.assertEqual(result['stages'][-2:], ['land','wait_for_lock'])

    def test_vertical_sensor_failure(self):
        plan = mission('hold(1s);')
        c = Vertical(plan, 0)
        c.phase = 'route'
        with self.assertRaises(ValueError):
            c.step(.05, .8, .8, 0, velocity_up=0, lio_up=math.nan)
