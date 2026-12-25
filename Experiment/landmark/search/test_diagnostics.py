"""Offline landing diagnostics. No hardware, image server or ROS required."""
import math
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from flat_route import FlatRoute
from kmgr import Plan, Vertical
from live_camera import LiveCamera, Pose
from pattern import Search


class Diagnostics(unittest.TestCase):
    def test_vertical_last_good_and_reconstructed_sample(self):
        c = Vertical(Plan(.8, 3), 7442.09)
        c.phase = 'route'
        c.step(7442.142515, 1.076843262, math.nan, 0., velocity_up=.0147, lio_up=1.424229672)
        # This reconstructed sample crossed the former disagreement limit.
        c.step(7442.194, 1.076843262, math.nan, 0., velocity_up=.0147, lio_up=1.427567224)
        self.assertEqual(c.h,1.427567224)
        self.assertLess(c.lio_bias,0.)
        c.step(7442.245, 1.85, math.nan, 0., velocity_up=0., lio_up=1.427567224)
        self.assertEqual(c.h,1.427567224)

    def test_vertical_limit_reasons(self):
        for px4,lio,az,reason in [(1.,1.,-6.01,'accel'), (1.86,1.86,0.,'height'),
                                  (.8,1.9,7.,'height+accel'), (1.,math.nan,0.,'height')]:
            with self.subTest(reason=reason):
                c = Vertical(Plan(.8,3), 0.)
                with self.assertRaises(ValueError) as raised:
                    c.step(.05, px4, 0., az, velocity_up=.01, lio_up=lio)
                self.assertIn('trip=' + reason + ' ', str(raised.exception))
        Vertical(Plan(.8,3), 0.).step(.05, 0., 99., 6., velocity_up=0., lio_up=.35)

    @staticmethod
    def camera():
        with patch('live_camera.Thread'):
            return LiveCamera()

    def test_camera_uses_selected_sample(self):
        cam = self.camera()
        pose = Pose(10., 0j, 0., 1., True)
        self.assertIsNone(cam.observation(pose))
        self.assertEqual((cam.observation_reason, cam.observation_age_s), ('no_frame', None))
        cam.samples = ((9.9, (1j, 0.), 'ok'), (10.01, None, 'no_detection'))
        self.assertTrue(cam.ready(10.))
        self.assertEqual(cam.observation(pose), (9.9,1j,0.))
        self.assertAlmostEqual(cam.observation_age_s, .1)
        self.assertIsNone(cam.observation(Pose(10.,0j,0.,1.,False)))
        self.assertEqual(cam.observation_reason, 'tilt_now')
        cam.last_skip = (10.2, 'duplicate')
        self.assertIsNone(cam.observation(Pose(10.22,0j,0.,1.,True)))
        self.assertEqual(cam.observation_reason, 'stale_frame/duplicate')

    def test_detector_switch_discards_old_observations(self):
        cam = self.camera()
        cam.samples = ((9.95, (1j, 0.), 'ok'),)
        self.assertTrue(cam.ready(10.))
        cam.select_detector(lambda frame, height: None)
        self.assertFalse(cam.ready(10.))
        self.assertIsNone(cam.observation(Pose(10.,0j,0.,1.,True)))

    def test_receive_reasons(self):
        for stamp,level,reason in [(9.8,True,'stale_pose'),(9.95,False,'tilt_capture'),
                                   (9.95,True,'no_detection')]:
            cam = self.camera()
            cam.pose = Pose(stamp,0j,0.,1.,level)
            cam.stopped = Mock()
            cam.stopped.is_set.side_effect = [False, True]
            with patch('live_camera.time.monotonic',return_value=10.), patch('live_camera.urlopen') as req, \
                 patch('live_camera.cv.imdecode',return_value=np.zeros((540,960,3),np.uint8)):
                req.return_value.__enter__.return_value.read.return_value = b'sample'
                cam._receive()
            self.assertIsNone(cam.observation(Pose(10.05,0j,0.,1.,True)))
            self.assertEqual(cam.observation_reason, reason)

    def test_dropout_after_lock_keeps_moving_to_saved_center(self):
        s = Search()
        options = dict(path_clear=True,site_clear=False,below_clear=True)
        for i in range(6):
            t=i*.05
            s.update(t,0j,0.,1.45,(t,.3j,0.),**options)
        self.assertEqual(s.phase,'align')
        self.assertEqual(s.locked_target,.3j)
        for i in range(6,70):
            s.update(i*.05,s.xy,0.,1.45,None,camera_stale=True,**options)
            if s.phase=='land':
                break
        self.assertEqual((s.phase,s.landed_on),('land','book'))
        self.assertLess(abs(s.xy-.3j),.045)

    def test_bad_correction_and_missing_frames_do_not_move_lock(self):
        s = Search()
        options = dict(path_clear=True,site_clear=False,below_clear=False)
        for i in range(6):
            t=i*.05
            s.update(t,0j,0.,1.,(t,.3j,0.),**options)
        for i in range(6,14):
            t=i*.05
            s.update(t,0j,0.,1.,(t,.41j,0.),**options)
        self.assertEqual(s.phase,'align')
        self.assertEqual(s.target,.3j)
        s.update(.75,.3j,0.,1.,None,**options)
        self.assertIsNone(s.landed_on)
        s.update(.80,.3j,0.,1.,None,path_clear=False,site_clear=False,below_clear=True)
        self.assertEqual(s.phase,'takeover')

    def test_phase_timeout_and_reuse(self):
        s = Search()
        s.phase, s.start, s.since = 'align', 0., .5
        s.target, s.angle, s.last_seen = 0j, 0., 22.4
        args = dict(path_clear=True,site_clear=True,below_clear=True)
        s.update(22.45,.2j,0.,1.45,(22.4,0j,0.),**args)
        self.assertEqual((s.phase,s.observation_result),('align','not_new'))
        s.update(22.55,.2j,0.,1.45,(22.54,-.2j,0.),**args)
        self.assertEqual((s.phase,s.observation_result),('recover','phase_timeout'))


if __name__ == '__main__':
    unittest.main()
