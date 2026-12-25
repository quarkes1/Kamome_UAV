"""Synthetic camera and obstruction for the real landmark route in SITL."""
import cmath
import math

from marker import detect
from scene import render


class LandmarkScene:
    def __init__(self, scenario, log):
        self.scenario = scenario
        self.log = log
        self.target = -.84+.37j
        self.yaw = math.radians(-117)
        self.occluded_until = 0.
        self.visible = False
        self.previous = None
        self.retreat_start = None
        self.retreat_verified = False
        assert detect(render(self.target, self.yaw, 0.), 0.) is None

    def inputs(self, route, now, position, yaw, height, points):
        route.cloud_stamp = now
        search = getattr(route, 'search', None)
        if (search and search.phase == 'align' and not self.occluded_until
                and self.scenario in ('recovery', 'in-place')):
            self.occluded_until = math.inf if self.scenario == 'in-place' else now+2.
            self.log('simulated camera occlusion')
        hit = detect(render((self.target-position)*cmath.exp(-1j*yaw), self.yaw-yaw, height), height)
        hit = hit if now >= self.occluded_until else None
        if self.visible != bool(hit):
            self.visible = bool(hit)
            self.log(f'camera visible={self.visible}')
        route.observation = (now, *hit) if hit else None
        if self.scenario == 'takeover' and search and now-search.start > 5:
            points = points * (.65 / (points[0]**2 + points[1]**2)**.5)
        if (self.scenario == 'retreat' and search and search.phase == 'search'
                and now-search.start > 5 and not self.retreat_verified):
            import numpy as np
            delta = search.xy-position
            if route.retreat:
                direction = -route.retreat[1]*cmath.exp(-1j*yaw)
            elif abs(delta) > .03:
                direction = delta/abs(delta)*cmath.exp(-1j*yaw)
            else:
                return points
            rays = np.array([direction*distance*cmath.exp(1j*angle)
                             for distance in (.76,-1.3) for angle in (-.02,0,.02)])
            points = np.concatenate((points,np.array([-rays.real,rays.imag,np.zeros(6)])),axis=1)
            if self.retreat_start is None:
                self.retreat_start = position
                self.blocked_waypoint = search.lanes[search.lane_index]
            self.retreat_position = position
        return points

    def phase(self, route, now):
        search = getattr(route, 'search', None)
        if self.scenario == 'retreat' and self.retreat_start is not None:
            if not self.retreat_verified and not route.retreat and search.phase == 'search':
                assert abs(self.retreat_position-self.retreat_start) > .25
                assert self.blocked_waypoint not in search.lanes
                self.retreat_verified = True
                self.log('verified physical retreat and search resumed')
            if search.phase == 'land':
                assert self.retreat_verified
        if search and search.phase != self.previous:
            self.previous = search.phase
            self.log(f'search {search.phase} elapsed={now-search.start:.3f} '
                     f'result={search.landed_on} active_s={search.search_time:.3f}')
            if search.phase == 'settle':
                self.target, self.yaw = search.xy, search.yaw
                self.log(f'fallback hold at {self.target.real:.3f},{self.target.imag:.3f}')
        return self.previous


class QRScene:
    """Render a QR on the floor at a fixed world position."""
    scenario = 'qr'
    target = .89-.68j
    t_position = .44-.34j
    t_yaw = 0.
    yaw = 0.

    def __init__(self, log):
        import cv2 as cv
        from qr_marker import QRMarker
        self.log = log
        self.marker = QRMarker()
        self.code = cv.QRCodeEncoder_create().encode('KAMOME-SITL-QR')
        self.previous = None
        self.t_samples = ()
        self.cached_t = None
        self.yolo_lock_heights = []

    def inputs(self, route, now, position, yaw, height, points):
        import cv2 as cv
        import numpy as np
        route.cloud_stamp=now
        delta=(self.target-position)*cmath.exp(-1j*yaw)
        scale=584/(height+.1326)
        u=479.5+(delta.imag-.0024)*scale
        v=269.5-(delta.real-.0808)*scale
        width=.26*scale
        height_px=width
        if 0<u-width<960-width and 0<v-height_px<540-height_px:
            src=np.float32([[0,0],[self.code.shape[1]-1,0],
                            [self.code.shape[1]-1,self.code.shape[0]-1],[0,self.code.shape[0]-1]])
            half=width/2
            centre=np.array([u,v])
            theta=-yaw
            r=np.array([[math.cos(theta),-math.sin(theta)],[math.sin(theta),math.cos(theta)]])
            corners=np.array([[-half,-half],[half,-half],[half,half],[-half,half]])@r.T+centre
            matrix=cv.getPerspectiveTransform(src,corners.astype(np.float32))
            native_matrix = np.diag([2.,2.,1.]) @ matrix
            rendered=cv.warpPerspective(self.code,native_matrix,(1920,1080),
                                       flags=cv.INTER_NEAREST,borderValue=140)
            native=np.repeat(rendered[:,:,None],3,axis=2)
            outline=np.int32(2*(centre+(corners-centre)*1.15))
            cv.polylines(native,[outline],True,(30,180,30),12)
        else:
            native=np.full((1080,1920,3),140,dtype=np.uint8)
        from qr_cycle import remember_t
        t_frame = render((self.t_position-position)*cmath.exp(-1j*yaw), self.t_yaw-yaw, height)
        mask = np.any(t_frame!=160,axis=2)
        native_mask = cv.resize(mask.astype(np.uint8),(1920,1080),interpolation=cv.INTER_NEAREST).astype(bool)
        native[native_mask] = cv.resize(t_frame,(1920,1080),interpolation=cv.INTER_NEAREST)[native_mask]
        frame=cv.resize(native,(960,540),interpolation=cv.INTER_AREA)
        t_hit = detect(frame,height)
        t_position = position+t_hit[0]*cmath.exp(1j*yaw) if t_hit else None
        self.t_samples = remember_t(self.t_samples, now, t_position)
        if len(self.t_samples)==6:
            if self.cached_t is None:
                self.log('first leg observed and cached T')
            self.cached_t = sum(p for _,p in self.t_samples)/6
        if self.marker.proposal_enabled:
            regions = self.marker.proposal(frame)
            hit = self.marker.detect_display(native,frame,height,regions=regions)
            if hit:
                self.yolo_lock_heights.append(height)
        else:
            hit=self.marker.detect_display(native,frame,height)
        route.observation=(now,*hit) if hit else None
        return points

    def phase(self, route, now):
        search=getattr(route,'search',None)
        if search and search.phase!=self.previous:
            self.previous=search.phase
            self.log(f'QR search {search.phase} elapsed={now-search.start:.3f} result={search.landed_on}')
        return self.previous
