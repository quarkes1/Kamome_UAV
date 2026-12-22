"""Run only on the existing isolated Gazebo/PX4 instance 4 (loopback)."""
import os
import math
import cmath
from route import Route, wrap
import sys
import time
from pathlib import Path
from kmgr import Vertical, read_mission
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


def run(plan):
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
    c=Vertical(plan,time.monotonic())
    phase=None
    next_log=0.
    peak=0.
    max_xy=0.
    start_xy=g.pose[:2]
    route = Route(plan, origin[:2], g.yaw, c.start, g.log) if plan.route else None
    heading0 = true_yaw()
    if route:
        g.log(f'heading PX4={g.yaw} truth={heading0}')
    while c.phase!='land':
        g.step()
        now=time.monotonic()
        assert now-g.pose[3]<.25 and g.mode()==(True,6,0)
        if lio:
            assert lio.ev.accepted and now-lio.ev.accepted<.4, 'LIO stream lost'
        h=g.height()
        peak=max(peak,h)
        max_xy=max(max_xy, __import__('math').dist(start_xy,g.pose[:2]))
        assert max_xy < (1.8 if route else .4), 'excessive horizontal drift'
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
        ref=c.step(now,origin[2]-g.local[2],tof-.16,az,velocity_up=-g.local_vz)
        if route:
            p = (complex(*g.pose[:2])-complex(*start_xy))*cmath.exp(-1j*heading0)
            psi = wrap(true_yaw()-heading0)
            ref = route.update(now,c,g.local[:2],g.yaw,h,ref)
            x,y,angle = route.target
            g.goal=(x,y,origin[2]-ref,angle)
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
    g.link.mav.command_long_send(*g.target,g.m.MAV_CMD_NAV_LAND,0,0,0,0,nan,nan,nan,0)
    g.goal=None
    assert g.wait(25,lambda:not g.mode()[0]) and abs(g.height())<.15
    if route:
        g.log(f'landed error={math.dist(start_xy,g.pose[:2]):.4f}')
        assert math.dist(start_xy,g.pose[:2]) < .15
    g.log(f'lock height={g.height()} peak={peak} max_xy={max_xy:.3f} points={len(cloud)} camera={len(image)}')


if __name__=='__main__':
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
        if lio:
            lio.close()
