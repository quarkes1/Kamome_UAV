import math
import unittest
import numpy as np
from obstacle_map import WorldSnapshot,Memory,keys,rotation
from sphere import Mount

M=Mount(0,0,None,.3)
P=(0.,0.,0.,1.,0.,0.,0.)
WALL=np.array([[4.],[0.],[0.]])
CHAIR=np.array([[-1.225],[.025],[.125]])


def floor():
    a=np.arange(160)*math.pi/80
    return np.array([.58*np.cos(a),.58*np.sin(a),np.full_like(a,-.3)])


class TestMemory(unittest.TestCase):
    def test_blind_climb_and_yaw(self):
        m=Memory()
        for i in range(12):
            m.observe(i*.1,np.hstack((floor(),CHAIR)),P)
        self.assertIsNone(m.check(M,0))
        for i in range(1,11):
            a=i*math.pi/20
            pose=(-.08*i,0,.08*i,math.cos(a),0,0,math.sin(a))
            m.observe((11+i)*.1,WALL,pose)
        self.assertIn('记忆障碍',m.history(M))
        self.assertIn('记忆障碍',m.check(M,.8))
        self.assertIn(keys(CHAIR)[0],m.ids)

    def test_visibility(self):
        m=Memory()
        key=keys(CHAIR)[0]
        m.observe(0,CHAIR,P)
        for i in range(1,12):
            m.observe(i*.1,np.hstack((CHAIR*.5,CHAIR*2)),P)
        self.assertIn(key,m.ids)
        for i in range(12,14):
            m.observe(i*.1,CHAIR*2,P)
        self.assertIn(key,m.ids)
        m.observe(1.3,CHAIR*2,P)
        self.assertIn(key,m.ids)
        m.observe(1.4,CHAIR*2,P)
        self.assertNotIn(key,m.ids)

    def test_out_of_view(self):
        m=Memory()
        m.observe(0,CHAIR,P)
        for i in range(1,101):
            m.observe(i*.1,WALL,P)
        self.assertIn(keys(CHAIR)[0],m.ids)
        self.assertIsNone(m.history(M))
        self.assertIn('覆盖不足',m.check(M,0))

    def test_jump(self):
        for t,p in ((.5,P),(.1,(1.,0.,0.,1.,0.,0.,0.))):
            m=Memory()
            m.observe(0,CHAIR,P)
            m.observe(t,WALL,p)
            self.assertIsNotNone(m.fault)
            self.assertIn('跳变',m.check(M,0))

    def test_floor_memory_and_live(self):
        m=Memory()
        for i in range(12):
            m.observe(i*.1,floor(),P)
        m.observe(1.2,WALL,P)
        self.assertIsNone(m.check(M,0))
        m.observe(1.3,np.array([[0.],[.55],[-.2]]),P)
        self.assertIn('球内',m.check(M,0))

    def test_world_no_ground(self):
        m=Memory()
        with self.assertRaises(ValueError):
            WorldSnapshot(m)
        for i in range(12):
            m.observe(i*.1,CHAIR,P)
        w=WorldSnapshot(m)
        self.assertFalse(w.nearest(P)[0])
        for yaw in (0.,1.,-2.):
            pose=(-.8,0,.8,math.cos(yaw/2),0,0,math.sin(yaw/2))
            hit,d,xyz=w.nearest(pose)
            self.assertTrue(hit)
            np.testing.assert_allclose(xyz,CHAIR[:,0])
        for i in range(12,15):
            m.observe(i*.1,CHAIR*2,P)
        self.assertTrue(w.nearest(pose)[0])
        with self.assertRaises(ValueError):
            w.nearest([float('nan'),*P[1:]])

    def test_uncertain_floor_is_not_erased(self):
        m=Memory()
        for i in range(12):
            m.observe(i*.1,floor(),P)
        self.assertTrue(WorldSnapshot(m).nearest(P)[0])

    def test_segment_between_clear_endpoints(self):
        m=Memory()
        for i in range(12):
            m.observe(i*.1,CHAIR,P)
        w=WorldSnapshot(m)
        end=(-2.5,0,0,0,0,0,1)
        self.assertFalse(w.nearest(P)[0] or w.nearest(end)[0])
        self.assertTrue(w.segment(P,end)[0])
        self.assertFalse(w.segment(P,P)[0])
        self.assertFalse(w.segment(P,(2.,0.,0.,1.,0.,0.,0.))[0])
        with self.assertRaises(ValueError):
            w.segment(P,(1.,0.,0.,.5,.5,.5,.5))

    def test_frame(self):
        np.testing.assert_allclose(rotation([.5,.5,.5,.5])@np.array([1,0,0]),[0,1,0])


if __name__=='__main__':
    unittest.main()
