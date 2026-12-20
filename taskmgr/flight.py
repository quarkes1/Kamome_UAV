"""Onboard supervisor. No ARM, forced disarm or mode-switch commands."""
import glob
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from ev import ExternalVision
from nav_msgs.msg import Odometry
from kmgr import parse, Trigger, Vertical, position_valid

os.environ['MAVLINK20']='1'
from pymavlink import mavutil
from cloud import scan, unpack
import rclpy
from rclpy.qos import qos_profile_sensor_data
from livox_ros_driver2.msg import CustomMsg
from sensor_msgs.msg import Imu

clock = time.monotonic
m = mavutil.mavlink


def run(plan, inspect=False, observe=False, dry=False):
    observation_seconds = 180 if "--survey" in sys.argv and observe else 25
    rclpy.init()
    node = rclpy.create_node('kamome_flight')
    data, seen, stamps = {}, {}, {}
    def record(key, value):
        seen[key],data[key] = clock(),value
    def fresh(key, age):
        return key in seen and clock()-seen[key] < age
    def cloud(raw):
        import struct
        stamp = struct.unpack_from('<iI',raw,4)
        if stamp > stamps.get('cloud',(0,0)):
            stamps['cloud'] = stamp
            record('cloud',scan(unpack(raw)))
    def imu(msg):
        stamp = (msg.header.stamp.sec,msg.header.stamp.nanosec)
        if stamp > stamps.get('imu',(0,0)):
            stamps['imu'] = stamp
            record('imu',msg.linear_acceleration)
    node.create_subscription(CustomMsg,'/livox/lidar',cloud,qos_profile_sensor_data,raw=True)
    node.create_subscription(Imu,'/livox/imu',imu,qos_profile_sensor_data)
    ports = glob.glob('/dev/serial/by-id/*NxtPX4*')
    for retry in range(10):
        if len(ports)==1 and subprocess.run(['fuser','-s',ports[0]]).returncode==1:
            break
        print('READY 等待飞控 USB',flush=True)
        time.sleep(1)
        ports = glob.glob('/dev/serial/by-id/*NxtPX4*')
    if len(ports)!=1 or subprocess.run(['fuser','-s',ports[0]]).returncode!=1:
        raise RuntimeError('飞控未连接或串口占用')
    c = mavutil.mavlink_connection(ports[0],baud=115200,source_system=252,source_component=191)
    c.port.exclusive=True
    ev = ExternalVision()
    def odom(msg):
        if inspect or not fresh('HEARTBEAT',1.6) or not fresh('cloud',.35) or not fresh('imu',.15):
            return
        if data['HEARTBEAT'].base_mode & m.MAV_MODE_FLAG_HIL_ENABLED:
            return
        if msg.header.frame_id!='camera_init' or msg.child_frame_id!='body':
            return
        stamp=msg.header.stamp.sec + msg.header.stamp.nanosec*1e-9
        # Mid-360 messages share sensor time, not necessarily Linux wall time.
        imu_stamp=stamps['imu'][0]+stamps['imu'][1]*1e-9
        if not -.1 < imu_stamp-stamp < .3 or data['cloud'][0]<100:
            return
        p=msg.pose.pose.position
        q=msg.pose.pose.orientation
        try:
            if ev.forward(c.mav,stamp,(p.x,p.y,p.z),(q.w,q.x,q.y,q.z)):
                record('lio',(p.x,p.y,p.z))
        except ValueError as exc:
            seen.pop('lio',None)
            if controller or edge:
                raise
            print(str(exc),flush=True)
    node.create_subscription(Odometry,'/Odometry',odom,qos_profile_sensor_data)
    gate = Trigger()
    start = clock()
    tick = status = 0.
    origin = controller = landing = edge = None
    reason = '等待数据'
    bench_done = False
    baseline = []
    last_cloud = None
    limits = {'HEARTBEAT':1.6,'RC_CHANNELS':.28,'EXTENDED_SYS_STATE':.8,
              'LOCAL_POSITION_NED':.35,'ESTIMATOR_STATUS':1.6,'ATTITUDE':.3,
              'BATTERY_STATUS':3.,'DISTANCE_SENSOR':.45,'cloud':.35,'imu':.15}
    if not inspect:
        limits['lio']=.35
    def ground():
        if inspect or observe:
            raise RuntimeError('禁止输出')
        c.mav.set_position_target_local_ned_send(int((clock()-start)*1000)&0xffffffff,
            1,1,m.MAV_FRAME_LOCAL_NED,0xDC7,*([0.]*11))
    def send(ref):
        if inspect or observe or dry:
            raise RuntimeError('禁止运动目标')
        c.mav.set_position_target_local_ned_send(int((clock()-start)*1000)&0xffffffff,
            1,1,m.MAV_FRAME_LOCAL_NED,0xDF8,origin[0],origin[1],origin[2]-ref,*([0.]*8))
    def land():
        if inspect or observe or dry:
            raise RuntimeError('禁止降落命令')
        nan=float('nan')
        c.mav.command_long_send(1,1,m.MAV_CMD_NAV_LAND,0,0,0,0,nan,nan,nan,0)
    try:
        while True:
            rclpy.spin_once(node,timeout_sec=.002)
            for _ in range(80):
                x=c.recv_match(blocking=False)
                if x is None:
                    break
                if (x.get_srcSystem(),x.get_srcComponent())!=(1,1):
                    continue
                key=x.get_type()
                if key == 'DISTANCE_SENSOR' and x.orientation!=25:
                    continue
                if key=='STATUSTEXT':
                    print('PX4',x.text,flush=True)
                if key=='SERVO_OUTPUT_RAW' and x.port==0:
                    record('pwm',tuple(getattr(x,f'servo{i}_raw') for i in range(5,9)))
                if key in limits:
                    record(key,x)
            now=clock()
            if now<tick:
                continue
            if (edge or controller or gate.since) and now-tick>.2:
                raise RuntimeError('控制循环超时')
            tick=now+.05
            if now>=status:
                detail=reason
                if fresh('HEARTBEAT',1.6):
                    detail+=f' · mode={data["HEARTBEAT"].custom_mode>>16} · '+('已解锁' if data['HEARTBEAT'].base_mode&128 else '已上锁')
                if fresh('EXTENDED_SYS_STATE',.8):
                    detail+=f" · landed={data['EXTENDED_SYS_STATE'].landed_state}"
                if fresh('lio',.35):
                    detail+=' · LIO '+','.join(f'{v:.2f}' for v in data['lio'])
                if fresh('LOCAL_POSITION_NED',.35):
                    pos=data['LOCAL_POSITION_NED']
                    detail+=f' · PX4 {pos.x:.2f},{pos.y:.2f}'
                    if fresh("ATTITUDE",.3):
                        detail+=f" yaw={data['ATTITUDE'].yaw:.3f}"
                if fresh('ESTIMATOR_STATUS',1.6):
                    detail+=f" · flags={data['ESTIMATOR_STATUS'].flags}"
                if fresh('DISTANCE_SENSOR',.45):
                    detail+=f" · ToF={data['DISTANCE_SENSOR'].current_distance}cm"
                if fresh('RC_CHANNELS',.28):
                    rx=data['RC_CHANNELS']
                    detail+=f' · SA/SD {rx.chan5_raw}/{rx.chan8_raw}'
                if dry:
                    pwm = data['pwm'] if fresh('pwm',.6) else '未知'
                    detail=f'台架零速度 · PWM={pwm} · '+detail
                print('READY '+detail,flush=True)
                status=now+.75
            if driver.poll() is not None:
                raise RuntimeError('雷达驱动退出')
            if (inspect or observe) and now-start>observation_seconds:
                return
            hb=data.get('HEARTBEAT')
            if hb and (hb.autopilot!=m.MAV_AUTOPILOT_PX4 or hb.base_mode & m.MAV_MODE_FLAG_HIL_ENABLED):
                raise RuntimeError('实机解释器拒绝 HIL 或未知飞控')
            armed=bool(hb and hb.base_mode & 128)
            mode=hb.custom_mode>>16 if hb else 0
            on_ground=fresh('EXTENDED_SYS_STATE',.8) and data['EXTENDED_SYS_STATE'].landed_state==1
            if dry and bench_done:
                reason='已停止目标，等待人工上锁和开关复位'
                if fresh('HEARTBEAT',1.6) and not armed and on_ground and mode==2 and fresh('RC_CHANNELS',.28):
                    rx=data['RC_CHANNELS']
                    if 800<rx.chan5_raw<1100 and 800<rx.chan8_raw<1100:
                        print('台架结束，上锁复位已确认',flush=True)
                        return
                continue
            if landing:
                reason='等待落地自动上锁'
                if fresh('HEARTBEAT',1.6) and on_ground and not armed:
                    print('落地上锁已确认',flush=True)
                    return
                if now-landing>30:
                    raise RuntimeError('落地上锁尚未确认')
                continue
            missing=[k for k,age in limits.items() if not fresh(k,age)]
            if missing:
                if gate.low:
                    print('数据超时',[(k,round(now-seen.get(k,start),3)) for k in missing],flush=True)
                if controller or edge:
                    raise RuntimeError('任务数据断流 '+str(missing))
                gate.reset()
                baseline.clear()
                origin=None
                reason='等待 '+','.join(missing)
                continue
            rc=data['RC_CHANNELS']
            channels=[getattr(rc,f'chan{i}_raw') for i in range(1,10)]
            sa,sd=channels[4]>1900,channels[7]>1900
            permit=(rc.chancount>=9 and all(800<=v<=2200 for v in channels)
                    and all(channels[i]<1100 for i in [5,6,8])
                    and (sa or channels[4]<1100) and (sd or channels[7]<1100))
            if dry and controller and not sd:
                bench_done=True
                continue
            if controller and (not permit or not sd or not sa or mode!=6 or not armed):
                raise RuntimeError('已退出自动控制，停止发送目标')
            pos=data['LOCAL_POSITION_NED']
            att=data['ATTITUDE']
            b=data['BATTERY_STATUS'].voltages[0]
            flags=data['ESTIMATOR_STATUS'].flags
            good_pos=position_valid(flags,on_ground)
            up=(-math.sin(att.pitch),math.sin(att.roll)*math.cos(att.pitch),
                math.cos(att.roll)*math.cos(att.pitch))
            tof=data['DISTANCE_SENSOR'].current_distance*.01*up[2]
            im=data['imu']
            # Sensor X/Y are reversed relative to body FLU. PX4 roll/pitch use FRD.
            normal=up
            az=(im.x*normal[0]+im.y*normal[1]+im.z*normal[2]-1.)*9.80665
            count,front=data['cloud']
            errors=[]
            if not good_pos or not all(map(math.isfinite,(pos.x,pos.y,pos.z,pos.vz))):
                errors.append('定位无效')
            if not 22200<b<26000:
                errors.append('电压')
            if not permit:
                errors.append('遥控联锁')
            if count < 100:
                errors.append('点云有效点不足')
            if not .04<tof<2.3 or not up[2]>.96 or not math.isfinite(az):
                errors.append('测距或姿态')
            if errors:
                if gate.low:
                    print('条件变化',errors,flags,tof,b,channels,flush=True)
                if controller or edge:
                    raise RuntimeError(f'{errors} flags={flags} ground={on_ground} mode={mode} ToF={tof:.3f}')
                reason='禁止起飞 · '+' / '.join(errors)
                if inspect:
                    reason += f' · ToF {tof:.2f} m · points={count} front={front} · flags={flags}'
                gate.reset()
                baseline.clear()
                origin=None
                continue
            if inspect or observe:
                reason=f'无运动指令 · 雷达 {count} 点 · ToF {tof:.2f} m'
                continue
            if not controller and not edge:
                if not armed and on_ground and not sa and not sd and mode==2 and channels[2]<1100:
                    if last_cloud != stamps['cloud']:
                        baseline.append(tof)
                        baseline=baseline[-12:]
                        last_cloud=stamps['cloud']
                elif not armed and (sd or not on_ground):
                    baseline.clear()
                valid=(len(baseline)==12 and on_ground and channels[2]<1100
                       and max(baseline)-min(baseline)<.04)
                if gate.low and not valid:
                    print('地面复查',on_ground,channels[2],baseline,flush=True)
                if gate.update(now,valid,armed,mode==2 or (sd and mode==6),sa,sd):
                    edge=now
                elif gate.since is not None:
                    if origin is None:
                        origin=(pos.x,pos.y,pos.z)
                    ground()
                    reason='允许 SD 低→高' if now-gate.since>=2 else '预发送零速度'
                    continue
                else:
                    origin=None
                    reason='等待 SA 人工解锁' if gate.low else '等待人工档、上锁、低油门和稳定地面'
                    continue
            if not armed or not sa or not sd:
                raise RuntimeError('联锁中断')
            if controller is None:
                if now-edge>2 or not on_ground:
                    raise RuntimeError('Offboard 未确认')
                if mode!=6:
                    ground()
                    continue
                origin=(pos.x,pos.y,pos.z)
                controller=Vertical(plan,now)
                t0=sum(baseline)/len(baseline)
                ground()
                continue
            if dry:
                if not on_ground:
                    raise RuntimeError('零速度下落地状态异常')
                if now-edge > 10:
                    bench_done=True
                    continue
                ground()
                reason='台架交接 · 禁止爬升'
                continue
            if now-controller.start > 5 and controller.h < .08 and controller.phase=='takeoff':
                raise RuntimeError('未观察到离地，结束目标流')
            if math.hypot(pos.x-origin[0],pos.y-origin[1])>.65 or abs(origin[2]-pos.z-(tof-t0))>.35:
                raise RuntimeError('位置偏离')
            ref=controller.step(now,origin[2]-pos.z,tof-t0,az)
            reason=f'{controller.phase} · {controller.h:.2f} m · {count} 点'
            if controller.phase=='land':
                land()
                landing=now
            else:
                send(ref)
    finally:
        c.close()
        node.destroy_node()
        rclpy.try_shutdown()


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("plan",type=Path)
    modes=parser.add_mutually_exclusive_group(required=True)
    for action in ("inspect","observe","dry","mission"):
        modes.add_argument("--"+action,action="store_true")
    parser.add_argument("--survey",action="store_true")
    args=parser.parse_args()
    if args.survey and not args.observe:
        parser.error("survey requires observe")
    plan=parse(args.plan.read_text())
    driver=subprocess.Popen(['python3','-u','worker.py','lio'],stdout=subprocess.DEVNULL)
    try:
        run(plan,args.inspect,args.observe,args.dry)
    finally:
        driver.terminate()
        driver.wait(timeout=3)
