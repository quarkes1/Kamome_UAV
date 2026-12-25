import unittest,math,cmath
from pattern import Search,point,inside_search_area,SEARCH_SECONDS,SITE_HALF_WIDTH,SWEEP,wrap
from scene import render
from marker import detect

class Tests(unittest.TestCase):
    def test_angles(self):
        for h in (.47,.8,1.45):
            for deg in range(-180,180,15):
                a=math.radians(deg)
                z=.08+.04j
                result=detect(render(z,a,h),h)
                self.assertIsNotNone(result,(h,deg))
                self.assertLess(abs(wrap(result[1]-a)),.09)
                self.assertLess(abs(result[0]-z),.015)
                self.assertIsNone(detect(render(z,a,h,False),h))
    def test_centered_handoff(self):
        for deg in range(-180,180,15):
            angle=math.radians(deg)
            found=detect(render(0j,angle,.60),.60)
            self.assertIsNotNone(found,deg)
            self.assertLess(abs(found[0]),.015)
            self.assertLess(abs(wrap(found[1]-angle)),.09)
    def test_sweep(self):
        for path,d in ((SWEEP,SEARCH_SECONDS),):
            last=0j
            for i in range(d*20+1):
                p=point(path,i/20,d)
                self.assertTrue(inside_search_area(p))
                self.assertLessEqual(abs(last-p),.25/20+1e-9)
                last=p
    def scenario(self,case):
        s=Search()
        goal=.32-.23j
        for i in range(2600):
            t=i/20
            hit=(t, (goal-s.xy)*cmath.exp(-1j*s.yaw),wrap(2.7-s.yaw))
            if case=='lost' and t>2:hit=None
            if case in ('absent','unsafe'):hit=None
            if case=='stale':hit=(t-1,0j,0)
            s.update(t,s.xy,s.yaw,s.height,hit,path_clear=case!='blocked',
                     site_clear=case!='unsafe',below_clear=case!='below')
            if s.phase in ('land','takeover'):return s,t
        self.fail(case)
    def test_good(self):
        s,t=self.scenario('found')
        self.assertEqual(s.landed_on,'book')
        self.assertTrue(0<t<30)
    def test_timeout(self):
        for case in ('absent','stale'):
            s,t=self.scenario(case)
            self.assertEqual(s.landed_on,'in_place')
            self.assertTrue(SEARCH_SECONDS<=t<SEARCH_SECONDS+3)
    def test_lost(self):
        self.assertEqual(self.scenario('lost')[0].landed_on,'book')
    def test_direct_landing_and_no_visual_checks_after_handoff(self):
        for altitude in (.8, 1., 1.45):
            s=Search()
            for i in range(6):
                t=i/20
                s.update(t,0j,0.,altitude,(t,0j,0.),
                         path_clear=True,site_clear=False,below_clear=True)
                self.assertEqual(s.phase,'search' if i<5 else 'land')
            self.assertEqual(s.landed_on,'book')
            self.assertEqual(s.height,altitude)
            s.update(.30,0j,0.,altitude,None,
                     path_clear=False,site_clear=False,below_clear=False)
            self.assertEqual((s.phase,s.landed_on),('land','book'))

    def test_landing_requires_clearance(self):
        s=Search()
        for i in range(6):
            t=i/20
            s.update(t,0j,0.,1.45,(t,0j,0.),
                     path_clear=True,site_clear=False,below_clear=False)
        self.assertEqual(s.phase,'align')
        self.assertIsNone(s.landed_on)
        s.update(.30,0j,0.,1.45,(.30,0j,0.),
                 path_clear=True,site_clear=False,below_clear=True)
        self.assertEqual(s.phase,'land')

    def test_repeated_loss_budget(self):
        s=Search()
        for i in range(2800):
            t=i/20
            hit=(t,.33-.15j,0) if i%12<8 else None
            s.update(t,0j,0.,s.height,hit,path_clear=True,site_clear=True,below_clear=True)
            if s.phase=='settle':break
        self.assertEqual(s.phase,'settle')
        self.assertAlmostEqual(s.search_time,SEARCH_SECONDS,places=5)
        self.assertGreater(s.losses,1)
    def test_unsafe(self):
        for case in ('unsafe','blocked','below'):
            self.assertEqual(self.scenario(case)[0].phase,'takeover')
    def test_timeout_off_origin(self):
        for lost_clearance in (True,False):
            s=Search()
            s.phase='recover'
            s.search_time=SEARCH_SECONDS-.01
            p=.49-.31j
            for i in range(24):
                s.update(i*.05,p,.72,1.13,None,path_clear=True,
                         site_clear=not (lost_clearance and i>=10),below_clear=True)
                self.assertEqual((s.xy,s.yaw,s.height),(p,.72,1.13))
                if s.phase in ('land','takeover'):break
            self.assertEqual(s.phase,'takeover' if lost_clearance else 'land')
            if not lost_clearance:self.assertGreaterEqual(i*.05,1.)
    def test_boundary(self):
        with self.assertRaises(ValueError):
            Search().update(0,SITE_HALF_WIDTH*1j,0,1,None,path_clear=True,site_clear=True,below_clear=True)

if __name__=='__main__':unittest.main()
