import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'taskmgr'))
from kmgr import parse,Trigger,Vertical,Plan,bench_check
from virtual import simulate
from cloud import scan
import numpy as np

VALID=(ROOT/'missions/hover.kmgr').read_text()


class Tests(unittest.TestCase):
    def test_input(self):
        self.assertEqual(parse(VALID),Plan(.8,3))
        for value in ('-1m', '2m', '80cm', 'nan'):
            with self.subTest(value=value), self.assertRaises(ValueError):
                parse(VALID.replace('0.8m', value))
        with self.assertRaises(ValueError):
            parse(VALID+'#'*4100)
        with self.assertRaises(ValueError):
            bench_check(Plan(1.5,10))

    def test_switch(self):
        t=Trigger()
        self.assertFalse(t.update(0,True,True,True,True,True))
        self.assertFalse(t.update(1,True,False,True,False,False))
        self.assertFalse(t.update(2,True,True,True,True,False))
        self.assertTrue(t.update(4.1,True,True,True,True,True))
        self.assertFalse(t.update(5,True,True,True,True,True))
        t.update(6,True,False,True,False,False)
        t.update(7,True,True,True,True,False)
        t.update(8,False,True,True,True,False)
        self.assertFalse(t.update(10,True,True,True,True,True))

    def test_bench_handoff_timing(self):
        for heartbeat, sd, accepted in [(549.391, 550.531, False), (703.407, 704.756, False), (487.185, 491.456, True)]:
            t = Trigger()
            t.update(heartbeat-1, True, False, True, False, False)
            t.update(heartbeat, True, True, True, True, False)
            self.assertEqual(t.update(sd, True, True, True, True, True), accepted)
            self.assertEqual(t.since, None if accepted else heartbeat)
            self.assertFalse(t.update(sd+3, True, True, True, True, True))
            self.assertFalse(t.update(sd+4, True, True, True, True, True))
            self.assertIsNone(t.since)

    def test_early_sd_recovery(self):
        for failure in ('none','invalid','disarm','sa','mode'):
            t = Trigger()
            t.update(0, True, False, True, False, False)
            t.update(1, True, True, True, True, False)
            self.assertFalse(t.update(2.35, True, True, True, True, True))
            self.assertFalse(t.update(4, failure!='invalid', failure!='disarm',
                                      failure!='mode', failure!='sa', False, offboard=True))
            if failure!='none':
                self.assertIsNone(t.since)
                continue
            self.assertIsNotNone(t.early_at)
            self.assertFalse(t.update(4.1, True, True, True, True, False))
            self.assertEqual(t.since, 4.1)
            self.assertTrue(t.update(6.2, True, True, True, True, True))

    def test_vertical(self):
        for args in [(1,0,0,0),(.1,0,1,7),(.1,0,0,float('nan'))]:
            with self.assertRaises(ValueError):
                Vertical(Plan(.8,3),0).step(*args, velocity_up=0.)
        for p in (Plan(.4,1),Plan(.8,3),Plan(1.5,60)):
            r=simulate(p)
            self.assertEqual(r['stages'],['lidar_init','takeoff','hold','land','wait_for_lock'])
            self.assertFalse(r['armed'])
            self.assertAlmostEqual(r['peak_m'],p.height,delta=.05)

    def test_tof_is_telemetry_only(self):
        baseline = Vertical(Plan(.8, 3), 0.)
        degraded = Vertical(Plan(.8, 3), 0.)
        for index in range(1, 61):
            now = index * .05
            up = min(.8, now*.35)
            reference = baseline.step(now, up, up, 0., velocity_up=0., lio_up=up)
            tof = float('nan') if index % 2 else 2.3
            self.assertEqual(reference, degraded.step(now, up, tof, 0., velocity_up=0., lio_up=up))
        with self.assertRaises(ValueError):
            degraded.step(3.05, .8, .8, 0., velocity_up=0., lio_up=float("nan"))

    def test_cloud(self):
        a=np.arange(360)*np.pi/180
        points=np.array([4*np.cos(a),4*np.sin(a),np.zeros_like(a)])
        count,front=scan(points)
        self.assertEqual(count,360)
        self.assertAlmostEqual(front,4.)
        self.assertEqual(scan(np.zeros((3,360))),(0,None))

    def test_atomic_boot(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,XDG_RUNTIME_DIR=tmp):
            import service
            path=Path(tmp)/'current.kmgr'
            with patch.object(service,'STORE',Path(tmp)),patch.object(service,'MISSION',path),patch.object(service.Manager,'start') as start:
                service.save_plan(VALID.encode())
                with self.assertRaises(ValueError):
                    service.save_plan(b'bad')
                self.assertEqual(path.read_text(),VALID)
                service.Manager().boot()
                service.Manager().boot()
                self.assertEqual(start.call_count,2)
                manager=service.Manager()
                self.assertTrue(manager.publish(VALID.encode())['started'])
                self.assertEqual(start.call_count,3)
                manager.proc=object()
                self.assertFalse(manager.prepare())
                with self.assertRaises(ValueError):
                    manager.publish(VALID.encode())
                manager.proc=None
                path.unlink()
                self.assertFalse(manager.prepare())

    def test_disarm_invalidates_edge(self):
        t=Trigger()
        for i,(armed,sa,sd) in enumerate([(0,0,0),(1,1,0),(0,1,0),(1,1,0),(1,1,1)]):
            self.assertFalse(t.update(i*3,True,armed,True,sa,sd))

    def test_ev(self):
        from ev import ExternalVision
        from unittest.mock import Mock
        ev,mav=ExternalVision(),Mock()
        for n in range(12):
            self.assertEqual(ev.forward(mav,n/10,(n*.01,n*.02,n*.005),(1,0,0,0),n/10), n==11)
        self.assertEqual(mav.odometry_send.call_args.args[3:6],(-.11,.22,-.055))
        with self.assertRaises(ValueError):
            ev.forward(mav,1.2,(1,1,1),(1,0,0,0),1.2)
        self.assertIsNone(ev.accepted)
        with self.assertRaises(ValueError):
            ev.forward(mav,1.3,(0,0,0),(0,0,0,0),1.3)
        mav.odometry_send.assert_called_once()

    def test_ground_flags(self):
        from kmgr import position_valid
        for flags in (37,165,47,175,431 & ~256,431|1024,431|2048):
            self.assertFalse(position_valid(flags))
        # Captured transition: land detector goes non-ground while the
        # fresh EKF frame still reports rest and active horizontal aiding.
        for flags in (431,431,303):
            self.assertTrue(position_valid(flags))

    def test_hold_requires_measured_height(self):
        c=Vertical(Plan(.8,3),0)
        c.h=.8
        for i in range(1,21):
            c.step(i*.05,.58,.89,0.,velocity_up=0.)
        self.assertIsNone(c.hold)

    def test_tof_does_not_reset_hold(self):
        c = Vertical(Plan(.8, 3), 0)
        for i in range(1, 75):
            c.step(i*.05, .8, .68 if i % 2 else .92, 0., velocity_up=0.)
        self.assertEqual(c.phase, 'land')
        c.step(3.75, .8, 1.2, 0., velocity_up=0.)
        self.assertEqual(c.phase, 'land')
        d = Vertical(Plan(.8, 3), 0)
        for i in range(1, 21):
            d.step(i*.05, .8, .8, 0., velocity_up=.15)
        self.assertIsNone(d.hold)

    def test_clock_step(self):
        from ev import ExternalVision
        from unittest.mock import Mock
        sender=Mock()
        ev=ExternalVision()
        with patch("ev.time.time", side_effect=AssertionError("must not re-read wall clock")):
            for i in range(14):
                ev.forward(sender,i*.1,(0,0,0),(1,0,0,0),100+i*.1)
        timestamps=[x.args[0] for x in sender.odometry_send.call_args_list]
        self.assertEqual(len(timestamps),3)
        self.assertTrue(all(abs(b-a-100000)<=1 for a,b in zip(timestamps,timestamps[1:])))
        with self.assertRaises(ValueError):
            ev.forward(sender,1.4,(0,0,0),(1,0,0,0),102.355)

    def test_auto_prepare_after_success_only(self):
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,XDG_RUNTIME_DIR=tmp):
            import service
            for task,code,expected in [('mission',0,1),('mission',1,0),('lio',0,0)]:
                mgr=service.Manager()
                mgr.proc=Mock()
                mgr.proc.poll.return_value=code
                mgr.task=task
                mgr.stop=Mock()
                mgr.prepare=Mock()
                mgr.tick()
                self.assertEqual(mgr.prepare.call_count,expected)
