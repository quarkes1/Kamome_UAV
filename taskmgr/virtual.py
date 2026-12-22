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
    z = speed = az = 0.
    controller = Vertical(plan, 0)
    trace = ['lidar_init', 'takeoff']
    peak = 0.
    route = None
    if plan.route:
        from route import Route, wrap
        events = []
        route = Route(plan, (0,0), 0, 0, events.append)
        xy = velocity = 0j
        yaw = 0.
    for i in range(1, 12001):
        t = i*.05
        cloud, imu, tof, frame = sensors(z, az)
        if controller.phase == 'land':
            ref = max(0., z-.18)
        else:
            ref = controller.step(t, z, tof-.16, imu, velocity_up=speed)
            if route:
                ref = route.update(t, controller, (xy.real,xy.imag),yaw,z,ref)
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
                trace = trace[:3] + [name for name,_ in plan.route] + ['land','wait_for_lock']
            return dict(backend='model', **(dict(events=events, final_xy=[xy.real,xy.imag]) if route else {}), stages=trace, peak_m=round(peak,3),
                        duration_s=round(t+2,2), hold_s=plan.seconds,
                        lidar_points=len(cloud),camera_bytes=len(frame), armed=False, physical_output=False)
    raise RuntimeError('模拟任务未完成')
