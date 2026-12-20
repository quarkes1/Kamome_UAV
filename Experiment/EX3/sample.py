"""Observe FAST-LIO output only. No MAVLink, motion commands or external pose injection."""
import math
import time
import sys
import json
import rclpy
from rclpy.qos import qos_profile_sensor_data
from nav_msgs.msg import Odometry

rclpy.init()
node = rclpy.create_node('kamome_ex3_observer')
records = []


def receive(m):
    p = m.pose.pose.position
    q = m.pose.pose.orientation
    stamp = m.header.stamp.sec*10**9+m.header.stamp.nanosec
    if records and stamp<=records[-1][1]:
        raise RuntimeError('odometry timestamps did not increase')
    if not all(map(math.isfinite, (p.x,p.y,p.z))) or not .98<math.hypot(q.w,q.x,q.y,q.z)<1.02:
        raise RuntimeError('invalid pose')
    records.append((time.monotonic(),stamp,(p.x,p.y,p.z)))


node.create_subscription(Odometry,'/Odometry',receive,qos_profile_sensor_data)
start=time.monotonic()
while time.monotonic()-start<25:
    rclpy.spin_once(node,timeout_sec=.2)
    if records and records[-1][0]-records[0][0]>=15:
        break
if len(records)<2 or records[-1][0]-records[0][0]<14:
    sys.exit('insufficient odometry')
t0,s0,p0=records[0]
end,s1,p1=records[-1]
print(json.dumps(dict(count=len(records),duration=end-t0,hz=(len(records)-1)/(end-t0),
                      max_gap_s=max(b[0]-a[0] for a,b in zip(records,records[1:])),
                      stamp_span_s=(s1-s0)/1e9,delta_m=math.dist(p0,p1),
                      max_xy_m=max(math.dist(p0[:2],p[:2]) for _,_,p in records))))
