#!/usr/bin/env python3
"""Read a complete MAVLink parameter snapshot from the Jetson USB link."""
import glob
import json
import os
import sys
import time

os.environ['MAVLINK20'] = '1'
from pymavlink import mavutil

m = mavutil.mavlink
ports = glob.glob('/dev/serial/by-id/*NxtPX4*')
if len(ports) != 1:
    sys.exit('Expected one NxtPX4 USB device')
link = mavutil.mavlink_connection(ports[0], baud=115200, source_system=254, source_component=190)
try:
    link.mav.heartbeat_send(m.MAV_TYPE_GCS, m.MAV_AUTOPILOT_INVALID, 0, 0, m.MAV_STATE_ACTIVE)
    hb = link.recv_match(type='HEARTBEAT', timeout=6, blocking=True)
    if not hb or hb.autopilot != m.MAV_AUTOPILOT_PX4 or hb.base_mode & m.MAV_MODE_FLAG_SAFETY_ARMED:
        sys.exit('Expected a disarmed PX4 heartbeat')
    target = (hb.get_srcSystem(), hb.get_srcComponent())
    link.mav.param_request_list_send(*target)
    params = {}
    expected = None
    for round_no in range(4):
        deadline = time.monotonic() + (25 if round_no == 0 else 8)
        while time.monotonic() < deadline:
            msg = link.recv_match(type='PARAM_VALUE', timeout=.25, blocking=True)
            if not msg or (msg.get_srcSystem(), msg.get_srcComponent()) != target:
                continue
            if expected is None:
                expected = msg.param_count
            if msg.param_count != expected:
                sys.exit('Parameter table changed during read')
            if 0 <= msg.param_index < expected:
                packet = msg.get_msgbuf()
                offset = 10 if packet[0] == 0xfd else 6
                # Read the original bytes, including integer parameters carried in the float field.
                value = bytes(packet[offset:offset + 4]).hex()
                params[msg.param_index] = (msg.param_id, msg.param_type, value)
            if len(params) == expected:
                break
        if expected and len(params) == expected:
            break
        if expected is None:
            link.mav.param_request_list_send(*target)
        else:
            for index in sorted(set(range(expected)) - params.keys()):
                link.mav.param_request_read_send(*target, b'', index)
    if not expected or len(params) != expected:
        sys.exit(f'Incomplete backup: {len(params)}/{expected}')
    if len({item[0] for item in params.values()}) != expected:
        sys.exit('Duplicate parameter name')
    print(json.dumps({'count': expected, 'parameters': sorted(params.values())}, indent=2))
finally:
    link.close()
