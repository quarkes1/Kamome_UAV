"""Isolated synthetic room on Jetson. Only stdin/stdout and simulated ROS topics."""
import sys
import json
import math
import os
import time
import struct
import subprocess
import numpy as np
import rclpy
from nav_msgs.msg import Odometry
from livox_ros_driver2.msg import CustomMsg
from sensor_msgs.msg import Imu
from rclpy.qos import qos_profile_sensor_data

if os.getenv('ROS_DOMAIN_ID')!='163' or os.getenv('ROS_AUTOMATIC_DISCOVERY_RANGE')!='LOCALHOST':
    sys.exit('simulation domain required')
rclpy.init()
node=rclpy.create_node('kamome_synthetic')
cloud=node.create_publisher(CustomMsg,'/livox/lidar',5)
imu=node.create_publisher(Imu,'/livox/imu',40)


def out(x):
    p=x.pose.pose.position
    q=x.pose.pose.orientation
    print(json.dumps([x.header.stamp.sec+x.header.stamp.nanosec*1e-9,
                      [p.x,p.y,p.z],[q.w,q.x,q.y,q.z]]),flush=True)


node.create_subscription(Odometry,'/Odometry',out,qos_profile_sensor_data)
n=7200
a=np.arange(n)*2.39996323
el=np.deg2rad(-6+np.arange(n)%43)
ray=np.array([np.cos(a)*np.cos(el),np.sin(a)*np.cos(el),np.sin(el)])
buf=np.zeros((n,20),dtype='u1')
buf[:,0:4].view('<u4')[:,0]=np.arange(n)*int(1e8/n)
buf[:,16:19]=[100,16,1]
last=None
first=None
proc=subprocess.Popen(['ros2','run','fast_lio','fastlio_mapping','--ros-args','--params-file',
                       'Experiment/EX3/mid360.yaml'],stdout=sys.stderr)
try:
    for line in sys.stdin:
        if proc.poll() is not None:
            sys.exit('mapping exited')
        t,x,y,z,ax,ay,az,gx,gy,gz,w,i,j,k=json.loads(line)
        sec=int(t)
        ns=int((t-sec)*1e9)
        sample=Imu()
        sample.header.stamp.sec=sec
        sample.header.stamp.nanosec=ns
        v=sample.linear_acceleration
        v.x,v.y,v.z=-ax/9.80665,-ay/9.80665,az/9.80665
        v=sample.angular_velocity
        v.x,v.y,v.z=-gx,-gy,gz
        imu.publish(sample)
        if last is None or t-last>=.095:
            last=t
            # Gazebo FLU vehicle, nominal rear-facing MID-360.
            rot=np.array([[1-2*(j*j+k*k),2*(i*j-w*k),2*(i*k+w*j)],
                          [2*(i*j+w*k),1-2*(i*i+k*k),2*(j*k-w*i)],
                          [2*(i*k-w*j),2*(j*k+w*i),1-2*(i*i+j*j)]])
            d=rot @ (ray*np.array([[-1],[-1],[1]]))
            org=np.array([[x],[y],[z+.36]])
            bounds=np.where(d>0,np.array([[4.],[5.],[3.5]]),np.array([[-4.],[-5.],[0.]]))
            dist=np.divide(bounds-org,d,out=np.full_like(d,np.inf),where=abs(d)>1e-8).min(axis=0)
            if first is None:
                first=t
            if os.getenv("KAMOME_MOVING")=="1" and t-first>5:
                # A moving vertical panel crossing the field of view in world coordinates.
                depth=np.divide(1.45-org[0],d[0],out=np.full(n,np.inf),where=abs(d[0])>1e-6)
                with np.errstate(invalid="ignore"):
                    dy=org[1]+depth*d[1]-1.8*math.sin(1.4*(t-first))
                    height=org[2]+depth*d[2]
                hit=(depth>0)&(depth<dist)&(abs(dy)<.55)&(height>0)&(height<2.1)
                dist[hit]=depth[hit]
            assert np.all((dist>0) & (dist<15))
            buf[:,4:16].view('<f4')[:]=(ray*dist).T
            # CDR Header, 4-byte frame-id including null, alignment, CustomMsg fields.
            header=struct.pack('<HH',256,0)+struct.pack('<iII4sQIB3xI',sec,ns,4,b'sim\0',int(t*1e9),n,0,n)
            cloud.publish(header+buf.tobytes())
        rclpy.spin_once(node,timeout_sec=0)
finally:
    proc.terminate()
    node.destroy_node()
    rclpy.shutdown()
