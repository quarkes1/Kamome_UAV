"""Landmark route with live clearance and a hold for manual takeover."""
import cmath
import math
import numpy as np
from route import Route, clearance
from orbit import vertical_gap
from pattern import Search, SITE_HALF_LENGTH, SITE_HALF_WIDTH

SEARCH_CLEARANCE = .80


class FlatRoute(Route):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.radius_limit = max(self.radius_limit, math.hypot(SITE_HALF_LENGTH, SITE_HALF_WIDTH))

    marker_offset = 0j
    observation = None
    observation_reason = 'unspecified'
    observation_age_s = None
    last_rejection_log = -math.inf
    site_verified = False
    cloud_stamp = None

    def advance(self, now, dt, p, heading, points, controller, height_up):
        if self.plan.route[self.index][0] != 'landmark_search':
            return super().advance(now, dt, p, heading, points, controller, height_up)
        if not hasattr(self, 'search'):
            self.search = Search(self.xy)
            self.search.yaw = self.yaw
        s = self.search
        if s.phase == 'takeover':
            return
        x,y,z = points
        valid = (self.cloud_stamp is not None and 0 <= now-self.cloud_stamp < .25
                 and np.count_nonzero(np.isfinite(x+y+z) & (np.hypot(x,y)>.1)) >= 100)
        flat = math.isfinite(height_up) and .30 < height_up <= 1.6
        previous = s.phase
        below_clear = valid and flat and (previous == "search" or math.isinf(vertical_gap(points, -1, height_up)))
        obs = self.observation
        if obs is not None and self.marker_offset:
            stamp, delta, angle = obs
            obs = (stamp, delta+self.marker_offset*cmath.exp(-1j*heading), angle)
        s.update(now,p,heading,height_up,obs,path_clear=valid and flat,
                 site_clear=self.site_verified,below_clear=below_clear,
                 camera_stale=self.observation_reason.split("/", 1)[0] == "stale_frame")
        delta = s.xy-p
        if valid and abs(delta)>1e-5:
            gap = clearance(points,cmath.phase(delta)-heading)
            if not math.isfinite(gap) or gap < SEARCH_CLEARANCE:
                self.log(f'{now:.3f} horizontal_clearance_m={gap:.3f} minimum_m={SEARCH_CLEARANCE:.2f}'
                         f' phase={s.phase} position_m={p.real:.3f},{p.imag:.3f}')
                s.phase = 'takeover'
        if s.phase=='takeover':
            self.xy,self.yaw,self.height = p,heading,height_up
            s.landed_on = None
        else:
            self.xy,self.yaw,self.height = s.xy,s.yaw,s.height
            if s.phase=='land':
                controller.phase='land'
        transition = previous != s.phase
        # Always explain an interrupted approach. Bound output during sustained
        # search/recovery, without treating reuse of a valid sample as a loss.
        result = s.observation_result
        diagnose = result and result != 'not_new' and (transition or now-self.last_rejection_log >= 1.)
        if transition or diagnose:
            event = (f'{now:.3f} {previous} -> {s.phase} target={s.landed_on} search={s.search_time:.3f}s'
                     if transition else f'{now:.3f} {s.phase}')
            if diagnose or (transition and s.phase == 'recover'):
                age = self.observation_age_s
                age_ms = f'{age*1000:.2f}' if age is not None else 'na'
                event += f' vision={result} camera={self.observation_reason} age_ms={age_ms} h_m={height_up:.3f}'
                self.last_rejection_log = now
            self.log(event)
