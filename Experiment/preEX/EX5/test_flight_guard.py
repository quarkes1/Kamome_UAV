import unittest
import numpy as np
from flight_guard import FlightGuard,corridor
from obstacle_map import Memory
from sphere import Mount
from kmgr import parse,Vertical
from route import Route

P=(0.,0.,0.,1.,0.,0.,0.)
M=Mount(0,0,None,.30)
PLAN=parse('lidar_init();takeoff(0.8m);hold(3s);move_to(1m,0m);move_to(0m,0m);land();wait_for_lock();')


def scene(points,pose=P):
    m=Memory()
    for i in range(12):
        m.observe(i*.1,np.array(points,float).T,pose)
    return m


class GuardTests(unittest.TestCase):
    def test_continuous(self):
        p=np.array([[0.],[.6],[.5]])
        a=(-1.,0,.8); b=(1.,0,.8)
        self.assertIsNone(corridor(p,a,a,.8))
        self.assertIsNone(corridor(p,b,b,.8))
        self.assertIn('占用',corridor(p,a,b,.8))

    def test_obstacle_ahead(self):
        self.assertIn('第1条',FlightGuard(PLAN).evaluate(scene([(-1.4,0,.25)]),None))

    def test_ground_separate(self):
        m=scene([(0,.3,-.30),(2.,0,.1)])
        g=FlightGuard(PLAN)
        self.assertIn('起飞',g.evaluate(m,None))
        self.assertIsNone(g.evaluate(m,M))

    def test_dynamic_latch(self):
        g=FlightGuard(PLAN)
        m=scene([(2.,0,.1)])
        self.assertIsNone(g.evaluate(m,M))
        for i in range(1,5):
            m.observe(1.1+i*.1,np.array([[-1.45],[0.],[.25-i*.2]]),(0,0,i*.2,*P[3:]))
        problem=g.evaluate(m,M,0,'route')
        self.assertIn('占用',problem)
        c=Vertical(PLAN,0)
        c.phase,c.h='route',.8
        r=Route(PLAN,(0,0),0,0,lambda s:None)
        for t,issue in ((.05,problem),(.1,None)):
            r.update(t,c,(0.,0.),0,m.scan,.8,.8,problem=issue)
            self.assertEqual((r.index,r.xy),(0,0j))
            self.assertTrue(r.stop.reason)

    def test_no_map(self):
        self.assertIsNotNone(FlightGuard(PLAN).evaluate(Memory(),None))
        self.assertIsNotNone(FlightGuard(PLAN).evaluate(scene([(2.,0,0)]),M,0,'route'))

    def test_turn_frame(self):
        m=scene([(0.,1.45,.2)],(1.,1.,0.,.70710678,0,0,.70710678))
        plan=parse('lidar_init();takeoff(0.8m);hold(3s);yaw_to(90deg);move_to(0m,1m);land();wait_for_lock();')
        self.assertIn('第2条',FlightGuard(plan).evaluate(m,M))


if __name__=='__main__':
    unittest.main()
