import unittest
import numpy as np
from pathlib import Path
from brake import TrialReference, check
from flight_guard import FlightGuard
from kmgr import parse, Vertical
from obstacle_map import Memory
from brake import TrialRoute as Route, Prediction
from sphere import Mount

SOURCE=Path(__file__).with_name('brake.kmgr').read_text()
PLAN=parse(SOURCE)
M=Mount(0,0,None,.30)
P=(0.,0.,0.,1.,0.,0.,0.)
WALL=np.array([[3.],[0.],[0.]])

def scene(d=1.33):
    floor=[[-1.92-.06*i,.06*j,-.28] for i in range(10) for j in range(-5,6)]
    stool=[[-d,.05*j,.31+.05*i] for i in range(6) for j in range(-2,3)]
    return np.array(floor+stool).T

def acquire(d=1.33,tof=.16):
    r=TrialReference()
    m=Memory()
    p=scene(d)
    for i in range(12):
        m.observe(i*.1,p,P)
        r.observe(m,tof)
    return m,r

class BrakeTests(unittest.TestCase):
    def test_sa_before_armed_heartbeat(self):
        from kmgr import Trigger
        from brake import phase_check
        m,r=acquire()
        gate=Trigger()
        self.assertFalse(gate.update(1.1,True,False,True,False,False))
        # Reproduce disarmed heartbeat with high SA for several newer scans.
        for i in range(12,22):
            self.assertTrue(r.sample_allowed(gate,True))
            m.observe(i*.1,scene(),P)
            self.assertIsNotNone(r.observe(m,.16))
            self.assertIsNone(phase_check(m,m.scan,r.mount,0.,airborne=False,phase='preflight',index=0))
            self.assertFalse(gate.update(i*.1,True,False,True,True,False))
            self.assertIsNone(gate.since)
        self.assertFalse(gate.update(2.2,True,True,True,True,False))
        self.assertEqual(gate.since,2.2)
        self.assertFalse(gate.update(4.3,True,True,True,True,False))
        self.assertTrue(gate.update(4.4,True,True,True,True,True))

    def test_no_qualification_with_sa_already_high(self):
        from kmgr import Trigger
        m,r=acquire()
        gate=Trigger()
        self.assertFalse(r.sample_allowed(gate,True))
        gate.update(0.,True,False,True,False,False)
        self.assertTrue(r.sample_allowed(gate,True))
        m.observe(1.2,WALL,P)
        self.assertIsNone(r.observe(m,.16))
        self.assertFalse(r.sample_allowed(gate,True))
        gate.reset()
        self.assertFalse(gate.update(.1,True,True,True,True,True))

    def test_in_air_only(self):
        from brake import phase_check
        m,r=acquire()
        target=np.array([[-1.08],[0.],[0.]])
        for phase in ('preflight','takeoff','hold'):
            self.assertIsNone(phase_check(m,target,r.mount,0.,airborne=False,phase=phase,index=0))
        self.assertIn('禁止平移',phase_check(m,target,r.mount,0.,airborne=False,phase='route',index=0))
        self.assertIsInstance(phase_check(m,target,r.mount,0.,airborne=True,phase='route',index=0),Prediction)
        self.assertIsNone(phase_check(m,target,r.mount,0.,airborne=True,phase='route',index=1))
        close=np.array([[-.6],[0.],[.2]])
        self.assertIn('起飞通道',phase_check(m,close,r.mount,0.,airborne=False,phase='preflight',index=0))
        self.assertIn('当前球',phase_check(m,close,r.mount,0.,airborne=True,phase='takeoff',index=0))

    def test_scope(self):
        self.assertTrue(PLAN.brake_test)
        self.assertEqual(PLAN.route,(('move_to',(.28,0.,.8)),('move_to',(0.,0.,.8))))
        self.assertFalse(parse(SOURCE.replace('brake_test();','move_to(0.28m,0m);')).brake_test)
        for bad in ('move_to(1m,0m);brake_test();','brake_test(1m);','brake_test();hold(1s);'):
            with self.assertRaises(ValueError): parse(SOURCE.replace('brake_test();',bad))
        with self.assertRaises(ValueError): parse(SOURCE.replace('0.8m','1m'))

    def test_qualification(self):
        for d in (.78,1.,1.27,1.42,2.):
            self.assertIsNone(acquire(d)[1].mount)
        self.assertIsNone(acquire(tof=float('nan'))[1].mount)
        m,r=acquire()
        self.assertIsNotNone(r.mount)
        self.assertIsNone(FlightGuard(PLAN).evaluate(m,None))
        m.observe(1.2,WALL,P)
        self.assertIsNone(r.observe(m,.16))

    def test_all_returns_guarded(self):
        m,r=acquire()
        for axis in np.eye(3):
            for sign in [-1.,1.]:
                self.assertIn('当前球实时',check(m,(axis*sign*.8)[:,None],M,0.))
        self.assertIsNone(check(m,np.array([[-.81],[0.],[0.]]),M,0.))
        self.assertIn('当前球实时',check(m,np.array([[-.40],[0.],[-.28]]),M,0.))
        self.assertIn('前探球实时',check(m,np.array([[-1.08],[0.],[0.]]),M,0.,moving=True))
        self.assertIn('不一致',check(m,WALL,M,.20))

    def test_sweep_still_blocks(self):
        m,r=acquire()
        m.observe(1.2,np.array([[-1.07],[0.],[.62]]),P)
        self.assertIn('航段占用',FlightGuard(PLAN).evaluate(m,None))

    def test_latch(self):
        m,r=acquire()
        v=Vertical(PLAN,0)
        v.phase,v.h='route',.8
        route=Route(PLAN,(0,0),0,0,lambda _:None)
        guard=FlightGuard(PLAN)
        self.assertIsNone(guard.evaluate(m,None))
        for i in range(1,21):
            m.observe(1.1+.1*i,WALL,(0.,0.,.04*i,*P[3:]))
            self.assertIsNone(check(m,WALL,M,i*.04))
        for i in range(1,35):
            x=.008*i
            m.observe(3.1+.1*i,WALL,(-x,0.,.8,*P[3:]))
            issue=check(m,WALL,M,.8,moving=True)
            self.assertIsNone(guard.evaluate(m,None,0,'route'))
            route.speed=.08
            route.lio_offset=complex(x,0.)
            route.update(.1*i,v,(x,0.),0,WALL,.8,.8,problem=issue)
            if issue: break
            self.assertAlmostEqual(route.target[0],x)
        self.assertIsInstance(issue,Prediction)
        self.assertIn('前探球历史',issue)
        self.assertTrue(.10<x<.26)
        self.assertEqual(route.state,'制动悬停')
        target=route.target
        for j in range(1,90):
            t=.1*(i+j)
            old=route.xy.real
            route.speed=0. if j<=23 or not old else .08
            route.lio_offset=complex(old,0.)
            m.observe(3.1+t,WALL,(-old,0.,.8,*P[3:]))
            problem=check(m,WALL,M,.8) or guard.evaluate(m,None,route.index,'route')
            self.assertIsNone(problem)
            route.update(t,v,(old,0.),0,WALL,.8,.8,problem=problem)
            self.assertLessEqual(route.xy.real,old)
            if j<=20:
                self.assertEqual(route.target,target)
                self.assertEqual(v.phase,'route')
            if v.phase=='land':
                self.assertGreater(j,40)
                self.assertEqual(route.target,(0.,0.,0.))
                self.assertEqual(route.state,'起点降落')
                return
        self.fail('未进入起点降落')

    def test_return_veto_latches(self):
        v=Vertical(PLAN,0)
        v.phase,v.h='route',.8
        for bad in ('当前球实时','返程占用','测距与起飞地面不一致'):
            r=Route(PLAN,(0,0),0,0,lambda _:None)
            r.lio_offset=.1+0j
            r.speed=.02
            r.update(.1,v,(.1,0.),0,WALL,.8,.8,problem=Prediction('前探球历史'))
            for i in range(2,80):
                r.update(i*.1,v,(.1,0.),0,WALL,.8,.8,problem=bad if i==25 else None)
            self.assertEqual(r.stop.reason,bad)
            self.assertEqual(v.phase,'route')

    def test_uncertain_home_never_lands(self):
        v=Vertical(PLAN,0)
        v.phase,v.h='route',.8
        r=Route(PLAN,(0,0),0,0,lambda _:None)
        r.lio_offset=.1+0j
        r.speed=.02
        r.update(.1,v,(.1,0.),0,WALL,.8,.8,problem=Prediction('前探球历史'))
        for i in range(2,120):
            r.lio_offset=complex(r.xy.real+.08,0.)
            r.update(i*.1,v,(r.xy.real,0.),0,WALL,.8,.8,problem=None)
        self.assertIsNotNone(r.stop.reason)
        self.assertEqual(v.phase,'route')

    def test_one_shot(self):
        import tempfile,os
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ,XDG_RUNTIME_DIR='/tmp'):
            import service
            with patch.object(service,'STORE',Path(d)),patch.object(service,'MISSION',Path(d)/'current.kmgr'):
                mgr=service.Manager()
                with patch.object(mgr,'start',return_value=True) as start:
                    self.assertTrue(mgr.publish(SOURCE.encode())['started'])
                    self.assertFalse(mgr.prepare())
                    self.assertFalse(mgr.boot())
                    self.assertEqual(start.call_count,1)

    def test_travel_cap(self):
        v=Vertical(PLAN,0)
        v.phase,v.h='route',.8
        route=Route(PLAN,(0,0),0,0,lambda _:None)
        for i in range(1,60):
            route.speed=.08
            route.lio_offset=complex(i*.005,0.)
            route.update(i*.05,v,(i*.005,0.),0,WALL,.8,.8,problem=None)
            self.assertLessEqual(route.target[0],.28)
        self.assertIn('未命中',route.stop.reason)
        self.assertEqual(v.phase,'route')

    def test_fault(self):
        m,r=acquire()
        m.observe(3.,WALL,P)
        self.assertIn('跳变',check(m,WALL,M,0.))
        self.assertIsNone(r.observe(m,.16))

if __name__=='__main__':
    unittest.main()
