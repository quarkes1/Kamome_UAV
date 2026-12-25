"""Onboard supervisor with firmware-gated second-leg arming."""
import cmath
import glob
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from ev import ExternalVision
from nav_msgs.msg import Odometry
from kmgr import read_mission, Trigger, Vertical, position_valid
from qr_cycle import COMMAND, QUERY, AUTHORIZE, REARM, GroundRestart

os.environ['MAVLINK20']='1'
from pymavlink import mavutil
from cloud import scan, unpack
from route import Route
from klog import Recorder, lio_pose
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
            points = unpack(raw)
            record('cloud',scan(points))
            data['points'] = points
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
    recorder = None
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
                if recorder and abs(stamp-stamps['cloud'][0]-stamps['cloud'][1]*1e-9)<.2:
                    position,yaw,roll,pitch = lio_pose(p,q)
                    phase = 'land' if landing or restart else controller.phase
                    if phase == 'route':
                        phase = 'return' if route.orbit and route.orbit.returning else plan.route[route.index][0]
                    recorder.push(clock(),position,yaw,data['points'],phase,roll,pitch)
        except ValueError as exc:
            seen.pop('lio',None)
            if controller or edge:
                raise
            print(str(exc),flush=True)
    node.create_subscription(Odometry,'/Odometry',odom,qos_profile_sensor_data)
    gate = Trigger()
    start = clock()
    tick = status = 0.
    route = origin = controller = landing = edge = None
    reason = '等待数据'
    bench_done = False
    qr_mission = plan.qr_offset is not None and not (inspect or observe or dry)
    leg = 1
    cached_t = None
    cached_t_stamp = None
    qr_ack = None
    last_qr_request = -math.inf
    restart = None
    field_origin = None
    field_yaw = None
    touchdown = None
    last_lio = None

    def qr_command(action, now):
        nonlocal qr_ack, last_qr_request
        qr_ack = None
        last_qr_request = now
        c.mav.command_long_send(1,1,COMMAND,0,action,*([0.]*6))

    if dry:
        from bench_trace import BenchTrace, cancelled_before_ack
        trace = BenchTrace()
    baseline = []
    last_cloud = None
    limits = {'HEARTBEAT':1.6,'RC_CHANNELS':.28,'EXTENDED_SYS_STATE':.8,
              'LOCAL_POSITION_NED':.35,'ESTIMATOR_STATUS':1.6,'ATTITUDE':.3,
              'BATTERY_STATUS':3.,'cloud':.35,'imu':.15}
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
        if route:
            x,y,yaw = route.target
            c.mav.set_position_target_local_ned_send(int((clock()-start)*1000)&0xffffffff,
                1,1,m.MAV_FRAME_LOCAL_NED,0x9F8,x,y,origin[2]-ref,*([0.]*6),yaw,0.)
            return
        c.mav.set_position_target_local_ned_send(int((clock()-start)*1000)&0xffffffff,
            1,1,m.MAV_FRAME_LOCAL_NED,0xDF8,origin[0],origin[1],origin[2]-ref,*([0.]*8))
    def land():
        if inspect or observe or dry:
            raise RuntimeError('禁止降落命令')
        nan=float('nan')
        c.mav.command_long_send(1,1,m.MAV_CMD_NAV_LAND,0,0,0,0,nan,nan,nan,0)
    voltage_log = height_log = None
    camera = ulog = None
    try:
        if not (inspect or observe):
            ulog_dir = os.getenv('KAMOME_ULOG_DIR')
            if ulog_dir and not dry:
                from ulog import ULogStream
                ulog = ULogStream(c, m, ulog_dir)
            if plan.landmark and not dry:
                sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'Experiment/landmark/search'))
                from flat_route import FlatRoute
                from live_camera import LiveCamera, Pose
                if qr_mission:
                    from qr_marker import QRMarker
                    from marker import detect as detect_t
                    camera = LiveCamera(QRMarker(), survey_t=True)
                else:
                    camera = LiveCamera()
            try:
                log_dir = Path.home() / '.local/state/kamome/voltage'
                log_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
                voltage_log = (log_dir / f'{time.time_ns()}-{os.getpid()}.csv').open('x', buffering=1)
                voltage_log.write('unix_s,monotonic_s,id,millivolts,charge_state,mode,armed,phase,pwm5_us,pwm6_us,pwm7_us,pwm8_us,pwm_age_s,current_cA\n')
            except OSError as exc:
                print(f'无法打开电压记录：{exc}', flush=True)
            if not dry:
                try:
                    height_dir = Path.home() / '.local/state/kamome/height'
                    height_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
                    height_log = (height_dir / f'{time.time_ns()}-{os.getpid()}.csv').open('x', buffering=1)
                    height_log.write('monotonic_s,phase,target_m,px4_up_m,tof_raw_cm,tof_up_m,control_up_m,'
                                     'control_v_mps,px4_vz_mps,tof_age_s,stable_since,hold_since,lio_up_m\n')
                except OSError as exc:
                    print(f'无法打开定高记录：{exc}', flush=True)
        while True:
            rclpy.spin_once(node,timeout_sec=.002)
            for _ in range(80):
                x=c.recv_match(blocking=False)
                if x is None:
                    break
                if (x.get_srcSystem(),x.get_srcComponent())!=(1,1):
                    continue
                key=x.get_type()
                if (qr_mission and key=='COMMAND_ACK' and x.command==COMMAND
                        and (x.target_system,x.target_component)==(c.source_system,c.source_component)):
                    qr_ack=x.result
                if ulog:
                    ulog.receive(x, key, clock())
                if key == 'DISTANCE_SENSOR' and x.orientation!=25:
                    continue
                if dry:
                    event = trace.sample(clock(), key, x)
                    if event:
                        print(event, flush=True)
                if key == 'BATTERY_STATUS' and voltage_log is not None:
                    heartbeat = data.get('HEARTBEAT')
                    sample_mode = heartbeat.custom_mode >> 16 if heartbeat else ''
                    sample_armed = int(bool(heartbeat.base_mode & 128)) if heartbeat else ''
                    phase = controller.phase if controller else 'waiting'
                    pwm = data.get('pwm')
                    pwm_age = f'{clock()-seen["pwm"]:.3f}' if pwm is not None else ''
                    pwm_columns = ','.join(map(str, pwm)) if pwm is not None else ',,,'
                    try:
                        voltage_log.write(f'{time.time():.3f},{clock():.3f},{x.id},{x.voltages[0]},'
                                          f'{x.charge_state},{sample_mode},{sample_armed},{phase},'
                                          f'{pwm_columns},{pwm_age},{x.current_battery}\n')
                    except OSError as exc:
                        print(f'电压记录写入失败：{exc}', flush=True)
                        voltage_log.close()
                        voltage_log = None
                if key=='STATUSTEXT':
                    print('PX4',x.text,flush=True)
                if key=='SERVO_OUTPUT_RAW' and x.port==0:
                    record('pwm',tuple(getattr(x,f'servo{i}_raw') for i in range(5,9)))
                if key in limits or key == 'DISTANCE_SENSOR':
                    record(key,x)
            now=clock()
            if now<tick:
                continue
            if (edge or controller or gate.since) and now-tick>.2:
                raise RuntimeError('控制循环超时')
            tick=now+.05
            if now>=status:
                detail=reason
                if dry:
                    pwm = data['pwm'] if fresh('pwm',.6) else '未知'
                    detail+=f' · 台架零速度 · PWM={pwm}'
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
            if ulog:
                ulog.tick(now, fresh('HEARTBEAT',1.6) and not armed and on_ground and mode==2)
            if dry and bench_done:
                reason='已停止目标，等待人工上锁和开关复位'
                if fresh('HEARTBEAT',1.6) and not armed and on_ground and mode==2 and fresh('RC_CHANNELS',.28):
                    rx=data['RC_CHANNELS']
                    if 800<rx.chan5_raw<1100 and 800<rx.chan8_raw<1100:
                        print('台架结束，上锁复位已确认',flush=True)
                        return
                continue
            if restart is not None:
                reason='第一段落地上锁，等待自动复飞'
                rc=data.get('RC_CHANNELS')
                b=data.get('BATTERY_STATUS')
                pos=data.get('LOCAL_POSITION_NED')
                allowed=(on_ground and all(fresh(k,age) for k,age in limits.items())
                         and position_valid(data['ESTIMATOR_STATUS'].flags)
                         and 22200<b.voltages[0]<26000 and rc.chancount>=9
                         and all(800<getattr(rc,f'chan{i}_raw')<1100 for i in (3,6,7,9))
                         and all(1900<getattr(rc,f'chan{i}_raw')<2200 for i in (5,8))
                         and math.hypot(pos.x-touchdown[0],pos.y-touchdown[1])<.25
                         and (not ulog or ulog.ready(now)))
                if allowed and not armed and seen['lio']!=last_lio:
                    last_lio=seen['lio']
                    baseline.append(data['lio'][2])
                    baseline=baseline[-12:]
                stable_ground=len(baseline)==12 and max(baseline)-min(baseline)<.04
                action=restart.update(now,allowed=allowed,armed=armed,offboard=mode==6,
                                      baseline_ready=stable_ground)
                if action=='abort' or (restart.requested_at is not None and qr_ack not in (None,m.MAV_RESULT_ACCEPTED)):
                    raise RuntimeError('第二段复飞联锁或飞控确认失败')
                if action in ('dwell','prime','request'):
                    ground()
                    if action=='request':
                        print('停桨计时已满足，发送一次第二段解锁请求',flush=True)
                        qr_command(REARM,now)
                    continue
                if qr_ack!=m.MAV_RESULT_ACCEPTED or not stable_ground:
                    raise RuntimeError('第二段解锁后缺少飞控许可或有效高度基线')
                leg=2
                origin=(pos.x,pos.y,pos.z)
                controller=Vertical(plan,now)
                lio0=sum(baseline)/len(baseline)
                att=data['ATTITUDE']
                t0=(data['DISTANCE_SENSOR'].current_distance*.01*math.cos(att.roll)*math.cos(att.pitch)
                    if fresh('DISTANCE_SENSOR',.45) else math.nan)
                route=FlatRoute(plan,field_origin,field_yaw,now,lambda msg: print(msg,flush=True))
                route.xy=(complex(*origin[:2])-route.origin)/route.rotation
                route.yaw=math.remainder(data['ATTITUDE'].yaw-field_yaw,2*math.pi)
                route.priority = cached_t
                if cached_t is not None:
                    print(f'第二段优先前往已观测 T 形地标附近 {cached_t.real:.3f},{cached_t.imag:.3f}',flush=True)
                camera.select_detector(detect_t)
                restart=None
                landing=None
                print('第二段 Offboard 与解锁已确认，切换 T 形搜索',flush=True)
                ground()
                continue
            if landing:
                reason='等待落地自动上锁'
                if fresh('HEARTBEAT',1.6) and on_ground and not armed:
                    print('落地上锁已确认',flush=True)
                    if qr_mission:
                        touchdown_target = getattr(getattr(route,'search',None),'landed_on',None)
                        if touchdown_target == 'home':
                            print('搜索超时，已返回最初起飞点并落地上锁，结束任务',flush=True)
                            return
                        if touchdown_target!='book':
                            raise RuntimeError('本段未在已确认目标处交接，结束接续任务')
                        if leg==1:
                            if qr_ack!=m.MAV_RESULT_ACCEPTED or not fresh('LOCAL_POSITION_NED',.35):
                                raise RuntimeError('第一段已安全落地，飞控未授予复飞许可')
                            p=data['LOCAL_POSITION_NED']
                            touchdown=(p.x,p.y)
                            baseline.clear()
                            last_lio=None
                            restart=GroundRestart(now)
                            landing=None
                            print('第一段落地上锁，开始 2 秒停桨确认',flush=True)
                            continue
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
            if dry and cancelled_before_ack(edge, controller, on_ground, permit, channels[7]):
                print(f'台架交接已取消 · SD 回低，未确认 Offboard · {now-edge:.3f}s',flush=True)
                edge=None
                bench_done=True
                continue
            if dry and controller and not sd:
                bench_done=True
                continue
            if controller and (not permit or not sd or not sa or mode!=6 or not armed):
                raise RuntimeError('已退出自动控制，停止发送目标')
            pos=data['LOCAL_POSITION_NED']
            att=data['ATTITUDE']
            battery=data['BATTERY_STATUS']
            b=battery.voltages[0]
            flags=data['ESTIMATOR_STATUS'].flags
            good_pos=position_valid(flags)
            up=(-math.sin(att.pitch),math.sin(att.roll)*math.cos(att.pitch),
                math.cos(att.roll)*math.cos(att.pitch))
            range_cm = data['DISTANCE_SENSOR'].current_distance if fresh('DISTANCE_SENSOR',.45) else None
            tof = range_cm*.01*up[2] if range_cm is not None else math.nan
            im=data['imu']
            # Sensor X/Y are reversed relative to body FLU. PX4 roll/pitch use FRD.
            normal=up
            az=(im.x*normal[0]+im.y*normal[1]+im.z*normal[2]-1.)*9.80665
            count,front=data['cloud']
            errors=[]
            if not good_pos or not all(map(math.isfinite,(pos.x,pos.y,pos.z,pos.vz,att.yaw))):
                errors.append('定位无效')
            # Keep the ground threshold until PX4 confirms airborne Offboard.
            airborne_mission = (not dry and controller is not None and armed and mode == 6
                                and data['EXTENDED_SYS_STATE'].landed_state == m.MAV_LANDED_STATE_IN_AIR)
            minimum_mv = 21400 if airborne_mission else 22200
            if not minimum_mv < b < 26000:
                reading = f'{b/1000:.3f} V' if 0 < b < 65535 else f'无效读数 {b} mV'
                errors.append(f'电压 {reading} · 要求 {minimum_mv/1000:.1f}–26.0 V（不含边界）'
                              f' · 电池 ID {battery.id}')
            if not permit:
                errors.append('遥控联锁')
            if qr_mission and not controller and leg==1 and qr_ack!=m.MAV_RESULT_ACCEPTED:
                if not armed and on_ground and now-last_qr_request>2.:
                    qr_command(QUERY,now)
                errors.append('等待支持自动复飞的 PX4 固件')
            if ulog and not controller and not ulog.ready(now):
                errors.append(ulog.error or '等待 PX4 ULog 流')
            if camera and not controller and not camera.ready(now):
                errors.append('等待 K230 连续新帧')
            if count < 100:
                errors.append('点云有效点不足')
            if not up[2]>.96 or not math.isfinite(az):
                errors.append('姿态或加速度')
            if errors:
                if gate.low:
                    print('条件变化',errors,flags,tof,b,channels,flush=True)
                if controller or edge:
                    detail = (f'{errors} flags={flags} ground={on_ground} mode={mode} ToF={tof:.3f} '
                              f'landed={data["EXTENDED_SYS_STATE"].landed_state} '
                              f'ekf_age={now-seen["ESTIMATOR_STATUS"]:.3f} '
                              f'land_age={now-seen["EXTENDED_SYS_STATE"]:.3f}')
                    print(detail,flush=True)
                    raise RuntimeError(detail)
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
                if (not armed and on_ground and not sa and not sd and mode==2 and channels[2]<1100
                        and fresh('lio',.35)):
                    if last_cloud != stamps['cloud']:
                        baseline.append(data['lio'][2])
                        baseline=baseline[-12:]
                        last_cloud=stamps['cloud']
                elif not armed and (sd or not on_ground):
                    baseline.clear()
                valid=(len(baseline)==12 and on_ground and channels[2]<1100
                       and max(baseline)-min(baseline)<.04)
                if gate.low and not valid:
                    print('地面复查',on_ground,channels[2],baseline,flush=True)
                recovering = gate.early_at is not None
                permitted_mode = mode==2 or (mode==6 and (sd or recovering))
                if gate.update(now,valid,armed,permitted_mode,sa,sd,offboard=mode==6):
                    edge=now
                elif gate.since is not None:
                    if gate.early_at is not None:
                        origin=None
                        reason='SD 提前，请拨回低位并等待人工档'
                        if not recovering:
                            print(f'{reason} · 预发送 {now-gate.since:.2f}/2.00 s · 最多保持 4 秒',flush=True)
                    else:
                        if origin is None:
                            origin=(pos.x,pos.y,pos.z)
                        reason='允许 SD 低→高' if now-gate.since>=2 else '预发送零速度'
                    ground()
                    continue
                else:
                    origin=None
                    if recovering:
                        print('SD 提前后的地面等待结束，停止目标流，需重新上锁复位',flush=True)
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
                if not dry:
                    recorder = Recorder(Path.home()/'.local/state/kamome/maps'/f'{time.time_ns()}.klog')
                if plan.route:
                    route_type = FlatRoute if camera else Route
                    route = route_type(plan, origin[:2], att.yaw, now, lambda msg: print(msg,flush=True))
                    if camera:
                        route.site_verified = plan.route[-1][1]
                        if qr_mission:
                            field_origin,field_yaw=origin[:2],att.yaw
                            route.marker_offset=complex(*plan.qr_offset)
                t0=tof
                lio0=sum(baseline)/len(baseline)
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
            if not route and math.hypot(pos.x-origin[0],pos.y-origin[1])>.65:
                raise RuntimeError('位置偏离')
            lio_up = data['lio'][2]-lio0
            try:
                ref=controller.step(now,origin[2]-pos.z,tof-t0,az,velocity_up=-pos.vz,lio_up=lio_up)
            except ValueError as exc:
                # Capture the rejected tick before cleanup can obscure the exception.
                search = getattr(route, 'search', None)
                print(f'VERTICAL phase={search.phase if search else controller.phase} {exc}', flush=True)
                raise
            if route:
                if camera:
                    pose = Pose(now, complex(pos.x, pos.y), att.yaw, controller.h,
                                max(abs(att.roll), abs(att.pitch)) < math.radians(8))
                    camera.pose = pose
                    route.cloud_stamp = seen['cloud']
                    route.observation = camera.observation(pose)
                    route.observation_reason = camera.observation_reason
                    route.observation_age_s = camera.observation_age_s
                    if qr_mission and leg == 1 and controller.phase == 'route' and plan.route[route.index][0] == 'landmark_search':
                        from pattern import inside_search_area
                        samples = camera.t_samples
                        if len(samples)==6 and samples[-1][0]!=cached_t_stamp and 0<=now-samples[-1][0]<.20:
                            cached_t_stamp = samples[-1][0]
                            candidate = (sum(pos for _,pos in samples)/len(samples)-route.origin)/route.rotation
                            if inside_search_area(candidate):
                                if cached_t is None:
                                    print(f'已记录 T 形地标 {candidate.real:.3f},{candidate.imag:.3f}',flush=True)
                                cached_t = candidate
                ref = route.update(now,controller,(pos.x,pos.y),att.yaw,data['points'],controller.h,ref)
            if height_log is not None:
                try:
                    height_log.write(f'{now:.6f},{controller.phase},{route.height if route else plan.height},'
                                     f"{origin[2]-pos.z:.9f},{range_cm if range_cm is not None else ''},"
                                     f'{tof-t0:.9f},{controller.h:.9f},{controller.v:.9f},{pos.vz:.9f},'
                                     f"{now-seen.get('DISTANCE_SENSOR', math.nan):.6f},"
                                     f'{controller.stable or ""},{controller.hold or ""},{lio_up:.9f}\n')
                except OSError as exc:
                    print(f'定高记录写入失败：{exc}', flush=True)
                    height_log.close()
                    height_log = None
            phase = controller.phase
            if route and phase == 'route':
                phase = plan.route[route.index][0]
                if camera and phase == 'landmark_search' and hasattr(route, 'search'):
                    state = route.search.phase
                    phase = '地标任务保持位置，请人工接管' if state == 'takeover' else f'地标任务 {state}'
                elif route.wait_clear is not None:
                    phase = '下方受阻，等待净空或人工接管'
                elif route.orbit and route.orbit.returning:
                    phase = '返航受阻，等待净空或人工接管' if route.orbit.paused else '沿弧返航'
            reason=f'{phase} · {controller.h:.2f} m · {count} 点'
            if controller.phase=='land':
                if qr_mission and leg==1 and getattr(getattr(route,'search',None),'landed_on',None)=='book':
                    qr_command(AUTHORIZE,now)
                land()
                landing=now
            else:
                send(ref)
    finally:
        if ulog:
            try:
                ulog.close()
            except OSError as exc:
                print(f'ULog 收尾失败：{exc}', flush=True)
        if camera:
            camera.close()
        if recorder:
            recorder.close()
        if height_log is not None:
            height_log.close()
        if voltage_log is not None:
            voltage_log.close()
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
    try:
        _, plan = read_mission(args.plan)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    driver=subprocess.Popen(['python3','-u','worker.py','lio'],stdout=subprocess.DEVNULL)
    try:
        run(plan,args.inspect,args.observe,args.dry)
    finally:
        driver.terminate()
        driver.wait(timeout=3)
