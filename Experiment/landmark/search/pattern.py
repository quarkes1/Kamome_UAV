"""Takeoff-relative forward/right metres. Timed square search."""
import math
import cmath

SITE_HALF_LENGTH = 1.70
SITE_HALF_WIDTH = 1.20
SEARCH_SECONDS = 60
HANDOFF_HEIGHT = .80
CONFIRM_SECONDS = 1.5
HEIGHT_TOLERANCE = .05
# Leave margin between the commanded sweep and the site boundary.
SWEEP = (0j, 1.50-1.02j, 1.50+1.02j, -1.50+1.02j, -1.50-1.02j, 0j)

def point(path, elapsed, duration):
    t = min(1.,max(0.,elapsed/duration))*(len(path)-1)
    i = min(int(t),len(path)-2)
    return path[i]+(path[i+1]-path[i])*(t-i)

def wrap(a):
    return math.atan2(math.sin(a),math.cos(a))

def inside_search_area(z):
    return abs(z.real)<SITE_HALF_LENGTH and abs(z.imag)<SITE_HALF_WIDTH

def limit(z,step):
    return z*min(1,step/max(abs(z),1e-9))

class Search:
    def __init__(self, start=0j):
        self.phase='search'
        self.start=None
        self.since=None
        self.samples=[]
        self.target=None
        self.xy=start
        self.yaw=0.
        self.sweep=(start, *SWEEP[1:])
        self.height=1.45
        self.last=None
        self.last_seen=None
        self.landed_on=None
        self.search_time=0.
        self.losses=0
        self.anchor=None
        self.probe_since=None
        self.observation_result=None
        self.confirming_handoff=None

    def update(self,t,p,yaw,h,obs,*,path_clear,site_clear,below_clear,camera_stale=False):
        if self.start is None:
            self.start=self.since=t
            self.height=h
        dt=t-self.last if self.last is not None else .05
        self.last=t
        if not 0<dt<=.45 or not all(map(math.isfinite,[p.real,p.imag,yaw,h])) or not inside_search_area(p) or h>1.6:
            raise ValueError('invalid state or geofence')
        def enter(phase):
            self.phase,self.since=phase,t
            self.stable=None
        if not path_clear:
            enter('takeover')
        age=t-self.start
        if self.phase in ('search','recover'):
            self.search_time+=dt
        if self.phase in ('search','recover') and self.search_time>=SEARCH_SECONDS-1e-8:
            self.xy,self.yaw,self.height=p,yaw,h
            enter('settle')
        accepted=False
        self.observation_result=None
        if (self.phase == 'align' and obs is None and camera_stale
                and self.last_seen is not None and 0 <= t-self.last_seen < .25
                and t-self.since <= 22 and below_clear):
            self.stable=None
            self.observation_result='stale_hold'
            return
        if self.phase in ('search','recover','align'):
            if obs is None:
                self.observation_result='no_observation'
            else:
                stamp,delta,angle=obs
                # Faster control ticks may see the same camera sample. Hold
                # references without counting a lock, landing or descending.
                if (self.phase == 'align' and stamp==self.last_seen
                        and 0<=t-stamp<.15 and t-self.since<=22):
                    return
                goal=p+delta*cmath.exp(1j*yaw)
                psi=wrap(yaw+angle)
                if not 0<=t-stamp<.2:
                    self.observation_result='sample_age'
                elif not inside_search_area(goal):
                    self.observation_result='target_bounds'
                elif not math.isfinite(psi):
                    self.observation_result='heading_invalid'
                elif self.last_seen is not None and not stamp>self.last_seen:
                    self.observation_result='not_new'
                else:
                    if self.samples and (abs(goal-self.samples[-1][0])>.08 or
                            abs(wrap(psi-self.samples[-1][1]))>.14 or stamp-self.last_seen>.22):
                        self.observation_result='sequence_reset'
                        self.samples=[]
                    if self.target is None or (abs(goal-self.target)<.12 and abs(wrap(psi-self.angle))<.18):
                        accepted=True
                        self.last_seen=stamp
                        self.samples=(self.samples+[(goal,psi)])[-6:]
                        if len(self.samples)==6:
                            self.target=sum(z for z,_ in self.samples)/6
                            self.angle=cmath.phase(sum(cmath.exp(1j*a) for _,a in self.samples))
                            if self.phase in ('search','recover'):
                                enter('align')
                    else:
                        self.observation_result=(f'target_gate dxy_m={abs(goal-self.target):.5f} '
                                                 f'dyaw_rad={abs(wrap(psi-self.angle)):.5f}')
            if self.phase=='align' and (not accepted or t-self.since>22):
                # A single miss cancels descent. Never land from the last observation.
                if t-self.since>22:
                    self.observation_result='phase_timeout'
                self.losses+=1
                self.anchor=self.target
                self.probe_since=None
                self.samples=[]
                self.xy=p
                self.height=min(1.5,h)
                self.yaw=yaw
                enter('recover')
        if self.phase=='search':
            self.xy+=limit(point(self.sweep,age,SEARCH_SECONDS)-self.xy,.25*dt)
        elif self.phase=='recover':
            if not below_clear:
                enter('takeover')
                return
            # Revisit the last confirmed target at the held altitude, then
            # scan nearby. Only fresh observations can authorize descent.
            if self.probe_since is None and abs(p-self.anchor)<.08:
                self.probe_since=t
            candidate=self.anchor
            if self.probe_since is not None:
                elapsed=max(0.,t-self.probe_since-.6)
                radius=min(.15,.025*elapsed)
                candidate+=radius*cmath.exp(1j*.9*elapsed)
            forward_limit=SITE_HALF_LENGTH-.01
            right_limit=SITE_HALF_WIDTH-.01
            goal=complex(max(-forward_limit,min(forward_limit,candidate.real)),
                         max(-right_limit,min(right_limit,candidate.imag)))
            self.xy+=limit(goal-self.xy,.10*dt)
        elif self.phase=='descend':
            if not below_clear or t-self.since>22:
                enter('takeover')
                return
            self.height=max(HANDOFF_HEIGHT,self.height-.13*dt)
            if self.height<=HANDOFF_HEIGHT and abs(h-HANDOFF_HEIGHT)<HEIGHT_TOLERANCE:
                self.samples.clear()
                enter('align')
        elif self.phase=='align':
            fresh=t-self.last_seen<.18 and len(self.samples)==6
            if fresh:
                self.xy+=limit(self.target-self.xy,.18*dt)
                if abs(self.target-p)<.30:
                    self.yaw=wrap(self.yaw+max(-.45*dt,min(.45*dt,wrap(self.angle-self.yaw))))
            at_handoff=abs(h-HANDOFF_HEIGHT)<HEIGHT_TOLERANCE
            if at_handoff != self.confirming_handoff:
                self.stable=None
                self.confirming_handoff=at_handoff
            ready=fresh and abs(p-self.target)<.045 and (at_handoff or h>=HANDOFF_HEIGHT+HEIGHT_TOLERANCE)
            self.stable=(t if self.stable is None else self.stable) if ready and below_clear else None
            if self.stable is not None and t-self.stable>=CONFIRM_SECONDS:
                if at_handoff:
                    self.landed_on='book'
                    enter('land')
                else:
                    self.height=h
                    enter('descend')
        elif self.phase=='settle':
            if not site_clear or not below_clear or t-self.since>5:
                enter('takeover')
                return
            good=(abs(p-self.xy)<.05 and abs(h-self.height)<.05
                  and abs(wrap(yaw-self.yaw))<.055)
            self.stable=(self.stable or t) if good else None
            if self.stable and t-self.stable>=1:
                self.landed_on='in_place'
                enter('land')
