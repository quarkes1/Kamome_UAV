"""Use the EX6 staged taskmgr on PYTHONPATH. No device access."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
from kmgr import parse,Vertical
from route import Route
from virtual import simulate

SOURCE=Path(__file__).with_name('height.kmgr').read_text()
PLAN=parse(SOURCE)

class HeightOnly(unittest.TestCase):
    def test_profile(self):
        self.assertTrue(PLAN.height_only)
        self.assertEqual(PLAN.route,(('altitude_to',(1.6,.8)),('hold',3.),('altitude_to',(.8,.8)),('hold',3.)))
        self.assertFalse(parse(Path(__file__).with_name('chair.kmgr').read_text()).height_only)
        self.assertFalse(parse(SOURCE.replace('altitude_to','move_to').replace('1.6m','1m')).height_only)
        result=simulate(PLAN)
        self.assertAlmostEqual(result['peak_m'],1.6,delta=.05)
        self.assertEqual(result['final_xy'],[0.,0.])
        self.assertEqual(result['stages'][-2:],['land','wait_for_lock'])
        self.assertFalse(result['armed'])

    def test_px4_reference(self):
        c=Vertical(PLAN,0.)
        for i in range(1,81):
            c.step(i*.05,.8,.66,0.,velocity_up=0.,lio_up=.8)
        self.assertEqual(c.phase,'route')
        r=Route(PLAN,(1.,2.),.4,4.,lambda msg:None)
        points=np.array([[2.],[0.],[0.]])
        ref=r.update(4.05,c,(1.,2.),.4,points,.66,.8)
        self.assertAlmostEqual(ref,.806)
        self.assertEqual(r.bias,0.)
        self.assertEqual(r.target[:2],(1.,2.))
        with self.assertRaises(ValueError):
            c.step(4.05,.8,.20,0.,velocity_up=0.,lio_up=.8)

    def test_lio_check(self):
        for z in (None, float('nan'), .42, 1.08):
            with self.subTest(z=z),self.assertRaises(ValueError):
                Vertical(PLAN,0.).step(.05,.8,.8,0.,velocity_up=0.,lio_up=z)
        c=Vertical(PLAN,0.)
        for i in range(1,81):
            before=c.lio_bias
            c.step(i*.05,.94,.8,0.,velocity_up=0.,lio_up=.8)
            self.assertLessEqual(abs(c.lio_bias-before),.004001)
        self.assertAlmostEqual(c.h,.8,delta=.002)
        self.assertAlmostEqual(c.lio_bias,.14,delta=.002)

    def test_one_shot(self):
        with tempfile.TemporaryDirectory() as d,patch.dict(os.environ,XDG_RUNTIME_DIR='/tmp'):
            import service
            with patch.object(service,'STORE',Path(d)),patch.object(service,'MISSION',Path(d)/'current.kmgr'):
                mgr=service.Manager()
                with patch.object(mgr,'start',return_value=True) as start:
                    self.assertTrue(mgr.publish(SOURCE.encode())['started'])
                    self.assertFalse(mgr.prepare())
                    self.assertFalse(mgr.boot())
                    self.assertEqual(start.call_count,1)

if __name__=='__main__':
    unittest.main()
