"""Takeoff-relative forward/right metres. Timed square search."""
import math
import cmath

SITE_HALF_LENGTH = 1.70
SITE_HALF_WIDTH = 1.20
SEARCH_SECONDS = 60
# Leave margin between the commanded sweep and the site boundary.
SWEEP = (0j, 1.50-1.02j, 1.50+1.02j, -1.50+1.02j, -1.50-1.02j, 0j)

# At 1 m the down-facing image spans roughly 1.05 m forward by 1.86 m right.
# Traverse the long axis on two overlapping lanes with margin at the ends.
LANES = (1.43-.53j, -1.43-.53j, -1.43+.53j, 1.43+.53j)


def lane_path(start):
    if abs(start)<.08:
        return LANES
    candidates = (tuple(complex(p.real*f,p.imag*r) for p in LANES)
                  for f in (1,-1) for r in (1,-1))
    return min(candidates,key=lambda path:abs(path[0]-start))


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
        self.locked_target=None
        self.xy=start
        self.yaw=0.
        self.priority=None
        self.search_limit=SEARCH_SECONDS
        self.return_on_timeout=False
        self.lanes=None
        self.lane_index=0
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

    def update(self,t,p,yaw,h,obs,*,path_clear,site_clear,below_clear,camera_stale=False):
        if self.phase == 'land':
            return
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
        if self.phase in ('search','recover','align'):
            self.search_time+=dt
        if self.phase in ('search','recover','align') and self.search_time>=self.search_limit-1e-8:
            self.xy,self.yaw,self.height=p,yaw,h
            enter('return_home' if self.return_on_timeout else 'settle')
        self.observation_result=None
        if self.phase in ('search','recover','align'):
            if obs is None:
                self.observation_result = ('stale_using_lock' if self.phase=='align' and camera_stale
                                           else 'using_lock' if self.phase=='align' else 'no_observation')
            else:
                stamp,delta,angle=obs
                goal=p+delta*cmath.exp(1j*yaw)
                psi=wrap(yaw+angle)
                if not 0<=t-stamp<.2:
                    self.observation_result='sample_age'
                elif not inside_search_area(goal):
                    self.observation_result='target_bounds'
                elif not math.isfinite(psi):
                    self.observation_result='heading_invalid'
                elif self.last_seen is not None and stamp<=self.last_seen:
                    self.observation_result='not_new'
                elif self.target is not None and (abs(goal-self.target)>=.12 or abs(wrap(psi-self.angle))>=.18):
                    self.observation_result=(f'target_gate dxy_m={abs(goal-self.target):.5f} '
                                             f'dyaw_rad={abs(wrap(psi-self.angle)):.5f}')
                else:
                    if self.samples and (abs(goal-self.samples[-1][0])>.08 or
                            abs(wrap(psi-self.samples[-1][1]))>.14 or stamp-self.last_seen>.22):
                        self.observation_result='sequence_reset'
                        self.samples=[]
                    self.last_seen=stamp
                    self.samples=(self.samples+[(goal,psi)])[-6:]
                    if len(self.samples)==6:
                        center=sum(z for z,_ in self.samples)/6
                        heading=cmath.phase(sum(cmath.exp(1j*a) for _,a in self.samples))
                        if self.phase in ('search','recover'):
                            self.locked_target=self.target=center
                            self.angle=heading
                            enter('align')
                        elif self.locked_target is not None and abs(center-self.locked_target)<=.08:
                            self.target,self.angle=center,heading
            if self.phase=='align' and t-self.since>22:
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
            if self.priority is not None and (abs(p-self.priority)<.18 or age>=20.):
                self.priority=None
                self.start=t
                self.sweep=(self.xy,*SWEEP[1:])
                age=0.
            if self.priority is not None:
                waypoint=self.priority
            elif self.lanes is not None:
                waypoint=self.lanes[self.lane_index]
                if abs(p-waypoint)<.08:
                    self.lane_index=(self.lane_index+1)%len(self.lanes)
                    waypoint=self.lanes[self.lane_index]
            else:
                waypoint=point(self.sweep,age,SEARCH_SECONDS)
            self.xy+=limit(waypoint-self.xy,.25*dt)
        elif self.phase=='recover':
            if not below_clear:
                enter('takeover')
                return
            # Revisit the last confirmed target at the held altitude, then
            # scan nearby if the locked approach itself timed out.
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
        elif self.phase=='align':
            self.xy+=limit(self.target-self.xy,.18*dt)
            if abs(self.target-p)<.30:
                self.yaw=wrap(self.yaw+max(-.45*dt,min(.45*dt,wrap(self.angle-self.yaw))))
            if below_clear and abs(p-self.target)<.045:
                self.landed_on='book'
                enter('land')
        elif self.phase=='return_home':
            if t-self.since>20:
                enter('takeover')
                return
            self.xy+=limit(-self.xy,.20*dt)
            good=below_clear and abs(p)<.05 and abs(h-self.height)<.05
            self.stable=(self.stable or t) if good else None
            if self.stable and t-self.stable>=1.:
                self.landed_on='home'
                enter('land')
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
