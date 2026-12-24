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
        assert detect(render(self.target, self.yaw, 0.), 0.) is None

    def inputs(self, route, now, position, yaw, height, points):
        route.cloud_stamp = now
        search = getattr(route, 'search', None)
        if search and search.phase == 'descend' and not self.occluded_until and height < 1.12:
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
        return points

    def phase(self, route, now):
        search = getattr(route, 'search', None)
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
    yaw = 0.

    def __init__(self, log):
        import cv2 as cv
        from qr_marker import QRMarker
        self.log = log
        self.marker = QRMarker()
        self.code = cv.QRCodeEncoder_create().encode('KAMOME-SITL-QR')
        self.previous = None

    def inputs(self, route, now, position, yaw, height, points):
        import cv2 as cv
        import numpy as np
        route.cloud_stamp=now
        frame=np.full((540,960,3),140,dtype=np.uint8)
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
            rendered=cv.warpPerspective(self.code,matrix,(960,540),
                                       flags=cv.INTER_NEAREST,borderValue=140)
            frame[:]=rendered[:,:,None]
        hit=self.marker(frame,height)
        route.observation=(now,*hit) if hit else None
        return points

    def phase(self, route, now):
        search=getattr(route,'search',None)
        if search and search.phase!=self.previous:
            self.previous=search.phase
            self.log(f'QR search {search.phase} elapsed={now-search.start:.3f} result={search.landed_on}')
        return self.previous
