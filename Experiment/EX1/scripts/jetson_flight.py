#!/usr/bin/env python3
"""Issue a bounded simulated-flight sequence from Jetson, only in verified HIL."""
import json
import math
import os
from pathlib import Path
import socket
import sys
import time

os.environ['MAVLINK20']='1'
from pymavlink import mavutil

m=mavutil.mavlink
usb=('127.0.0.1',14621)
sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
sock.bind(('127.0.0.1',14622))
sock.settimeout(.05)

class Output:
    def write(self,data):
        sock.sendto(data,usb)

tx=m.MAVLink(Output(),srcSystem=252,srcComponent=m.MAV_COMP_ID_ONBOARD_COMPUTER)
parser=m.MAVLink(None)
parser.robust_parsing=True
start=time.monotonic()
last_heartbeat=0.
state={}
origin=None
bench='--motor-bench' in sys.argv[1:]
gate = (Path.home()/'uav/temp'/sys.argv[2]) if bench and len(sys.argv)>2 and sys.argv[2]!='--kmgr' else None
plan = None
if '--kmgr' in sys.argv:
    import base64
    sys.path.insert(0,str(Path.home()/'uav/taskmgr'))
    from kmgr import parse,bench_check
    from bench import Gazebo,run
    encoded,peer = sys.argv[sys.argv.index('--kmgr')+1:]
    plan = parse(base64.b64decode(encoded,validate=True).decode())
    bench_check(plan)
    sim = Gazebo(peer)
    if not bench:
        raise RuntimeError('Expected EX2')
last_pwm=0.
last_pwm_sample=float("-inf")
pwm_varied=False

def report(stage, **fields):
    print(json.dumps({'t':round(time.monotonic()-start,2),'stage':stage,**fields}),flush=True)

def command(cmd,*args):
    tx.command_long_send(1,1,cmd,0,*args,*([0.]*(7-len(args))))

def armed():
    return bool(state['HEARTBEAT'].base_mode & m.MAV_MODE_FLAG_SAFETY_ARMED)

def location():
    p=state['LOCAL_POSITION_NED']
    return (p.x,p.y,p.z)

def pwm_console(command):
    data=(command+'\n').encode()
    tx.serial_control_send(m.SERIAL_CONTROL_DEV_SHELL,
        m.SERIAL_CONTROL_FLAG_EXCLUSIVE|m.SERIAL_CONTROL_FLAG_RESPOND,
        0,0,len(data),list(data)+[0]*(70-len(data)))

def bench_pwm(msg):
    return tuple(getattr(msg,f'servo{i}_raw') for i in (8,7,5,6))

def stopped():
    msg=state.get('SERVO_OUTPUT_RAW')
    return msg is not None and time.monotonic()-last_pwm_sample<.5 and bench_pwm(msg)==(1000,)*4

def step(setpoint=None):
    global last_heartbeat,last_pwm,last_pwm_sample,pwm_varied
    now=time.monotonic()
    if now-last_heartbeat>1.:
        tx.heartbeat_send(m.MAV_TYPE_ONBOARD_CONTROLLER,m.MAV_AUTOPILOT_INVALID,0,0,m.MAV_STATE_ACTIVE)
        last_heartbeat=now
    if setpoint is not None:
        tx.set_position_target_local_ned_send(int((now-start)*1000),1,1,m.MAV_FRAME_LOCAL_NED,
            0xDF8,*setpoint,0.,0.,0.,0.,0.,0.,0.,0.)
    try:
        raw,_=sock.recvfrom(4096)
    except TimeoutError:
        return
    for msg in parser.parse_buffer(raw) or ():
        if (msg.get_srcSystem(),msg.get_srcComponent())!=(1,1):
            continue
        kind=msg.get_type()
        if not bench or kind!='SERVO_OUTPUT_RAW' or msg.port==1:
            state[kind]=msg
        if kind=='HEARTBEAT' and (msg.autopilot!=m.MAV_AUTOPILOT_PX4 or not msg.base_mode&m.MAV_MODE_FLAG_HIL_ENABLED):
            raise RuntimeError('The board did not assert hardware HIL')
        if kind=='COMMAND_ACK' and msg.target_system==252:
            report('ack',command=msg.command,result=msg.result)
        if kind=='STATUSTEXT':
            report('px4',text=msg.text)
        if bench and kind=='SERIAL_CONTROL':
            report('console',text=bytes(msg.data[:msg.count]).decode('utf-8','replace'))
        if bench and kind=='SERVO_OUTPUT_RAW' and msg.port==1:
            pwm=bench_pwm(msg)
            last_pwm_sample=now
            if any(not 1000<=value<=1300 for value in pwm):
                raise RuntimeError(f'Bench PWM outside allowed range: {pwm}')
            pwm_varied |= all(value>1000 for value in pwm)
            if now-last_pwm>=.2:
                report('pwm',pulses_us=pwm)
                last_pwm=now

def wait(seconds,check=None,target=None):
    deadline=time.monotonic()+seconds
    next_send=0.
    while time.monotonic()<deadline:
        now=time.monotonic()
        send=target if now>=next_send else None
        if send is not None:
            next_send=now+.05
        step(send)
        if check and check():
            return True
        if origin is not None:
            n,e,d=(a-b for a,b in zip(location(),origin))
            if math.hypot(n,e)>8 or abs(d)>8:
                raise RuntimeError(f'Virtual test volume exceeded: {(n,e,d)}')
    return check is None

def go(stage,n,e,height):
    target=(origin[0]+n,origin[1]+e,origin[2]-height)
    report(stage,target=target)
    if not wait(11,lambda: math.dist(location(),target)<.35,target):
        raise RuntimeError(f'{stage} did not converge; at {location()}')
    wait(1.5,target=target)

can_land=False
try:
    if not wait(40,lambda: all(key in state for key in ('HEARTBEAT','LOCAL_POSITION_NED','GLOBAL_POSITION_INT','HIL_ACTUATOR_CONTROLS'))):
        raise RuntimeError(f'HIL estimator or actuator stream not ready: {sorted(state)}')
    if armed():
        raise RuntimeError('Expected the virtual aircraft to be disarmed')
    wait(3)
    report('hil_ready',position=location())
    if bench:
        pwm_console('pwm_out start')
        wait(.5)
        pwm_console('mavlink stream -d /dev/ttyACM0 -s SERVO_OUTPUT_RAW_1 -r 20')
        if not wait(7,stopped):
            raise RuntimeError('Physical PWM did not start at four 1000 us outputs')
        if gate:
            if gate.exists():
                raise RuntimeError('Stale or premature bench confirmation')
            report('waiting_for_power', pulses_us=bench_pwm(state['SERVO_OUTPUT_RAW']))
            if not wait(180,lambda: gate.exists() and stopped()):
                raise RuntimeError('Timed out waiting for the bench power confirmation')
            gate.unlink()
    origin=location()
    can_land=True
    if plan:
        nan=float('nan')
        run(plan,sim,globals())
    else:
        report('takeoff')
        nan=float('nan')
        command(m.MAV_CMD_NAV_TAKEOFF,0.,0.,0.,nan,nan,nan,nan)
        wait(.4)
        command(m.MAV_CMD_COMPONENT_ARM_DISARM,1.)
        if not wait(14,lambda:armed() and origin[2]-location()[2]>2.0):
            raise RuntimeError(f'Virtual takeoff timed out at {location()}')
        if bench:
            wait(1.5)
            if not pwm_varied:
                raise RuntimeError('Did not see four active physical PWM outputs')
        else:
            hold=(origin[0],origin[1],origin[2]-2.5)
            wait(2,target=hold)
            command(m.MAV_CMD_DO_SET_MODE,1.,6.)
            if not wait(5,lambda:(state['HEARTBEAT'].custom_mode>>16)&255==6,target=hold):
                raise RuntimeError('Offboard mode was not accepted')
            go('hold',0.,0.,2.5)
            go('north',2.,0.,2.5)
            go('east',2.,1.5,2.5)
            go('return',0.,0.,2.5)
    report('land')
    command(m.MAV_CMD_NAV_LAND,0.,0.,0.,nan,nan,nan,0.)
    if not wait(20,lambda: not armed() and
                getattr(state.get('EXTENDED_SYS_STATE'),'landed_state',0)==m.MAV_LANDED_STATE_ON_GROUND):
        raise RuntimeError('Virtual landing or auto-disarm not confirmed')
    if bench and not wait(3,stopped):
        raise RuntimeError('Physical PWM did not return to 1000 us')
    if plan:
        report('lock',armed=False)
    report('complete',position=location(),armed=False)
except BaseException:
    if bench and can_land and armed():
        command(m.MAV_CMD_COMPONENT_ARM_DISARM,0.,21196.)
    elif can_land and armed():
        command(m.MAV_CMD_NAV_LAND,0.,0.,0.,float('nan'),float('nan'),float('nan'),0.)
        try:
            wait(15,lambda:not armed())
        except RuntimeError:
            pass
    raise
finally:
    if bench:
        pwm_console('pwm_out stop')
        time.sleep(.2)
    sock.close()
