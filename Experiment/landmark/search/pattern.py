"""Takeoff-relative forward/right metres. Timed, piecewise linear patrol."""
import math
import cmath

PATROL = (0j, .53+.42j, -.42+.56j, -.58-.32j, .34-.55j, .62+.05j,
          -.36-.26j, .08+.60j, .55-.31j, -.53-.58j, -.60+.28j, .32+.48j, 0j)
SWEEP = (0j, .56-.57j, .56+.57j, -.56+.57j, -.56-.57j, 0j)

def point(path, elapsed, duration):
    t = min(1.,max(0.,elapsed/duration))*(len(path)-1)
    i = min(int(t),len(path)-2)
    return path[i]+(path[i+1]-path[i])*(t-i)

def wrap(a):
    return math.atan2(math.sin(a),math.cos(a))

def bound(z):
    return max(abs(z.real),abs(z.imag))

def limit(z,step):
    return z*min(1,step/max(abs(z),1e-9))

class Search:
    def __init__(self):
        self.phase='patrol'
        self.start=None
        self.since=None
        self.samples=[]
        self.target=None
        self.xy=0j
        self.yaw=0.
        self.height=1.45
        self.last=None
        self.last_seen=None
        self.landed_on=None
        self.search_time=0.
        self.losses=0
        self.anchor=None

    def update(self,t,p,yaw,h,obs,*,path_clear,site_clear,below_clear):
        if self.start is None:
            self.start=self.since=t
        dt=t-self.last if self.last is not None else .05
        self.last=t
        if not 0<dt<=.45 or not all(map(math.isfinite,[p.real,p.imag,yaw,h])) or bound(p)>=1 or h>1.6:
            raise ValueError('invalid state or geofence')
        def enter(phase):
            self.phase,self.since=phase,t
            self.stable=None
        if not path_clear:
            enter('takeover')
        age=t-self.start
        if self.phase in ('search','recover'):
            self.search_time+=dt
        if self.phase=='patrol' and age>=60:
            enter('search')
        if self.phase in ('search','recover') and self.search_time>=30-1e-8:
            self.xy,self.yaw,self.height=p,yaw,h
            enter('settle')
        accepted=False
        if self.phase in ('search','recover','align','descend'):
            if obs is not None:
                stamp,delta,angle=obs
                # Faster control ticks may see the same camera sample. Hold
                # references without counting a lock, landing or descending.
                if (self.phase in ('align','descend') and stamp==self.last_seen
                        and 0<=t-stamp<.15 and t-self.since<=22):
                    if self.phase=='descend' and not below_clear:
                        enter('takeover')
                    return
                goal=p+delta*cmath.exp(1j*yaw)
                psi=wrap(yaw+angle)
                if (0<=t-stamp<.2 and bound(goal)<.90 and math.isfinite(psi)
                        and (self.last_seen is None or stamp>self.last_seen)):
                    if self.samples and (abs(goal-self.samples[-1][0])>.08 or
                            abs(wrap(psi-self.samples[-1][1]))>.14 or stamp-self.last_seen>.22):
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
            if self.phase in ('align','descend') and (not accepted or t-self.since>22):
                # A single miss cancels descent. Never land from the last observation.
                self.losses+=1
                self.anchor=self.target
                self.samples=[]
                self.xy=p
                self.height=min(1.5,h)
                self.yaw=yaw
                enter('recover')
        if self.phase=='patrol':
            self.xy=point(PATROL,age,60)
        elif self.phase=='search':
            self.xy=point(SWEEP,age-60,30)
        elif self.phase=='recover':
            if not below_clear:
                enter('takeover')
                return
            # Hold for six fresh observations, then probe around last known location.
            elapsed=t-self.since
            if elapsed>.6:
                radius=min(.15,.025*(elapsed-.6))
                candidate=self.anchor+radius*cmath.exp(1j*.9*(elapsed-.6))
                goal=complex(max(-.89,min(.89,candidate.real)),max(-.89,min(.89,candidate.imag)))
                self.xy+=limit(goal-self.xy,.10*dt)
        elif self.phase in ('align','descend'):
            fresh=t-self.last_seen<.18 and len(self.samples)==6
            if fresh:
                self.xy+=limit(self.target-self.xy,.18*dt)
                if abs(self.target-p)<.30:
                    self.yaw=wrap(self.yaw+max(-.45*dt,min(.45*dt,wrap(self.angle-self.yaw))))
            good=fresh and abs(p-self.target)<.045 and abs(wrap(yaw-self.angle))<.055
            if self.phase=='descend':
                if not below_clear:
                    enter('takeover')
                    return
                if good:
                    self.height=max(.60,self.height-.13*dt)
                good=good and abs(h-.60)<.05 and self.height<=.60
            self.stable=(self.stable or t) if good else None
            if self.stable and t-self.stable>=1:
                if self.phase=='align':
                    enter('descend')
                else:
                    self.landed_on='book'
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
