"""Listen for a deliberate ground reset while the mission is paused."""
import glob
import os
import subprocess
import time


class Recovery:
    def __init__(self):
        self.reset()

    def reset(self):
        self.previous = None
        self.cycles = 0
        self.final_low = None

    def rc(self, now, eligible, high, low, armed):
        if not eligible or not (high or low):
            self.reset()
            return
        if high and self.previous is False and self.cycles < 2:
            self.cycles += 1
            self.final_low = None
        if low and self.previous is True and self.cycles == 2:
            self.final_low = now
        if self.previous is None and (high or armed):
            return
        self.previous = high

    def done(self, armed, heartbeat_time):
        return (self.final_low is not None and self.previous is False and not armed
                and heartbeat_time > self.final_low)


def listen():
    os.environ['MAVLINK20'] = '1'
    from pymavlink import mavutil

    ports = glob.glob('/dev/serial/by-id/*NxtPX4*')
    if len(ports) != 1 or subprocess.run(['fuser', '-s', ports[0]]).returncode != 1:
        return 2
    link = mavutil.mavlink_connection(ports[0], baud=115200)
    gate = Recovery()
    state = {}
    previous_rc_ms = None
    previous_rc_rx = None
    try:
        link.port.exclusive = True
        while True:
            msg = link.recv_match(blocking=True, timeout=.1)
            now = time.monotonic()
            if msg is not None and (msg.get_srcSystem(), msg.get_srcComponent()) == (1, 1):
                kind = msg.get_type()
                if kind == 'RC_CHANNELS' and msg.time_boot_ms == previous_rc_ms:
                    kind = None
                if kind in ('HEARTBEAT', 'EXTENDED_SYS_STATE', 'RC_CHANNELS'):
                    state[kind] = (now, msg)
            else:
                kind = None
            if any(k not in state or now-state[k][0] >= age for k, age in
                   [('HEARTBEAT',1.6),('EXTENDED_SYS_STATE',.8),('RC_CHANNELS',.3)]):
                gate.reset()
                continue
            hb_time, hb = state['HEARTBEAT']
            rx = state['RC_CHANNELS'][1]
            ground = state['EXTENDED_SYS_STATE'][1].landed_state == 1
            armed = bool(hb.base_mode & 128)
            eligible = (ground and hb.custom_mode >> 16 == 2 and hb.autopilot == mavutil.mavlink.MAV_AUTOPILOT_PX4
                        and not hb.base_mode & mavutil.mavlink.MAV_MODE_FLAG_HIL_ENABLED and rx.chancount >= 9
                        and all(800 < getattr(rx, f'chan{i}_raw') < 1100 for i in (3,6,7,8,9)))
            if not eligible:
                gate.reset()
            if kind == 'RC_CHANNELS' and rx.time_boot_ms != previous_rc_ms:
                if (previous_rc_ms is not None and
                        (not 0 < rx.time_boot_ms-previous_rc_ms < 300 or now-previous_rc_rx >= .3)):
                    gate.reset()
                previous_rc_ms, previous_rc_rx = rx.time_boot_ms, now
                gate.rc(now, eligible, 1900 < rx.chan5_raw < 2200, 800 < rx.chan5_raw < 1100, armed)
            if eligible and gate.done(armed, hb_time):
                return 0
    finally:
        link.close()


if __name__ == '__main__':
    raise SystemExit(listen())
