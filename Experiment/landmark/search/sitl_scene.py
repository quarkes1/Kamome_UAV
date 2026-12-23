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
