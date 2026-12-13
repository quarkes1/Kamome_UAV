#!/usr/bin/env python3
"""Read-only inspection of HIL support and firmware identity via MAVLink."""
import glob
import os
import sys
import time
os.environ['MAVLINK20']='1'
from pymavlink import mavutil
m=mavutil.mavlink
ports=glob.glob('/dev/serial/by-id/*NxtPX4*')
if len(ports)!=1:
    sys.exit('No unique PX4 USB device')
link=mavutil.mavlink_connection(ports[0],baud=115200,source_system=254,source_component=190)
try:
    link.mav.heartbeat_send(m.MAV_TYPE_GCS,m.MAV_AUTOPILOT_INVALID,0,0,m.MAV_STATE_ACTIVE)
    hb=link.wait_heartbeat(timeout=5)
    if not hb or hb.autopilot!=m.MAV_AUTOPILOT_PX4:
        sys.exit('PX4 heartbeat missing')
    if hb.base_mode&m.MAV_MODE_FLAG_SAFETY_ARMED:
        sys.exit('PX4 armed')
    link.mav.command_long_send(1,1,m.MAV_CMD_REQUEST_MESSAGE,0,m.MAVLINK_MSG_ID_AUTOPILOT_VERSION,0,0,0,0,0,0)
    version=link.recv_match(type='AUTOPILOT_VERSION',timeout=3,blocking=True)
    if version:
        print('flight_custom_version hex:',bytes(version.flight_custom_version).hex(),
              'board_version:',version.board_version,flush=True)
    for line in ('ver all\n','pwm_out_sim status\n','param show SYS_HITL\n','param show HIL_ACT_FUNC1\n'):
        raw=line.encode()
        link.mav.serial_control_send(m.SERIAL_CONTROL_DEV_SHELL,
            m.SERIAL_CONTROL_FLAG_EXCLUSIVE|m.SERIAL_CONTROL_FLAG_RESPOND,0,0,len(raw),list(raw)+[0]*(70-len(raw)))
        deadline=time.monotonic()+1.4
        while time.monotonic()<deadline:
            data=link.recv_match(type='SERIAL_CONTROL',timeout=.2,blocking=True)
            if data and data.count:
                print(bytes(data.data[:data.count]).decode('utf-8','replace'),end='',flush=True)
finally:
    link.mav.serial_control_send(m.SERIAL_CONTROL_DEV_SHELL,0,0,0,0,[0]*70)
    link.close()
