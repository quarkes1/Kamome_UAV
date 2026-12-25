"""Landmark route with live clearance and a hold for manual takeover."""
import cmath
import math
import numpy as np
from route import Route, clearance
from orbit import vertical_gap
from pattern import Search, SEARCH_SECONDS, SITE_HALF_LENGTH, SITE_HALF_WIDTH, inside_search_area, lane_path, limit

SEARCH_CLEARANCE = .80
RETREAT_DISTANCE = .35
RETREAT_SPEED = .15
RETREAT_TIMEOUT = 6.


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

    retreat = None
    priority = None
    lane_search = False
    return_after_retreat = False

    def retreat_step(self, now, dt, p, heading, points, valid, height_up):
        s = self.search
        goal, direction, started = self.retreat
        rear_gap = clearance(points, cmath.phase(direction)-heading) if valid else math.inf
        if not valid or not math.isfinite(rear_gap) or rear_gap < SEARCH_CLEARANCE or now-started > RETREAT_TIMEOUT:
            self.log(f'{now:.3f} retreat -> takeover rear_clearance_m={rear_gap:.3f}')
            s.phase = 'takeover'
            self.xy,self.yaw,self.height = p,heading,height_up
            self.retreat = None
            return
        if abs(goal-p) < .08:
            if s.lanes is not None:
                remaining = s.lanes
                s.lane_index = min(range(len(remaining)), key=lambda i: abs(p-remaining[i]))
            else:
                next_index = int((started-s.start)/SEARCH_SECONDS*(len(s.sweep)-1))+2
                remaining = s.sweep[next_index:]
                s.sweep = (p, *remaining) if remaining else (p,p)
            s.start = now
            s.xy = p
            self.retreat = None
            if self.return_after_retreat:
                self.return_after_retreat = False
                s.phase,s.since,s.stable = 'return_home',now,None
                self.log(f'{now:.3f} retreat -> return_home: insufficient search waypoints')
            else:
                self.log(f'{now:.3f} retreat -> search remaining_waypoints={len(remaining)}')
        else:
            s.xy += limit(goal-s.xy, RETREAT_SPEED*dt)
        s.last = now
        self.xy,self.yaw,self.height = s.xy,s.yaw,s.height

    def advance(self, now, dt, p, heading, points, controller, height_up):
        if self.plan.route[self.index][0] != 'landmark_search':
            return super().advance(now, dt, p, heading, points, controller, height_up)
        if not hasattr(self, 'search'):
            self.search = Search(self.xy)
            self.search.yaw = self.yaw
            self.search.priority = self.priority
            if getattr(self.plan, 'qr_offset', None) is not None:
                self.search.search_limit = 120.
                self.search.return_on_timeout = True
            if self.search.return_on_timeout or self.lane_search:
                self.search.lanes = lane_path(self.xy)
        s = self.search
        if s.phase in ('takeover', 'land'):
            return
        x,y,z = points
        valid = (self.cloud_stamp is not None and 0 <= now-self.cloud_stamp < .25
                 and np.count_nonzero(np.isfinite(x+y+z) & (np.hypot(x,y)>.1)) >= 100)
        flat = math.isfinite(height_up) and .30 < height_up <= 1.6
        if self.retreat is not None:
            s.search_time += dt
            self.retreat_step(now, dt, p, heading, points, valid and flat and inside_search_area(p), height_up)
            return
        previous = s.phase
        below_clear = valid and flat and math.isinf(vertical_gap(points, -1, height_up))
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
                if previous == s.phase == 'search' and math.isfinite(gap):
                    direction = -delta/abs(delta)
                    goal = p+direction*RETREAT_DISTANCE
                    lanes = s.lanes
                    if lanes is not None and s.priority is None:
                        blocked = lanes[s.lane_index]
                        remaining = lanes[s.lane_index+1:] + lanes[:s.lane_index]
                        if remaining:
                            self.log(f'{now:.3f} skip blocked waypoint {blocked.real:.3f},{blocked.imag:.3f}')
                        lanes = remaining
                    if inside_search_area(goal) and (lanes or lanes is None or s.return_on_timeout):
                        self.return_after_retreat = s.return_on_timeout and lanes is not None and len(lanes)<2
                        if lanes:
                            s.lanes = lanes
                        self.retreat = (goal, direction, now)
                        s.xy = p
                        s.priority = None
                        s.samples.clear()
                        s.last_seen = None
                        self.log(f'{now:.3f} search retreat goal_m={goal.real:.3f},{goal.imag:.3f}')
                        self.retreat_step(now, dt, p, heading, points, valid and flat, height_up)
                        return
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
