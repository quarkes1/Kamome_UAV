"""Gazebo-only inputs for the EX2 mission. Never open live sensor devices."""
import math
import socket
import struct
import time
from kmgr import Vertical
from virtual import sensors


class Gazebo:
    def __init__(self, peer):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind(('', 14623))
        self.sock.setblocking(False)
        self.peer = (peer,14610)
        self.last = None
        self.zero = None
        self.stamp = -1

    def sample(self):
        while True:
            try:
                raw, addr = self.sock.recvfrom(256)
            except BlockingIOError:
                break
            if addr != self.peer or len(raw) != 40:
                continue
            stamp,x,y,z,az = struct.unpack('!5d',raw)
            if stamp <= self.stamp or not all(map(math.isfinite,(stamp,x,y,z,az))):
                continue
            self.stamp = stamp
            self.last = (time.monotonic(), x, y, z, az)
        if not self.last or time.monotonic()-self.last[0] > .25:
            raise RuntimeError('Gazebo pose/IMU unavailable')
        _,x,y,z,az = self.last
        if self.zero is None:
            self.zero = z
        return sensors(z-self.zero,az,x,y)


def run(plan, sim, api):
    # Reuse EX2's HIL heartbeat gate, closed-loop local estimator and watchdog.
    wait, command, m = api['wait'],api['command'],api['m']
    report, state, origin = api['report'],api['state'],api['origin']
    sim.sample()
    report('lidar',source='gazebo',camera='virtual 16x12')
    wait(1.6,target=origin)
    sim.sample()
    command(m.MAV_CMD_DO_SET_MODE,1.,6.)
    if not wait(3,lambda:state['HEARTBEAT'].custom_mode >> 16 == 6,target=origin):
        raise RuntimeError('HIL Offboard rejected')
    sim.sample()
    command(m.MAV_CMD_COMPONENT_ARM_DISARM,1.)
    if not wait(2,api['armed'],target=origin):
        raise RuntimeError('HIL arm rejected')
    start = time.monotonic()
    vertical = Vertical(plan,start)
    phase = None
    while vertical.phase != 'land':
        wait(.05,target=origin if phase is None else target)
        now = time.monotonic()
        if now-start > 18 or not api['armed']() or state['HEARTBEAT'].custom_mode >> 16 != 6:
            raise RuntimeError('HIL deadline or mode lost')
        cloud,az,tof,camera = sim.sample()
        if not cloud or not camera:
            raise RuntimeError('Simulated sensor stream missing')
        ref = vertical.step(now, origin[2]-api['location']()[2], tof-.16, az,
                            velocity_up=-state['LOCAL_POSITION_NED'].vz)
        target = (origin[0],origin[1],origin[2]-ref)
        if phase != vertical.phase:
            phase = vertical.phase
            report(phase,height=vertical.h, lidar_points=len(cloud), camera_bytes=len(camera))
    if not api['pwm_varied']:
        raise RuntimeError('No active outputs in HIL')
