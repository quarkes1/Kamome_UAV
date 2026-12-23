import unittest
import numpy as np
from observed import report,proximity,FlatReference
from obstacle_map import Memory

class Observed(unittest.TestCase):
    def test_gate(self):
        self.assertIn('error',report(Memory()))
        self.assertTrue(proximity(np.array([[-.8],[0.],[0.]]))['hit'])
        self.assertFalse(proximity(np.array([[-.81],[0.],[0.]]))['hit'])

    def test_blind(self):
        m=Memory()
        pose=(0.,0.,0.,1.,0.,0.,0.)
        for i in range(12):
            m.observe(i*.1,np.array([[-.55],[.02],[-.23]]),pose)
        self.assertTrue(report(m)['live']['hit'])
        m.observe(1.2,np.array([[2.],[0.],[0.]]),pose)
        self.assertFalse(report(m)['live']['hit'])
        self.assertTrue(report(m)['history']['hit'])
        m.observe(2.,np.array([[2.],[0.],[0.]]),pose)
        self.assertIn('error',report(m))

    def test_predicted(self):
        m=Memory()
        for i in range(12):
            m.observe(i*.1,np.array([[-1.3],[.01],[.52]]),(0.,0.,0.,1.,0.,0.,0.))
        result=report(m)
        self.assertFalse(result['history']['hit'])
        self.assertIsNotNone(result['paths']['前'])
        self.assertIsNone(result['paths']['后'])

    def flat(self,extra):
        m=Memory()
        ref=FlatReference()
        floor=[[-.375-.10*i,.10*j,-.31] for i in range(12) for j in range(-4,5)]
        scan=np.array(floor+extra+[[1.9,0.,0.]]).T
        for i in range(12):
            m.observe(i*.1,scan,(0.,0.,0.,1.,0.,0.,0.))
            ref.update(m)
        return m,ref

    def test_one_sector(self):
        m,ref=self.flat([])
        r=report(m,ref)
        self.assertAlmostEqual(ref.level,-.31)
        self.assertTrue(r['unfiltered']['live']['hit'])
        self.assertFalse(r['live']['hit'])
        self.assertFalse(r['history']['hit'])
        self.assertTrue(report(m)['history']['hit'])

    def test_unseen_tile_is_not_floor(self):
        m,ref=self.flat([])
        m.observe(1.2,np.array([[.51],[0.],[-.31]]),(0.,0.,0.,1.,0.,0.,0.))
        r=report(m,ref)
        self.assertTrue(r['live']['hit'])
        self.assertTrue(r['history']['hit'])

    def test_low_stool_and_mixed_cell(self):
        m,ref=self.flat([[-.35,0.,-.28],[-.35,0.,-.32],[-.53,.18,.12]])
        r=report(m,ref)
        self.assertTrue(r['live']['hit'])
        self.assertTrue(r['history']['hit'])
        self.assertLess(r['history']['distance'],.40)
        m.observe(1.2,np.array([[1.9],[0.],[0.]]),(0.,0.,0.,1.,0.,0.,0.))
        ref.update(m)
        self.assertTrue(report(m,ref)['history']['hit'])

    def test_two_layers_fall_back(self):
        m,ref=self.flat([[-1.6-.09*i,.09*j,-.51] for i in range(6) for j in range(-3,4)])
        self.assertIsNone(ref.level)
        self.assertTrue(report(m,ref)['live']['hit'])

if __name__=='__main__':
    unittest.main()
