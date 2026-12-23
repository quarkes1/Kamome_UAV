"""Read-only ground survey on Jetson. Requires independent LIO, idle PX4 serial."""
from collections import Counter
from pathlib import Path
import glob
import math
import os
import struct
import subprocess
import time
import numpy as np

os.environ['MAVLINK20']='1'
from pymavlink import mavutil
import rclpy
from nav_msgs.msg import Odometry
from livox_ros_driver2.msg import CustomMsg
from rclpy.qos import qos_profile_sensor_data as qos
from cloud import unpack
from obstacle_map import Memory
from sphere import Mount
from ground_fit import StaticGround
from flight_guard import FlightGuard
from kmgr import read_mission


def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--sensors-only', action='store_true', help='read-only bench data, never flight acceptance')
    survey=parser.parse_args().sensors_only
    ports=glob.glob('/dev/serial/by-id/*NxtPX4*')
    if len(ports)!=1 or subprocess.run(['fuser','-s',ports[0]]).returncode!=1:
        raise SystemExit('需要独占且空闲的飞控串口')
    link=mavutil.mavlink_connection(ports[0],baud=115200)
    link.port.exclusive=True
    rclpy.init()
    n=rclpy.create_node('ex5_ground_survey')
    mem=Memory()
    fit=StaticGround(Mount(0,0,None,.30))
    guard=FlightGuard(read_mission(Path(__file__).with_name('cross-08.kmgr'))[1])
    scans={}; state={}; rows=[]; veto=Counter(); skipped=Counter()
    def scan(raw):
        sec,ns=struct.unpack_from('<iI',raw,4)
        scans[sec+ns*1e-9]=unpack(raw).copy()
        if len(scans)>8:
            del scans[min(scans)]
    def odom(msg):
        stamp=msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9
        if not scans or msg.header.frame_id!='camera_init' or msg.child_frame_id!='body':
            skipped['no scan or frame']+=1
            return
        k=min(scans,key=lambda s:abs(stamp-s))
        if abs(k-stamp)>.13 or (mem.last is not None and k<=mem.last):
            skipped['stamp']+=1
            return
        now=time.monotonic()
        for kind,limit in [('HEARTBEAT',1.6),('EXTENDED_SYS_STATE',.8),('RC_CHANNELS',.28),
                           ('ATTITUDE',.3),('DISTANCE_SENSOR',.45),('LOCAL_POSITION_NED',.35)]:
            if survey and kind=='RC_CHANNELS':
                continue
            if kind not in state or now-state[kind][0]>=limit:
                skipped[kind]+=1
                fit.reset()
                return
        rc=state.get('RC_CHANNELS',(None,None))[1]
        att=state['ATTITUDE'][1]
        pos=state['LOCAL_POSITION_NED'][1]
        if (state['HEARTBEAT'][1].base_mode & 128 or state['EXTENDED_SYS_STATE'][1].landed_state!=1
                or (rc is not None and not all(800<v<1100 for v in (rc.chan3_raw,rc.chan5_raw,rc.chan8_raw)))):
            raise RuntimeError('地面状态改变，停止采集')
        if math.hypot(pos.vx,pos.vy,pos.vz)>=.08 or math.hypot(att.rollspeed,att.pitchspeed,att.yawspeed)>=.08:
            skipped['motion']+=1
            fit.reset()
            return
        tof=state['DISTANCE_SENSOR'][1].current_distance*.01*math.cos(att.roll)*math.cos(att.pitch)
        p=msg.pose.pose.position;q=msg.pose.pose.orientation
        mem.observe(k,scans.pop(k),(p.x,p.y,p.z,q.w,q.x,q.y,q.z))
        if mem.fault:
            raise RuntimeError(mem.fault)
        origin=mem.pose[0]-mem.anchor
        mount=fit.observe(k,mem.scan,mem.pose[1],tof,origin)
        problem=guard.evaluate(mem,mount)
        if not problem:
            problem=mem.check(mount,0.) if mount else '地面未确认'
        veto[problem]+=1
        rows.append((tof,fit.fit,mount is not None,1000*(time.monotonic()-now)))
    n.create_subscription(CustomMsg,'/livox/lidar',scan,qos,raw=True)
    n.create_subscription(Odometry,'/Odometry',odom,qos)
    try:
        start=time.monotonic()
        while len(rows)<120 and time.monotonic()-start<24:
            for _ in range(80):
                msg=link.recv_match(blocking=False)
                if msg is None:
                    break
                kind=msg.get_type()
                if (msg.get_srcSystem(),msg.get_srcComponent())!=(1,1):
                    continue
                if kind=='DISTANCE_SENSOR' and msg.orientation!=25:
                    continue
                state[kind]=(time.monotonic(),msg)
            rclpy.spin_once(n,timeout_sec=.003)
    finally:
        link.close()
        n.destroy_node()
        rclpy.shutdown()
    print('sensor-only, RC not certified' if survey else 'disarmed with RC', 'RC received', 'RC_CHANNELS' in state)
    print('skipped',skipped)
    if not rows:
        raise RuntimeError('无有效静止采样')
    fits=[r[1] for r in rows if r[1] is not None]
    print('frames',len(rows),'fits',len(fits),'accepted',sum(r[2] for r in rows),'cells',len(mem.ids))
    print('ToF m min/median/max',np.percentile([r[0] for r in rows],[0,50,100]))
    if fits:
        print('height, sectors, RMS, inlier fraction (min/median/max)',np.percentile(fits,[0,50,100],axis=0))
    print('pipeline ms p50/p95/max',np.percentile([r[3] for r in rows],[50,95,100]))
    print('last',fit.reason,'checks',veto.most_common(5))


if __name__=='__main__':
    main()
