"""Run only on the existing isolated Gazebo/PX4 instance 4 (loopback)."""
import os
import math
import cmath
from route import Route, wrap
from virtual import room_scan, chair_scan
from klog import Recorder
import sys
import time
from pathlib import Path
from kmgr import Vertical, read_mission
from qr_cycle import COMMAND, QUERY, AUTHORIZE, REARM, GroundRestart
from virtual import sensors
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'config/rc-ground-interlock'))
import gazebo_check as g
from gz.msgs10.imu_pb2 import IMU
imu_sample=None
orientation=None
lio=None


def pose_update(msg):
    global orientation
    g.receive_pose(msg)
    for e in msg.pose:
        if e.name=='x500_4':
            q=e.orientation
            orientation=(q.w,q.x,q.y,q.z)
            return


def lio_step():
    if g.pose and orientation and imu_sample and time.monotonic()-min(g.pose[3],imu_sample[0])<.2:
        lio.send(g.link.mav,(g.pose[1],g.pose[0],-g.pose[2]),orientation,imu_sample[2])
    original_step()



def receive_imu(x):
    global imu_sample
    imu_sample=(time.monotonic(),x.linear_acceleration.z-9.80665,x)



def true_yaw():
    w,x,y,z = orientation
    return math.pi/2 - math.atan2(2*(w*z+x*y), 1-2*(y*y+z*z))


def qr_command(action):
    g.ack=None
    g.link.mav.command_long_send(*g.target,COMMAND,0,action,*([0.]*6))


def qr_ack():
    return g.ack.result if g.ack is not None and g.ack.command==COMMAND else None


def first_handover(plan):
    g.node.subscribe(IMU,'/world/default/model/x500_4/link/base_link/sensor/imu_sensor/imu',receive_imu)
    g.node.subscribe(g.Pose_V,'/world/default/dynamic_pose/info',pose_update)
    assert g.wait(30,lambda:g.pose is not None and g.mode() is not None)
    g.rc_enabled=True
    g.base_z=g.pose[2]
    g.link.mav.command_long_send(*g.target,g.m.MAV_CMD_SET_MESSAGE_INTERVAL,0,
                                  g.m.MAVLINK_MSG_ID_LOCAL_POSITION_NED,50000,0,0,0,0,0)
    assert g.wait(12,lambda:g.mode()==(False,2,0) and g.local is not None)
    g.link.mav.command_long_send(*g.target,g.m.MAV_CMD_SET_MESSAGE_INTERVAL,0,
                                  g.m.MAVLINK_MSG_ID_ATTITUDE,50000,0,0,0,0,0)
    g.wait(10)
    if lio:
        assert g.wait(15,lambda:lio.ev.accepted is not None), 'no valid FAST-LIO2 odometry'
        g.log(f'FAST-LIO2 samples={lio.ev.samples}, no ground-truth injection')
        g.wait(4)
    assert g.wait(10,lambda:g.mode()==(False,2,0)), 'manual altitude mode unavailable'
    if plan.qr_offset is not None:
        g.link.mav.srcSystem=252
        g.link.mav.srcComponent=191
        qr_command(QUERY)
        assert g.wait(3, lambda: qr_ack() is not None) and qr_ack()==0, 'QR firmware unavailable'
    g.set_switch(0,True)
    assert g.wait(6,lambda:g.mode()==(True,2,0))
    origin=g.local
    g.link.mav.command_long_send(*g.target,g.m.MAV_CMD_SET_MESSAGE_INTERVAL,0,
                                  g.m.MAVLINK_MSG_ID_EXTENDED_SYS_STATE,100000,0,0,0,0,0)
    g.goal="ground"
    g.wait(2.5)
    g.set_switch(3,True)
    assert g.wait(4,lambda:g.mode()==(True,6,0))
    g.landed_state=None
    assert g.wait(1,lambda:g.landed_state==1)
    until=time.monotonic()+4
    while time.monotonic()<until:
        g.step()
        assert g.landed_state==1 and g.mode()==(True,6,0) and abs(g.height())<.05
    g.log("zero velocity handover: 4s landed")
    origin=g.local
    return origin


def second_handover():
    restart=GroundRestart(time.monotonic())
    while True:
        g.step()
        armed,mode,_=g.mode()
        action=restart.update(time.monotonic(),allowed=g.landed_state==1,armed=armed,
                              offboard=mode==6,baseline_ready=True)
        assert action!='abort', 'automatic second takeoff interlock'
        if action in ('dwell','prime','request'):
            g.goal='ground'
        if action=='request':
            qr_command(REARM)
            g.log('automatic one-shot rearm requested')
        if action=='start':
            assert qr_ack()==0
            g.log('automatic second takeoff confirmed without changing RC')
            return g.local
        assert qr_ack() in (None,0)


def run_leg(plan, origin, field_origin, start_xy, heading0, field_yaw, *, leg=1):
    c=Vertical(plan,time.monotonic())
    phase=None
    next_log=0.
    peak=0.
    max_xy=0.
    camera_scene = None
    route_type = Route
    if plan.landmark:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Experiment/landmark/search'))
        from flat_route import FlatRoute
        from pattern import inside_search_area
        from sitl_scene import LandmarkScene
        route_type = FlatRoute
        if plan.qr_offset is not None:
            from sitl_scene import QRScene
            camera_scene=(QRScene(g.log) if leg==1 else LandmarkScene('sequence',g.log))
        else:
            camera_scene = LandmarkScene(os.getenv('KAMOME_LANDMARK_SITL', 'recovery'), g.log)
    route = route_type(plan, field_origin, field_yaw, c.start, g.log) if plan.route else None
    if route:
        route.xy=(complex(*origin[:2])-route.origin)/route.rotation
        route.yaw=wrap(g.yaw-field_yaw)
    if camera_scene:
        route.site_verified = plan.route[-1][1]
        if plan.qr_offset is not None and leg==1:
            route.marker_offset=complex(*plan.qr_offset)
    chair = any(n=='orbit_front' for n,_ in plan.route)
    blocked = os.getenv('EX5_POSTS') == '1'
    if route:
        g.log(f'heading PX4={g.yaw} truth={heading0}')
    lower_since = None
    max_height_error = 0.
    while c.phase!='land':
        g.step()
        now=time.monotonic()
        assert now-g.pose[3]<.25 and g.mode()==(True,6,0)
        if lio:
            assert lio.ev.accepted and now-lio.ev.accepted<.4, 'LIO stream lost'
        h=g.height()
        peak=max(peak,h)
        max_xy=max(max_xy, __import__('math').dist(start_xy,g.pose[:2]))
        assert max_xy < (route.radius_limit if route else .4), 'excessive horizontal drift'
        if lio and os.getenv('KAMOME_TEST_LOSS')=='1' and h>.55:
            g.step=original_step
            g.goal=None
            g.log('cut LIO and setpoints')
            assert g.wait(8,lambda:g.mode()[1]==4), 'land mode not observed'
            assert g.wait(28,lambda:not g.mode()[0]) and abs(g.height())<.15
            g.log('loss: landed and locked')
            return
        assert imu_sample and now-imu_sample[0]<.25, 'Gazebo IMU stale'
        cloud,az,tof,image=sensors(h,imu_sample[1],*g.pose[:2])
        if now-c.start>5 and c.h<.08 and c.phase=="takeoff":
            raise RuntimeError("no liftoff within five seconds")
        drift = 0.
        search = getattr(route, 'search', None)
        if camera_scene and camera_scene.scenario == 'height-drift' and search:
            drift = min(.42, .022*(now-search.start))
        local_up = origin[2]-g.local[2]-drift
        max_height_error = max(max_height_error, abs(local_up-(tof-.16)))
        ref=c.step(now,local_up,tof-.16,az,velocity_up=-g.local_vz,
                   lio_up=h)
        if route:
            p = (complex(*g.pose[:2])-complex(*start_xy))*cmath.exp(-1j*heading0)
            psi = wrap(true_yaw()-heading0)
            points = (chair_scan(p,psi,h,os.getenv('EX6_SCENE','normal')) if chair
                      else room_scan(p, psi, blocked))
            if os.getenv('EX6_SCENE')=='below' and route.index==2:
                if lower_since is None:
                    lower_since = now
                if now-lower_since < 3:
                    import numpy as np
                    patch = np.array([[.16,.18,.20,.22],[0.]*4,[.55-h]*4])
                    points = np.concatenate((points,patch),axis=1)
            if recorder:
                name = plan.route[route.index][0] if c.phase=='route' else c.phase
                if route.orbit and route.orbit.returning:
                    name = 'return'
                recorder.push(now,(p.real,p.imag,h),psi,points,name)
            if camera_scene:
                assert inside_search_area(p) and h < 1.6
                points = camera_scene.inputs(route, now, p, psi, h, points)
            ref = route.update(now,c,g.local[:2],g.yaw,points,c.h,ref)
            x,y,angle = route.target
            # Undo the injected local-frame offset at the simulator interface.
            g.goal=(x,y,origin[2]-ref-drift,angle)
            if camera_scene and camera_scene.phase(route, now) == 'takeover':
                assert camera_scene.scenario == 'takeover'
                assert c.phase == 'route' and abs(complex(x,y)-complex(*g.local[:2])) < .01
                assert g.wait(1) and g.mode() == (True,6,0)
                g.set_switch(3,False)
                g.goal = None
                assert g.wait(3,lambda:g.mode() == (True,2,0))
                g.log('manual takeover: SD low, setpoint stream stopped, PX4 Altitude confirmed')
                return
            g.log(f'trace {route.index} {p.real:.4f} {p.imag:.4f} {h:.3f} {math.degrees(psi):.2f} {c.h:.3f}')
        else:
            g.goal=(*origin[:2],origin[2]-ref)
        if now>next_log:
            g.log(f"z={h:.2f} control={c.h:.2f} local={origin[2]-g.local[2]:.2f} v={c.v:.2f} az={az:.2f}")
            next_log=now+.5
        if phase!=c.phase:
            phase=c.phase
            g.log(f'{phase} height={h} peak={peak} points={len(cloud)} camera={len(image)}')
    nan=float('nan')
    if plan.qr_offset is not None:
        assert route.search.landed_on=='book'
        if leg==1:
            qr_command(AUTHORIZE)
            assert g.wait(3,lambda:qr_ack() is not None) and qr_ack()==0, 'QR landing ticket denied'
    g.link.mav.command_long_send(*g.target,g.m.MAV_CMD_NAV_LAND,0,0,0,0,nan,nan,nan,0)
    g.goal=None
    def disarmed():
        if recorder and route:
            pos = (complex(*g.pose[:2])-complex(*start_xy))*cmath.exp(-1j*heading0)
            yaw = wrap(true_yaw()-heading0)
            z = g.height()
            scan = chair_scan(pos,yaw,z,os.getenv('EX6_SCENE','normal')) if chair else room_scan(pos,yaw,blocked)
            recorder.push(time.monotonic(),(pos.real,pos.imag,z),yaw,scan,'land')
        return not g.mode()[0]
    assert g.wait(25,disarmed) and abs(g.height())<.15
    assert g.wait(2,lambda:g.landed_state==1)
    if route:
        if camera_scene:
            if camera_scene.scenario == 'height-drift':
                assert max_height_error > .35 and route.search.landed_on == 'book'
                g.log(f'raw vertical discrepancy peaked at {max_height_error:.3f} m')
            position = (complex(*g.pose[:2])-complex(*start_xy))*cmath.exp(-1j*heading0)
            error = abs(position-camera_scene.target-route.marker_offset)
            yaw_error = abs(wrap(true_yaw()-heading0-camera_scene.yaw))
            g.log(f'final yaw error={math.degrees(yaw_error):.2f}')
        else:
            error = math.dist(start_xy,g.pose[:2])
        g.log(f'landed error={error:.4f}')
        assert error < .15
    g.log(f'lock height={g.height()} peak={peak} max_xy={max_xy:.3f} points={len(cloud)} camera={len(image)}')


def run(plan):
    origin=first_handover(plan)
    field_origin,start_xy=origin[:2],g.pose[:2]
    heading0,field_yaw=true_yaw(),g.yaw
    run_leg(plan,origin,field_origin,start_xy,heading0,field_yaw)
    if plan.qr_offset is not None:
        origin=second_handover()
        g.base_z=g.pose[2]
        run_leg(plan,origin,field_origin,start_xy,heading0,field_yaw,leg=2)
        qr_command(REARM)
        assert g.wait(3,lambda:qr_ack() is not None) and qr_ack()!=0 and not g.mode()[0]
        g.log('duplicate rearm denied after final touchdown')
        g.log('QR then T: both touchdowns and automatic rearm verified')


if __name__=='__main__':
    recorder = Recorder(os.environ['KAMOME_KLOG']) if os.getenv('KAMOME_KLOG') else None
    if os.getenv('KAMOME_LIO_SIM')=='1':
        from sim_link import Link
        lio=Link()
        g.vision_enabled=False
        original_step=g.step
        g.step=lio_step
    try:
        _, plan = read_mission(Path(sys.argv[1]))
        run(plan)
    finally:
        g.node.unsubscribe('/world/default/dynamic_pose/info')
        g.link.close()
        if recorder:
            recorder.close()
        if lio:
            lio.close()
