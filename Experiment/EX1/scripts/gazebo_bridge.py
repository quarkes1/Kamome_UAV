#!/usr/bin/env python3
"""Bridge hardware MAVLink to Gazebo; phase A mirrors only real IMU attitude."""
import csv
import struct
import math
import os
import select
import socket
import sys
import time

from gz.transport13 import Node
from gz.msgs10.actuators_pb2 import Actuators
from gz.msgs10.boolean_pb2 import Boolean
from gz.msgs10.fluid_pressure_pb2 import FluidPressure
from gz.msgs10.imu_pb2 import IMU
from gz.msgs10.magnetometer_pb2 import Magnetometer
from gz.msgs10.navsat_pb2 import NavSat
from gz.msgs10.pose_pb2 import Pose
from gz.msgs10.pose_v_pb2 import Pose_V

os.environ['MAVLINK20']='1'
from pymavlink import mavutil
m=mavutil.mavlink

mode, host_ip, jetson_ip = sys.argv[1:4]
jetson=(jetson_ip,14621)
udp=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
udp.bind((host_ip,14610))
ground=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
ground.bind(('127.0.0.1',14611))
qgc=('127.0.0.1',14550)

class Sender:
    def write(self, data):
        udp.sendto(data,jetson)

tx=m.MAVLink(Sender(),srcSystem=253,srcComponent=m.MAV_COMP_ID_MISSIONPLANNER)
parser=m.MAVLink(None)
parser.robust_parsing=True
node=Node()
latest={}
start=time.monotonic()
prefix='/world/ex1/model/ex1_x500/link/base_link/sensor/'
motor=node.advertise('/ex1_x500/command/motor_speed',Actuators)
track_name='ex1_x500'

def remember(k):
    def save(msg):
        latest[k]=(time.monotonic(),msg)
    return save

def remember_pose(msg):
    for pose in msg.pose:
        if pose.name == track_name:
            latest['pose']=(time.monotonic(),pose)
            break

node.subscribe(Pose_V,'/world/ex1/pose/info',remember_pose)
if mode=='hitl':
    node.subscribe(IMU,prefix+'imu_sensor/imu',remember('imu'))
    node.subscribe(Magnetometer,prefix+'magnetometer_sensor/magnetometer',remember('mag'))
    node.subscribe(FluidPressure,prefix+'air_pressure_sensor/air_pressure',remember('baro'))
    node.subscribe(NavSat,prefix+'navsat_sensor/navsat',remember('gps'))

def multiply(a,b):
    w,x,y,z=a
    v,i,j,k=b
    return (w*v-x*i-y*j-z*k,w*i+x*v+y*k-z*j,w*j-x*k+y*v+z*i,w*k+x*j-y*i+z*v)

def conjugate(q):
    w,x,y,z=q
    return w,-x,-y,-z

def normalized(q):
    length=math.sqrt(sum(v*v for v in q))
    return tuple(v/length for v in q)

def mirror(q,baseline):
    r=normalized(multiply(conjugate(baseline),q))
    req=Pose(name=track_name)
    req.position.z=.65
    req.orientation.w,req.orientation.x,req.orientation.y,req.orientation.z=r[0],r[1],-r[2],-r[3]
    status,result=node.request('/world/ex1/set_pose',req,Pose,Boolean,100)
    return bool(status and result.data)

def sensor_packet():
    imu=latest.get('imu')
    mag=latest.get('mag')
    now=time.monotonic()
    if imu is None or mag is None or now-min(imu[0],mag[0])>.25:
        return False
    _, imu=imu
    av,lv=imu.angular_velocity,imu.linear_acceleration
    pose=latest.get('pose')
    # Harmonic reports gauss with a left-handed axis convention, as in PX4 GZBridge.
    field=mag[1].field_tesla
    baro=latest.get('baro')
    pressure=baro[1].pressure/100 if baro else 1013.25
    z=pose[1].position.z if pose else 0.
    tx.hil_sensor_send(reltime_us(),lv.x,-lv.y,-lv.z,av.x,-av.y,-av.z,
                       -field.y,-field.x,field.z,pressure,0.,z,20.,0x1FFF)
    return True

def gps_packet():
    gps=latest.get('gps')
    if gps is None or time.monotonic()-gps[0]>.5:
        return False
    _,gps=gps
    vn,ve,vd=gps.velocity_north,gps.velocity_east,-gps.velocity_up
    speed=math.hypot(vn,ve)
    bearing=math.degrees(math.atan2(ve,vn)) % 360 if speed>.05 else 0
    tx.hil_gps_send(reltime_us(),3,round(gps.latitude_deg*1e7),round(gps.longitude_deg*1e7),
                    round(gps.altitude*1000),60,100,round(speed*100),round(vn*100),
                    round(ve*100),round(vd*100),round(bearing*100)%36000,12)
    return True

def reltime_us():
    return int((time.monotonic()-start)*1e6)

def drive(values):
    packet=Actuators()
    packet.velocity.extend(values)
    motor.publish(packet)

baseline=None
hil=False
actuator_time=0.
last_attitude=None
pose_calls=pose_failures=0
counts={}
next_heartbeat=next_sensor=next_gps=next_pose=next_stats=0.
print(f'bridge mode={mode}, Jetson USB endpoint={jetson!r}',flush=True)
with open('attitude.csv','w',newline='',buffering=1) as af, open('trajectory.csv','w',newline='',buffering=1) as pf, open('actuators.csv','w',newline='',buffering=1) as mf:
    att,position,actuators=csv.writer(af),csv.writer(pf),csv.writer(mf)
    att.writerow(('elapsed_s','roll_deg','pitch_deg','yaw_deg','q_w','q_x','q_y','q_z','gazebo_pose_applied'))
    position.writerow(('elapsed_s','east_m','north_m','up_m','qw','qx','qy','qz'))
    actuators.writerow(('elapsed_s','armed','u1','u2','u3','u4'))
    try:
        while True:
            now=time.monotonic()
            if now>=next_heartbeat:
                tx.heartbeat_send(m.MAV_TYPE_GCS,m.MAV_AUTOPILOT_INVALID,0,0,m.MAV_STATE_ACTIVE)
                next_heartbeat=now+1
            if mode=='hitl' and hil:
                if now>=next_sensor:
                    if sensor_packet(): counts['HIL_SENSOR sent']=counts.get('HIL_SENSOR sent',0)+1
                    next_sensor=now+.005
                if now>=next_gps:
                    if gps_packet(): counts['HIL_GPS sent']=counts.get('HIL_GPS sent',0)+1
                    next_gps=now+.1
                if now-actuator_time>.22:
                    drive([0.]*4)
                    actuator_time=now
            if now>=next_pose:
                elapsed=now-start
                if mode=='attitude' and last_attitude is not None:
                    angles,q,stamp=last_attitude
                    if now-stamp<.4:
                        baseline=baseline or q
                        applied=mirror(q,baseline)
                        pose_calls+=1
                        pose_failures+=not applied
                        att.writerow([round(elapsed,4),*(round(math.degrees(v),3) for v in angles),*q,int(applied)])
                if 'pose' in latest:
                    _,pose=latest['pose']
                    p,o=pose.position,pose.orientation
                    if '--kmgr' in sys.argv and 'imu' in latest and now-min(latest['pose'][0],latest['imu'][0])<.15:
                        az=latest['imu'][1].linear_acceleration.z-9.8
                        udp.sendto(struct.pack('!5d',now,p.x,p.y,p.z,az),(jetson_ip,14623))
                    position.writerow([round(elapsed,4),p.x,p.y,p.z,o.w,o.x,o.y,o.z])
                next_pose=now+.05
            if now>=next_stats:
                print(f'{now-start:.1f}s {counts} pose_ok={pose_calls-pose_failures}/{pose_calls} gz={list(latest)}',flush=True)
                next_stats=now+4
            for endpoint in select.select([udp,ground],[],[],.002)[0]:
                raw,addr=endpoint.recvfrom(65535)
                if endpoint is ground:
                    if addr[0]=='127.0.0.1':
                        udp.sendto(raw,jetson)
                    continue
                if addr!=jetson:
                    continue
                ground.sendto(raw,qgc)
                for msg in parser.parse_buffer(raw) or ():
                    if msg.get_srcSystem()!=1 or msg.get_srcComponent()!=1:
                        continue
                    kind=msg.get_type()
                    counts[kind]=counts.get(kind,0)+1
                    if kind=='HEARTBEAT':
                        hil=bool(msg.base_mode&m.MAV_MODE_FLAG_HIL_ENABLED)
                        if hil != (mode=='hitl'):
                            raise RuntimeError('Real board HIL flag does not match current phase')
                        if mode=='attitude' and msg.base_mode&m.MAV_MODE_FLAG_SAFETY_ARMED:
                            raise RuntimeError('Physical-attitude phase must stay disarmed')
                    elif kind=='ATTITUDE_QUATERNION':
                        q=(msg.q1,msg.q2,msg.q3,msg.q4)
                        w,x,y,z=normalized(q)
                        angles=(math.atan2(2*(w*x+y*z),1-2*(x*x+y*y)),
                                math.asin(max(-1.,min(1.,2*(w*y-z*x)))),
                                math.atan2(2*(w*z+x*y),1-2*(y*y+z*z)))
                        last_attitude=(angles,(w,x,y,z),time.monotonic())
                    elif kind=='ATTITUDE' and last_attitude is None:
                        r,p,y=msg.roll/2,msg.pitch/2,msg.yaw/2
                        qr=(math.cos(r),math.sin(r),0.,0.)
                        qp=(math.cos(p),0.,math.sin(p),0.)
                        qy=(math.cos(y),0.,0.,math.sin(y))
                        last_attitude=((msg.roll,msg.pitch,msg.yaw),multiply(qy,multiply(qp,qr)),time.monotonic())
                    elif kind=='HIL_ACTUATOR_CONTROLS' and mode=='hitl' and hil:
                        armed=bool(msg.mode&m.MAV_MODE_FLAG_SAFETY_ARMED)
                        valid=armed and bool(msg.mode&m.MAV_MODE_FLAG_HIL_ENABLED)
                        values=[max(0.,min(1.,float(v))) for v in msg.controls[:4]] if valid else [0.]*4
                        drive([150+850*v for v in values] if valid else [0.]*4)
                        actuator_time=time.monotonic()
                        actuators.writerow([round(actuator_time-start,4),int(armed),*values])
                    elif kind=='STATUSTEXT' or kind=='COMMAND_ACK':
                        print(msg,flush=True)
    finally:
        drive([0.]*4)
