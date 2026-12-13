#!/usr/bin/env python3
"""Select HITL temporarily and restore the board's original parameters."""
import glob
import json
import os
from pathlib import Path
import struct
import sys
import time

os.environ['MAVLINK20']='1'
from pymavlink import mavutil
m=mavutil.mavlink
requested=sys.argv[1]
bench=requested.startswith('bench-')
mode=requested.removeprefix('bench-')
backup_name='ex2-px4-restore.json' if bench else 'ex1-px4-restore.json'
backup_path=Path.home()/'uav/temp'/backup_name
target=(1,1)
names=('SYS_HITL','GPS_1_CONFIG','CBRK_SUPPLY_CHK','SYS_HAS_MAG',*(f'HIL_ACT_FUNC{i}' for i in range(1,5)))

bench_limits = {f'PWM_MAIN_{field}{i}': value
                for i in range(5,9) for field,value in (('MIN',1100),('MAX',1300),('FAIL',1000),('DIS',1000))}
if bench:
    names += tuple(bench_limits)

def say(obj):
    print(json.dumps(obj),flush=True)

def connect():
    ports=glob.glob('/dev/serial/by-id/*NxtPX4*')
    if len(ports)!=1:
        raise RuntimeError(f'No unique NxtPX4 USB device: {len(ports)}')
    return mavutil.mavlink_connection(ports[0],baud=115200,source_system=254,source_component=190)

def receive(link,kind,match=lambda _:True,timeout=2):
    deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        msg=link.recv_match(type=[kind,'HEARTBEAT'],blocking=True,timeout=.2)
        if not msg or (msg.get_srcSystem(),msg.get_srcComponent())!=target:
            continue
        if msg.get_type()=='HEARTBEAT' and msg.base_mode&m.MAV_MODE_FLAG_SAFETY_ARMED:
            raise RuntimeError('Board armed: refusing configuration')
        if msg.get_type()==kind and match(msg):
            return msg
    raise TimeoutError(kind)

def heartbeat(link):
    link.mav.heartbeat_send(m.MAV_TYPE_GCS,m.MAV_AUTOPILOT_INVALID,0,0,m.MAV_STATE_ACTIVE)
    return receive(link,'HEARTBEAT',lambda h:h.autopilot==m.MAV_AUTOPILOT_PX4,timeout=5)

def param(link,name,value=None,kind=m.MAV_PARAM_TYPE_INT32):
    wire_format = '<i' if kind == m.MAV_PARAM_TYPE_INT32 else '<f'
    for _ in range(3):
        if value is None:
            link.mav.param_request_read_send(*target,name.encode(),-1)
        else:
            packed=struct.unpack('<f',struct.pack(wire_format,value))[0]
            link.mav.param_set_send(*target,name.encode(),packed,kind)
        try:
            msg=receive(link,'PARAM_VALUE',lambda p:p.param_id==name,timeout=.8)
        except TimeoutError:
            continue
        if msg.param_type!=kind:
            raise RuntimeError(f'{name}: unexpected parameter type {msg.param_type}')
        actual=struct.unpack(wire_format,struct.pack('<f',msg.param_value))[0]
        if value is None or value==actual:
            return actual
    raise RuntimeError(f'{name} not acknowledged')

def sim_motor_functions(rotor_positions):
    # Gazebo x500 rotor order is front right, rear left, front left, rear right.
    x500 = ((True, True), (False, False), (True, False), (False, True))
    by_quadrant = {(x > 0, y > 0): 101+i for i, (x,y) in enumerate(rotor_positions)
                   if x != 0 and y != 0}
    if set(by_quadrant) != set(x500):
        raise RuntimeError('EX1 requires one rotor in each X-frame quadrant')
    return [by_quadrant[quadrant] for quadrant in x500]

def require_bench_firmware(link):
    raw=b'ver all\n'
    link.mav.serial_control_send(m.SERIAL_CONTROL_DEV_SHELL,
        m.SERIAL_CONTROL_FLAG_EXCLUSIVE|m.SERIAL_CONTROL_FLAG_RESPOND,0,0,len(raw),list(raw)+[0]*(70-len(raw)))
    reply=bytearray()
    end=time.monotonic()+3
    while time.monotonic()<end and b'Build variant: ex2bench' not in reply:
        msg=link.recv_match(type='SERIAL_CONTROL',blocking=True,timeout=.2)
        if msg and (msg.get_srcSystem(),msg.get_srcComponent())==target:
            reply.extend(msg.data[:msg.count])
    link.mav.serial_control_send(m.SERIAL_CONTROL_DEV_SHELL,0,0,0,0,[0]*70)
    if b'Build variant: ex2bench' not in reply:
        raise RuntimeError('Expected the EX2 bench firmware')
    say({'firmware_variant':'ex2bench'})

def command(link,id,value):
    link.mav.command_long_send(*target,id,0,value,0,0,0,0,0,0)

def save_reboot(link):
    command(link,m.MAV_CMD_PREFLIGHT_STORAGE,1)
    ack=receive(link,'COMMAND_ACK',lambda a:a.command==m.MAV_CMD_PREFLIGHT_STORAGE)
    if ack.result!=m.MAV_RESULT_ACCEPTED:
        raise RuntimeError(f'Flash save rejected: {ack.result}')
    time.sleep(2)
    command(link,m.MAV_CMD_PREFLIGHT_REBOOT_SHUTDOWN,1)

if mode=='restore' and not backup_path.exists():
    sys.exit(0)
link=connect()
try:
    hb=heartbeat(link)
    if mode=='enter':
        if backup_path.exists() or param(link,'SYS_HITL')!=0 or hb.base_mode&m.MAV_MODE_FLAG_HIL_ENABLED:
            raise RuntimeError('Board must start in real-sensor mode; restore pending backup first')
        if param(link,'SYS_AUTOSTART')!=4001:
            raise RuntimeError('EX1 requires the configured Generic Quad X airframe')
        if bench:
            require_bench_firmware(link)
            expected_outputs=(0,0,0,0,103,104,102,101)
            actual_outputs=tuple(param(link,f'PWM_MAIN_FUNC{i}') for i in range(1,9))
            if actual_outputs!=expected_outputs:
                raise RuntimeError(f'EX2 motor map differs: {actual_outputs}')
            if any(param(link,f'PWM_MAIN_TIM{i}')!=400 for i in (1,2)):
                raise RuntimeError('EX2 requires 400 Hz PWM')
        rotor_positions = [
            tuple(param(link,f'CA_ROTOR{i}_P{axis}',kind=m.MAV_PARAM_TYPE_REAL32)
                  for axis in 'XY')
            for i in range(4)
        ]
        functions = sim_motor_functions(rotor_positions)
        original={k:param(link,k) for k in names}
        backup_path.parent.mkdir(parents=True,exist_ok=True)
        with backup_path.open('x') as f:
            json.dump(original,f)
        say({'backup':original})
        for i, function in enumerate(functions, start=1):
            param(link,f'HIL_ACT_FUNC{i}',function)
        if bench:
            for key,value in bench_limits.items():
                param(link,key,value)
        param(link,'SYS_HAS_MAG',1)
        param(link,'SYS_HITL',1)
        save_reboot(link)
    elif mode=='restore':
        original=json.loads(backup_path.read_text())
        param(link,'SYS_HITL',original['SYS_HITL'])
        for k,v in original.items():
            if k!='SYS_HITL':
                param(link,k,v)
        save_reboot(link)
    else:
        raise RuntimeError('Expected enter or restore')
finally:
    link.close()

time.sleep(6)
for _ in range(7):
    try:
        link=connect()
        hb=heartbeat(link)
        hil=bool(hb.base_mode&m.MAV_MODE_FLAG_HIL_ENABLED)
        expected=mode=='enter'
        if hil!=expected or param(link,'SYS_HITL')!=int(expected):
            raise RuntimeError(f'After reboot, unexpected HIL state {hil}')
        if mode=='restore':
            retrieved={k:param(link,k) for k in original}
            if retrieved!=original:
                raise RuntimeError(f'The original values were not restored: {retrieved}')
            archived = Path.home()/'uav/TRASH'/('ex2-live' if bench else 'ex1-live')
            archived.mkdir(parents=True,exist_ok=True)
            backup_path.replace(archived/'px4-restore.json')
        say({'mode':mode,'reboot_verified':True,'hardware_hil':hil,'armed':False})
        break
    except (OSError,TimeoutError,RuntimeError) as exc:
        error=exc
        time.sleep(1)
    finally:
        link.close()
else:
    raise RuntimeError(f'Could not verify board mode: {error}')
