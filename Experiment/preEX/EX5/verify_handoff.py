"""Onboard EX5 supervisor regression, fake sensors/clock, no device or ROS access."""
from types import SimpleNamespace as NS
import contextlib
import io
import struct
import tempfile
from pathlib import Path
from unittest.mock import Mock,patch
import flight
from test_brake import PLAN,scene

class End(Exception):
    pass

def verify(initial_high=False):
    node=Mock()
    subs={}
    def subscribe(_,topic,callback,*args,**kwargs):
        subs[topic]=callback
    node.create_subscription.side_effect=subscribe
    connection=Mock()
    driver=Mock()
    driver.poll.return_value=None
    t=0
    queue=[]
    connection.recv_match.side_effect=lambda **kw: queue.pop(0) if queue else None
    def msg(kind,**fields):
        queue.append(NS(get_type=lambda:kind,get_srcComponent=lambda:1,get_srcSystem=lambda:1,**fields))
    def spin(*args,**kw):
        nonlocal t
        t+=1
        if t>95:
            raise End
        # 0.1 s per tick. 0.9 s from SA high to first armed heartbeat.
        sa=initial_high or t>=47
        msg('HEARTBEAT',base_mode=128 if t>=56 else 0,custom_mode=2<<16,autopilot=flight.m.MAV_AUTOPILOT_PX4)
        msg('EXTENDED_SYS_STATE',landed_state=1)
        msg('LOCAL_POSITION_NED',x=0.,y=0.,z=0.,vx=0.,vy=0.,vz=0.)
        msg('RC_CHANNELS',chancount=16,**{f'chan{i}_raw':2000 if i==5 and sa else 999 for i in range(1,10)})
        msg('ESTIMATOR_STATUS',flags=431)
        msg('ATTITUDE',roll=0.,pitch=0.,yaw=0.,rollspeed=0.,pitchspeed=0.,yawspeed=0.)
        msg('DISTANCE_SENSOR',orientation=25,current_distance=16)
        msg('BATTERY_STATUS',voltages=[22750],id=0,charge_state=0,current_battery=0)
        stamp=NS(sec=t//10,nanosec=t%10*100000000)
        hdr=NS(stamp=stamp,frame_id='camera_init')
        subs['/livox/lidar'](struct.pack('<III',0,stamp.sec,stamp.nanosec))
        subs['/livox/imu'](NS(header=hdr,linear_acceleration=NS(x=0.,y=0.,z=1.)))
        pose=NS(position=NS(x=0.,y=0.,z=0.),orientation=NS(w=1.,x=0.,y=0.,z=0.))
        subs['/Odometry'](NS(header=hdr,child_frame_id='body',pose=NS(pose=pose)))
        if t<=56:
            assert not connection.mav.method_calls
    ros=Mock()
    ros.create_node.return_value=node
    ros.spin_once.side_effect=spin
    trace=io.StringIO()
    with tempfile.TemporaryDirectory() as tmp, patch.object(Path,'home',return_value=Path(tmp)), \
         patch.multiple(flight,clock=lambda:t*.1+10,rclpy=ros,driver=driver,create=True,
                        glob=NS(glob=lambda _:['mock']),subprocess=NS(run=lambda *a,**k:NS(returncode=1)),
                        unpack=lambda _:scene(), ExternalVision=lambda:NS(forward=lambda *a:True),
                        mavutil=NS(mavlink_connection=lambda *a,**k:connection)),contextlib.redirect_stdout(trace):
        try:
            flight.run(PLAN)
        except End:
            pass
    lines=trace.getvalue().splitlines()
    if initial_high:
        assert not connection.mav.method_calls and not any('允许 SD' in x for x in lines)
    else:
        assert any('允许 SD' in x for x in lines),lines[-4:]
        assert any('等待 PX4 确认解锁' in x for x in lines)
        assert all(name=='set_position_target_local_ned_send' and args[4]==0xDC7 and not any(args[5:])
                   for name,args,_ in connection.mav.method_calls)
        assert connection.mav.method_calls
    print('initial_high',initial_high,'mock zero setpoints',len(connection.mav.method_calls),'OK')

if __name__=='__main__':
    verify()
    verify(True)
