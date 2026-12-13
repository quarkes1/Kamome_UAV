#!/usr/bin/env python3
"""Keep a single owner of the PX4 USB serial port on Jetson."""
import json
import os
import selectors
import socket
import sys
import time
import glob

os.environ['MAVLINK20'] = '1'
from pymavlink import mavutil

host_ip = sys.argv[1]
host = (host_ip, 14610)
controller = ('127.0.0.1', 14622)
ports = glob.glob('/dev/serial/by-id/*NxtPX4*')
if len(ports) != 1:
    sys.exit(f'Expected one NxtPX4 USB serial port, found {len(ports)}')
link = mavutil.mavlink_connection(ports[0], baud=115200)
parser = mavutil.mavlink.MAVLink(None)
parser.robust_parsing = True
udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
udp.bind(('0.0.0.0', 14621))
sel = selectors.DefaultSelector()
sel.register(udp, selectors.EVENT_READ)
sel.register(link.port.fileno(), selectors.EVENT_READ)
print(json.dumps({'usb_serial':ports[0], 'relay_port':14621}), flush=True)
counts = {}
report = time.monotonic()+3
try:
    while True:
        for key, _ in sel.select(.3):
            if key.fileobj is udp:
                raw, addr = udp.recvfrom(65535)
                if addr in (host, controller):
                    link.write(raw)
                continue
            raw = link.recv(4096)
            for msg in parser.parse_buffer(raw) or ():
                kind = msg.get_type()
                if kind == 'BAD_DATA':
                    continue
                packet = bytes(msg.get_msgbuf())
                udp.sendto(packet, host)
                udp.sendto(packet, controller)
                counts[kind] = counts.get(kind, 0)+1
        if time.monotonic() >= report:
            print(json.dumps({'mavlink':counts}), flush=True)
            report += 3
finally:
    link.close()
