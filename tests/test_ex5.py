import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'taskmgr'))
from kmgr import parse, Vertical, bench_check
from route import wrap
from virtual import simulate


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
        self.assertEqual(plan.route, (('move_to',(-1,1)),('yaw_to',-math.pi/2),('hold',1)))
        with self.assertRaises(ValueError):
            bench_check(plan)

    def test_release_routes(self):
        with self.assertRaises(ValueError):
            mission('move_to(1m,0m,0.8m);')
        for name in ('cross', 'square'):
            plan = parse((ROOT/'Experiment'/'EX5'/(name+'.kmgr')).read_text())
            result = simulate(plan)
            self.assertLess(math.hypot(*result['final_xy']), .06)
            self.assertFalse(result['armed'])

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
            c.step(.05, .8, .4, 0, velocity_up=0)
