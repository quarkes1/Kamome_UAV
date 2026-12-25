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


def run_leg(plan, origin, field_origin, start_xy, heading0, field_yaw, *, leg=1, cached_t=None):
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
            if leg==2:
                camera_scene.target, camera_scene.yaw = QRScene.t_position, QRScene.t_yaw
        else:
            camera_scene = LandmarkScene(os.getenv('KAMOME_LANDMARK_SITL', 'recovery'), g.log)
    route = route_type(plan, field_origin, field_yaw, c.start, g.log) if plan.route else None
    if route:
        route.xy=(complex(*origin[:2])-route.origin)/route.rotation
        route.yaw=wrap(g.yaw-field_yaw)
    if camera_scene:
        route.site_verified = plan.route[-1][1]
        route.priority = cached_t
        if camera_scene.scenario == 'retreat':
            route.lane_search = True
        if plan.qr_offset is not None and leg==1:
            route.marker_offset=complex(*plan.qr_offset)
    chair = any(n=='orbit_front' for n,_ in plan.route)
    blocked = os.getenv('EX5_POSTS') == '1'
    if route:
        g.log(f'heading PX4={g.yaw} truth={heading0}')
    lower_since = None
    priority_verified = False
    timeout_case = os.getenv("KAMOME_QR_TIMEOUT") == "1" and plan.qr_offset is not None
    exhausted_case = os.getenv("KAMOME_QR_EXHAUSTED") == "1" and plan.qr_offset is not None
    fail_search = timeout_case or exhausted_case
    dropout_case = os.getenv('KAMOME_VISION_DROP_AFTER_LOCK') == '1'
    suppressed_frames = 0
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
                locked_search = getattr(route,'search',None)
                if dropout_case and locked_search and locked_search.phase == 'align':
                    route.observation = None
                    route.observation_reason = 'stale_frame'
                    suppressed_frames += 1
                if fail_search:
                    route.observation = None
                search = getattr(route,'search',None)
                if (exhausted_case and search and search.phase=='search'
                        and now-search.start>4. and not route.retreat):
                    import numpy as np
                    delta=search.xy-p
                    if abs(delta)>.03:
                        search.lanes=(search.lanes[search.lane_index],complex(1.43,.53))
                        search.lane_index=0
                        direction=delta/abs(delta)*cmath.exp(-1j*psi)
                        rays=np.array([direction*distance*cmath.exp(1j*angle)
                                       for distance in (.76,-1.3) for angle in (-.02,0,.02)])
                        points=np.concatenate((points,np.array([-rays.real,rays.imag,np.zeros(6)])),axis=1)
            ref = route.update(now,c,g.local[:2],g.yaw,points,c.h,ref)
            search = getattr(route,'search',None)
            if cached_t is not None and search and search.priority is not None and not priority_verified:
                assert search.phase=='search' and abs(search.xy-cached_t)<abs(p-cached_t)
                priority_verified = True
                g.log(f'second leg travels toward cached T at height={h:.3f}')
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
    if dropout_case:
        assert suppressed_frames >= 3 and route.search.landed_on == 'book'
        g.log(f'verified locked approach and landing without {suppressed_frames} subsequent camera frames')
    if plan.qr_offset is not None:
        if fail_search:
            assert route.search.landed_on=='home'
            assert (route.search.search_time>=120.) == timeout_case
            g.log(f'QR search ended after {route.search.search_time:.3f}s; handoff at home')
        else:
            assert route.search.landed_on=='book'
        assert peak <= 1.10, f'one-metre search overshoot: {peak:.3f}'
        if leg==2:
            assert priority_verified and route.retreat is None
        if leg==1 and not fail_search:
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
            if camera_scene.scenario == 'retreat':
                assert camera_scene.retreat_verified and route.search.landed_on == 'book'
            if camera_scene.scenario == 'height-drift':
                assert max_height_error > .35 and route.search.landed_on == 'book'
                g.log(f'raw vertical discrepancy peaked at {max_height_error:.3f} m')
            position = (complex(*g.pose[:2])-complex(*start_xy))*cmath.exp(-1j*heading0)
            error = abs(position) if fail_search else abs(position-camera_scene.target-route.marker_offset)
            yaw_error = abs(wrap(true_yaw()-heading0-camera_scene.yaw))
            g.log(f'final yaw error={math.degrees(yaw_error):.2f}')
        else:
            error = math.dist(start_xy,g.pose[:2])
        g.log(f'landed error={error:.4f}')
        assert error < .15
    g.log(f'lock height={g.height()} peak={peak} max_xy={max_xy:.3f} points={len(cloud)} camera={len(image)}')
    if plan.qr_offset is not None and leg==1 and not fail_search:
        assert camera_scene.cached_t is not None and abs(camera_scene.cached_t-camera_scene.t_position)<.12
        if os.getenv('KAMOME_QR_YOLO_ONNX'):
            heights = camera_scene.yolo_lock_heights
            assert heights and min(heights)>.90 and h>.90
            g.log(f'YOLO proposals with QR corner verification at direct handoff, {len(heights)} frames')
        return camera_scene.cached_t


def run(plan):
    origin=first_handover(plan)
    field_origin,start_xy=origin[:2],g.pose[:2]
    heading0,field_yaw=true_yaw(),g.yaw
    cached_t=run_leg(plan,origin,field_origin,start_xy,heading0,field_yaw)
    if plan.qr_offset is not None:
        if any(os.getenv(k)=="1" for k in ("KAMOME_QR_TIMEOUT","KAMOME_QR_EXHAUSTED")):
            qr_command(REARM)
            assert g.wait(3,lambda:qr_ack() is not None) and qr_ack()!=0 and not g.mode()[0]
            g.log('timeout return landed and automatic rearm denied')
            return
        origin=second_handover()
        g.base_z=g.pose[2]
        run_leg(plan,origin,field_origin,start_xy,heading0,field_yaw,leg=2,cached_t=cached_t)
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
