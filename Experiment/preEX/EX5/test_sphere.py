"""Run against the staged EX5 installation, not the old Gazebo snapshot."""
import math
import unittest
import numpy as np
from sphere import hazard, Mount, GroundReference
from route import Route
from kmgr import parse, Vertical

M = Mount(0,0,.15,.30)
UP = (0.,0.,1.)


def floor(rise=.5, tilt=0.):
    a = (np.arange(128)+.5)*math.pi/64
    x,y = .55*np.cos(a),.55*np.sin(a)
    return np.array([x,y,(-.30-rise-x*math.sin(tilt))/math.cos(tilt)])


class Guard(unittest.TestCase):
    def check_point(self,point,mount=M,radius=.8):
        return hazard(np.column_stack((floor(),point)),mount,UP,.5,.5,radius)

    def test_full_sphere(self):
        for axis in np.eye(3):
            for sign in (-1,1):
                p = sign*axis
                self.assertIsNotNone(self.check_point(.8*p-[0,0,.15]))
                self.assertIsNone(self.check_point(.801*p-[0,0,.15]))
        self.assertIsNotNone(self.check_point([.1,.3,-.65]))
        self.assertIsNone(self.check_point([.65,.45,-.50]))
        self.assertIsNotNone(self.check_point([.79,0,-.15],radius=.2))
        self.assertIsNotNone(self.check_point([.95,0,-.15],radius=1.))

    def test_attitude_and_ground(self):
        for a in (0.,.14,-.15):
            self.assertIsNone(hazard(floor(.35,a),M,(math.sin(a),0,math.cos(a)),.35,.35))
        self.assertIsNone(hazard(floor(0.),M,UP,0.,0.))
        self.assertIsNotNone(hazard(floor(.35),M,UP,.35,.1))
        self.assertIsNotNone(hazard(floor(.35),M,UP,.5,.5))

    def test_stool_not_new_ground(self):
        chair = floor(.15)
        self.assertIn('球内',hazard(np.hstack((floor(),chair)),M,UP,.5,.15))
        self.assertIn('球内',hazard(chair,M,UP,.5,.15))

    def test_unknown(self):
        for pts in (floor()[:,:10],floor()*5,np.zeros((3,20)),np.full((3,20),np.nan)):
            self.assertIsNotNone(hazard(pts,M,UP,.5,.5))
        self.assertIsNotNone(hazard(floor(),None,UP,.5,.5))
        self.assertIsNotNone(self.check_point([.72,0,-.5],Mount(0,0,None,.30)))
        self.assertIsNone(self.check_point([.72,0,-.5],Mount(0,0,.05,.30)))

    def test_static_plane(self):
        g = GroundReference(M)
        normal = (0.,math.sin(.08),math.cos(.08))
        x,y,z = floor(0.)
        rho = np.tile([.4,.6,.85,1.1],32)
        x,y = x*rho/.55,y*rho/.55
        points = np.array([x,y,(-.32-y*normal[1])/normal[2]])
        chair = np.array([[.4]*100,[.1]*100,[-.05]*100])
        for i in range(12):
            m = g.observe(i*.1,np.column_stack((points,chair)),normal)
            if i < 11:
                self.assertIsNone(m)
        self.assertAlmostEqual(m.ground_height,.32)
        self.assertIsNone(g.observe(2.,points,normal))
        for i in range(20):
            self.assertIsNone(g.observe(2.,points,normal))
        self.assertIsNone(g.observe(2.1,floor(0.),UP))
        self.assertIsNone(g.observe(2.2,chair,UP))

    def test_no_wall_or_stool_plane(self):
        for points in (floor(0.),floor(0.)[:,:16],floor(0.)*4):
            g=GroundReference(M)
            for i in range(15):
                self.assertIsNone(g.observe(i*.1,points,UP))

    def test_latched(self):
        plan=parse('lidar_init();takeoff(0.8m);hold(3s);move_to(1m,0m);land();wait_for_lock();')
        for phase in ('takeoff','hold','route'):
            c=Vertical(plan,0)
            c.phase,c.h=phase,.5
            r=Route(plan,(0,0),0,0,lambda msg:None)
            for t,problem in ((.05,'stool'),(.1,None),(25.,None)):
                ref=r.update(t,c,(.1,0),0,floor(),.5,.8,problem=problem)
                self.assertEqual((r.index,r.xy,ref,c.phase),(0,.1,.5,phase))
            with self.assertRaises(ValueError):
                c.step(.6,.5,.5,0,velocity_up=0,stopped=True)


if __name__=='__main__':
    unittest.main()
