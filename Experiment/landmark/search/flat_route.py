"""Landmark route with live clearance and a hold for manual takeover."""
import cmath
import math
import numpy as np
from route import Route, clearance
from orbit import vertical_gap
from pattern import Search


class FlatRoute(Route):
    observation = None
    site_verified = False
    cloud_stamp = None

    def advance(self, now, dt, p, heading, points, controller, height_up):
        if self.plan.route[self.index][0] != 'landmark_search':
            return super().advance(now, dt, p, heading, points, controller, height_up)
        if not hasattr(self, 'search'):
            self.search = Search()
        s = self.search
        if s.phase == 'takeover':
            return
        x,y,z = points
        valid = (self.cloud_stamp is not None and 0 <= now-self.cloud_stamp < .25
                 and np.count_nonzero(np.isfinite(x+y+z) & (np.hypot(x,y)>.1)) >= 100)
        flat = math.isfinite(height_up) and .30 < height_up <= 1.6
        below_clear = valid and flat and math.isinf(vertical_gap(points, -1, height_up))
        previous = s.phase
        s.update(now,p,heading,height_up,self.observation,path_clear=valid and flat,
                 site_clear=self.site_verified,below_clear=below_clear)
        delta = s.xy-p
        if valid and abs(delta)>1e-5:
            gap = clearance(points,cmath.phase(delta)-heading)
            if not math.isfinite(gap) or gap < .80:
                s.phase = 'takeover'
        if s.phase=='takeover':
            self.xy,self.yaw,self.height = p,heading,height_up
            s.landed_on = None
        else:
            self.xy,self.yaw,self.height = s.xy,s.yaw,s.height
            if s.phase=='land':
                controller.phase='land'
        if previous != s.phase:
            self.log(f'{now:.3f} {previous} -> {s.phase} target={s.landed_on} search={s.search_time:.3f}s')
