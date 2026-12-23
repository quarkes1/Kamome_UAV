"""Analytic surrounding wall returns and downward checkerboard camera for simulation."""
import math
from kmgr import Vertical


def sensors(z, az, x=0., y=0.):
    # Horizontal scanner, no floor returns.
    cloud = []
    for i in range(360):
        dx,dy = math.cos(math.radians(i)),math.sin(math.radians(i))
        # The analytic room has walls at ±4 m. Return rays in lidar axes.
        ranges = [(math.copysign(4.,v)-offset)/v for v,offset in ((dx,x),(dy,y)) if abs(v)>1e-6]
        depth = min(ranges)
        if depth > 0:
            cloud.append((-dx*depth,-dy*depth,0.))
    frame = bytes(220 if (math.floor((x+(u-8)*(z+.16)/16)*5) +
                          math.floor((y+(v-6)*(z+.16)/16)*5)) % 2 else 35
                  for v in range(12) for u in range(16))
    return cloud, az, z+.16, frame


def simulate(plan):
    if plan.landmark:
        raise ValueError('地标任务需要相机仿真，请使用地标搜索 SITL 场景')
    z = speed = az = 0.
    controller = Vertical(plan, 0)
    trace = ['lidar_init', 'takeoff']
    peak = 0.
    route = None
    if plan.route:
        from route import Route, wrap
        events = []
        chair = any(n=='orbit_front' for n,_ in plan.route)
        route = Route(plan, (0,0), 0, 0, events.append)
        xy = velocity = 0j
        yaw = 0.
    for i in range(1, 12001):
        t = i*.05
        cloud, imu, tof, frame = sensors(z, az)
        if controller.phase == 'land':
            ref = max(0., z-.18)
        else:
            ref = controller.step(t, z, tof-.16, imu, velocity_up=speed, lio_up=z)
            if route:
                points = chair_scan(xy,yaw,z) if chair else room_scan(xy,yaw)
                ref = route.update(t, controller, (xy.real,xy.imag),yaw,points,z,ref)
                x,y,angle = route.target
                velocity += .05*(6*(complex(x,y)-xy)-4*velocity)
                xy += .05*velocity
                yaw = wrap(yaw + .25*wrap(angle-yaw))
            if trace[-1] != controller.phase:
                trace.append(controller.phase)
        az = max(-1., min(1., 6*(ref-z)-3.8*speed))
        speed += az*.05
        z = max(0., z+speed*.05)
        peak = max(peak,z)
        if controller.phase == 'land' and z < .01 and abs(speed)<.05:
            trace.append('wait_for_lock')
            if route:
                trace = trace[:3] + [e.split()[2] for e in events if e.startswith('begin ')] + ['land','wait_for_lock']
            return dict(backend='model', **(dict(events=events, final_xy=[xy.real,xy.imag]) if route else {}), stages=trace, peak_m=round(peak,3),
                        duration_s=round(t+2,2), hold_s=plan.seconds,
                        lidar_points=len(cloud),camera_bytes=len(frame), armed=False, physical_output=False)
    raise RuntimeError('模拟任务未完成')


def room_scan(position, heading, blocked=False):
    """360 azimuth rays in the takeoff frame. Walls ±4m and optional test posts."""
    import numpy as np
    angles = np.arange(720)*math.pi/360
    dx, dy = np.cos(angles+heading), np.sin(angles+heading)
    x, y = position.real, position.imag
    with np.errstate(divide='ignore'):
        distance = np.minimum((np.copysign(4.,dx)-x)/dx, (np.copysign(4.,dy)-y)/dy)
    if blocked:
        for cx, cy in ((0.,-.78),(0.,1.45)):
            proj = (cx-x)*dx + (cy-y)*dy
            disc = proj**2 - (cx-x)**2 - (cy-y)**2 + .12**2
            hit = (disc >= 0) & (proj > 0)
            distance[hit] = np.minimum(distance[hit], proj[hit]-np.sqrt(disc[hit]))
    return np.array([-distance*np.cos(angles), distance*np.sin(angles), np.zeros_like(angles)])


def chair_scan(position, heading, height, scenario='normal'):
    """Ray intersections with room walls, chair back and optional obstructions."""
    import numpy as np
    scan = room_scan(position,heading)
    angle = np.arange(720)*math.pi/360
    dx,dy = np.cos(angle+heading),np.sin(angle+heading)
    x,y = position.real,position.imag
    depth = np.hypot(*scan[:2])
    levels = []
    for dz in (-.3,0.,.22,.55):
        distance = depth.copy()
        if .42 <= height+dz <= 1.04 and scenario!='missing':
            with np.errstate(divide='ignore',invalid='ignore'):
                chair = (1.-x)/dx
                hit = (chair > 0) & (abs(y+chair*dy)<.21)
            distance[hit] = np.minimum(distance[hit],chair[hit])
        if scenario == 'blocked':
            # Vertical post near the far side of the first quarter arc.
            rx,ry = 1.35-x, .94-y
            proj = rx*dx+ry*dy
            disc = proj**2-rx**2-ry**2+.12**2
            hit = (proj>0)&(disc>=0)
            distance[hit] = np.minimum(distance[hit],proj[hit]-np.sqrt(disc[hit]))
        levels.append(np.array([-distance*np.cos(angle),distance*np.sin(angle),np.full(720,dz)]))
    if scenario == 'ceiling':
        levels.append(np.array([[.16,.18,.20,.22],[0.]*4,[1.92-height]*4]))
    return np.concatenate(levels,axis=1)
