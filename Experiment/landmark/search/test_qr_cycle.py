import unittest

import cv2 as cv
import numpy as np

from kmgr import parse
from qr_cycle import GroundRestart
from qr_marker import QRMarker


class QRTests(unittest.TestCase):
    def test_known_qr_geometry(self):
        code=cv.QRCodeEncoder_create().encode('KAMOME-TEST-ONLY')
        frame=np.full((540,960,3),140,np.uint8)
        frame[220:320,430:530]=cv.resize(code,(100,100),interpolation=cv.INTER_NEAREST)[:,:,None]
        hit=QRMarker()(frame,1.45)
        self.assertIsNotNone(hit)
        self.assertLess(abs(hit[0]-complex(.0808,.0024)),.02)
        self.assertIsNone(QRMarker()(np.full_like(frame,140),1.45))

    def test_fixed_mission_shape(self):
        base='lidar_init();takeoff(0.8m);hold(3s);altitude_to(1.45m);hold(2s);'
        plan=parse(base+'qr_then_landmark(0.3m,-0.2m);land();wait_for_lock();')
        self.assertEqual(plan.qr_offset,(.3,-.2))
        self.assertTrue(plan.landmark)
        with self.assertRaises(ValueError):
            parse(base+'qr_then_landmark(0m,0m);hold(1s);land();wait_for_lock();')

    def test_dwell_and_one_shot_rearm(self):
        restart=GroundRestart(10.)
        def update(t, armed=False, offboard=True, allowed=True):
            return restart.update(t,allowed=allowed,armed=armed,offboard=offboard,baseline_ready=True)
        self.assertEqual(update(10.),'dwell')
        self.assertEqual(update(11.99),'dwell')
        self.assertEqual(update(12.,offboard=False),'prime')
        self.assertEqual(update(12.02),'request')
        self.assertEqual(update(12.1),'prime')
        self.assertEqual(update(12.2,armed=True),'start')
        self.assertEqual(update(12.2,allowed=False),'abort')

    def test_unexpected_arm_during_dwell_fails(self):
        self.assertEqual(GroundRestart(0.).update(
            1.,allowed=True,armed=True,offboard=True,baseline_ready=True),'abort')


if __name__ == '__main__':
    unittest.main()
