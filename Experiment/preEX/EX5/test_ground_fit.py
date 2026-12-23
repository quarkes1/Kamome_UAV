import unittest
import numpy as np
from sphere import Mount, floor_cells, hazard
from ground_fit import StaticGround
from kmgr import parse,Vertical
from route import Route

def scene(h=.26,slope=0.,count=8):
    a=np.arange(96)*np.pi/48
    a=a[a<count*np.pi/4]
    r=np.linspace(2.,3.2,8)
    x=(np.cos(a[:,None])*r).ravel()
    y=(np.sin(a[:,None])*r).ravel()
    return np.array([x,y,-h+slope*x])

M=Mount(0,0,None,.30)
ZERO=np.zeros(3)
I=np.eye(3)
PLAN=parse('lidar_init();takeoff(0.8m);hold(3s);move_to(1m,0m);land();wait_for_lock();')


class Fit(unittest.TestCase):
    def run_fit(self,p,tof=.16,rot=I):
        g=StaticGround(M)
        for i in range(12):
            g.observe(i*.1,p,rot,tof,ZERO)
        return g

    def test_height_independent(self):
        for h in (.18,.26,.34,.46):
            for tof in (.14,.19):
                g=self.run_fit(scene(h),tof)
                self.assertAlmostEqual(g.mount.ground_height,h)
                self.assertIsNone(g.observe(2.,scene(),I,.16,ZERO))

    def test_vertical_wall_and_stool(self):
        chair=scene(.07,count=1)*np.array([[.25],[.25],[1.]])
        wall=np.tile(scene(),(1,3))
        wall[2]=np.repeat([-.19,-.26,-.33],wall.shape[1]//3)
        self.assertIsNone(self.run_fit(wall).mount)
        self.assertIsNone(self.run_fit(chair).mount)
        g=self.run_fit(np.hstack((scene(),chair)))
        self.assertAlmostEqual(g.mount.ground_height,.26)
        self.assertIn('球内',hazard(chair,g.mount,I[2],0,0,pose=(ZERO,I)))

    def test_degenerate_or_ambiguous(self):
        self.assertIsNone(self.run_fit(scene(count=3)).mount)
        self.assertIsNone(self.run_fit(scene(),float('nan')).mount)
        self.assertIsNone(self.run_fit(scene(slope=.12)).mount)
        self.assertIsNone(self.run_fit(np.hstack((scene(.22),scene(.4)*np.array([[1.5],[1.5],[1.]])))).mount)

    def test_tilt(self):
        c,s=np.cos(.10),np.sin(.10)
        rot=np.array([[c,0,s],[0,1,0],[-s,0,c]])
        g=self.run_fit(rot.T@scene(.29,.012),.17,rot)
        self.assertAlmostEqual(g.mount.ground_height,.29,places=3)
        self.assertAlmostEqual(g.mount.slope_x,.012,places=3)
        pts=np.array([[2.,2.],[0.,0.],[-.266,-.20]])
        self.assertEqual(floor_cells(g.mount,pts,pts[2],pts[2],.05).tolist(),[True,False])

    def test_reset(self):
        g=StaticGround(M)
        for i in range(12):
            self.assertIsNone(g.observe(i*.1,scene(),I,.16+.03*(i%2),ZERO))
        self.assertIsNone(g.observe(1.2,scene(),I,.16,np.array([.1,0,0])))

    def test_tof_cannot_drive_altitude(self):
        a,b=Vertical(PLAN,0),Vertical(PLAN,0)
        for i in range(1,45):
            now=i*.1
            px4=min(.8,now*.35)
            self.assertEqual(a.step(now,px4,px4,0,velocity_up=0),
                             b.step(now,px4,px4+.1,0,velocity_up=0))
        self.assertEqual(b.phase,'hold')
        with self.assertRaises(ValueError):
            b.step(4.5,.8,.3,0,velocity_up=0)
        route=Route(PLAN,(0,0),0,0,lambda msg:None)
        a.phase='route'
        self.assertEqual(route.update(.05,a,(0,0),0,scene(),.71,.8,problem=None),.8)
        with self.assertRaises(ValueError):
            route.update(.1,a,(0,0),0,scene(),.51,.8,problem=None)

if __name__=='__main__':
    unittest.main()
