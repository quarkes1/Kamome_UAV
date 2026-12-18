#!/usr/bin/env python3
"""Display PX4 main-pack voltage from a MAVLink UDP route or a diagnostic serial port."""
import argparse
import os
import time

os.environ.setdefault("MAVLINK20", "1")
from pymavlink import mavutil


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("endpoint", nargs="?", default="udpin:127.0.0.1:14551")
    parser.add_argument("--baud", type=int, default=115200)
    args = parser.parse_args()
    m = mavutil.mavlink
    link = mavutil.mavlink_connection(args.endpoint, baud=args.baud, source_system=247,
                                      source_component=m.MAV_COMP_ID_ONBOARD_COMPUTER)
    try:
        link.mav.heartbeat_send(m.MAV_TYPE_ONBOARD_CONTROLLER, m.MAV_AUTOPILOT_INVALID,
                                0, 0, m.MAV_STATE_ACTIVE)
        heartbeat = link.recv_match(type="HEARTBEAT", blocking=True, timeout=8)
        if not heartbeat or heartbeat.autopilot != m.MAV_AUTOPILOT_PX4:
            raise SystemExit("No PX4 heartbeat.")
        target = heartbeat.get_srcSystem(), heartbeat.get_srcComponent()
        link.mav.command_long_send(*target, m.MAV_CMD_SET_MESSAGE_INTERVAL, 0,
                                   m.MAVLINK_MSG_ID_BATTERY_STATUS, 500000, 0, 0, 0, 0, 0)
        last_sample = time.monotonic()
        while True:
            data = link.recv_match(type="BATTERY_STATUS", blocking=True, timeout=1)
            if (data and (data.get_srcSystem(), data.get_srcComponent()) == target
                    and data.id == 0):
                voltages = [v for v in data.voltages if 0 < v < 65535]
                voltages += [v for v in data.voltages_ext if 0 < v < 65535]
                if voltages:
                    last_sample = time.monotonic()
                    print(f"{sum(voltages) / 1000:.2f} V", flush=True)
            if time.monotonic() - last_sample > 4:
                raise SystemExit("No fresh battery 1 voltage.")
    finally:
        link.close()


if __name__ == "__main__":
    main()
