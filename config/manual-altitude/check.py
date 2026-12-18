#!/usr/bin/env python3
"""Check manual Altitude deadzone and speed limits against the isolated x500 SITL."""
import os
import time

os.environ["MAVLINK20"] = "1"
from gz.msgs10.pose_v_pb2 import Pose_V
from gz.transport13 import Node
from pymavlink import mavutil

m = mavutil.mavlink
target = (5, 1)
link = mavutil.mavlink_connection("udpin:127.0.0.1:14544", source_system=245,
                                  source_component=m.MAV_COMP_ID_MISSIONPLANNER)
node = Node()
pose = None
base_z = None
heartbeat = None
last_mode = None
last_gcs = 0.0
last_status = None
started = time.monotonic()
throttle = 1000
switches = [1000] * 5
rc_enabled = True
stream_enabled = False


def log(message):
    print(f"{time.monotonic() - started:6.1f} {message}", flush=True)


def receive_pose(message):
    global pose
    for entity in message.pose:
        if entity.name == "x500_4":
            pose = entity.position.z
            break


def mode():
    if heartbeat is None:
        return None
    return (bool(heartbeat.base_mode & m.MAV_MODE_FLAG_SAFETY_ARMED),
            heartbeat.custom_mode >> 16 & 255, heartbeat.custom_mode >> 24 & 255)


def step():
    global heartbeat, last_mode, last_gcs, last_status
    now = time.monotonic()
    if now - last_gcs > 0.8:
        link.mav.heartbeat_send(m.MAV_TYPE_GCS, m.MAV_AUTOPILOT_INVALID, 0, 0, m.MAV_STATE_ACTIVE)
        last_gcs = now
    if stream_enabled:
        link.mav.set_attitude_target_send(0, *target, 7, [1, 0, 0, 0], 0, 0, 0, 0.5)
    if rc_enabled:
        link.mav.rc_channels_override_send(*target, 1500, 1500, throttle, 1500,
                                       *switches, *([1500] * 7), 65535, 65535)
    while (msg := link.recv_match()) is not None:
        if (msg.get_srcSystem(), msg.get_srcComponent()) != target:
            continue
        kind = msg.get_type()
        if kind == "HEARTBEAT":
            heartbeat = msg
            if mode() != last_mode:
                last_mode = mode()
                log(f"armed/main/sub={last_mode}, Gazebo height={height()}")
        elif kind == "STATUSTEXT" and msg.text != last_status:
            last_status = msg.text
            log(f"PX4: {msg.text}")
    time.sleep(0.05)


def wait(seconds, condition=None):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        step()
        if condition is not None and condition():
            return True
    return condition is None


def set_switch(index, state):
    switches[index] = 2000 if state else 1000
    log(f"CH{index + 5}={switches[index]}")


def height():
    return None if pose is None or base_z is None else round(pose - base_z, 3)


def sample_height(seconds):
    samples = []
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        step()
        if height() is not None:
            samples.append((time.monotonic(), height()))
    return samples


def main():
    global base_z, throttle, rc_enabled, stream_enabled
    node.subscribe(Pose_V, "/world/default/dynamic_pose/info", receive_pose)
    assert wait(25, lambda: pose is not None and mode() is not None)
    base_z = pose
    assert wait(12, lambda: mode()[1] == 2), "Altitude mode did not select"
    wait(10)
    set_switch(0, True)
    assert wait(8, lambda: mode() == (True, 2, 0)), "Unable to arm"
    if os.getenv("TEST_RC_LOSS") == "1":
        throttle = 2000
        assert wait(22, lambda: height() > 3)
        throttle = 1500
        stream_enabled = True
        assert not wait(2, lambda: mode() != (True, 2, 0)), "Stream took manual control"
        stream_enabled = False
        assert not wait(3, lambda: mode() != (True, 2, 0)), "Manual failed without Jetson"
        log("Manual control without Jetson confirmed; cutting RC")
        rc_enabled = False
        assert wait(4, lambda: mode() == (True, 4, 6)), "No forced landing on RC timeout"
        rc_enabled = True
        throttle = 1000
        assert wait(35, lambda: not mode()[0]), "RC recovery cancelled landing"
        assert abs(height()) < 0.15, "Airborne disarm"
        set_switch(0, False)
        wait(1)
        set_switch(0, True)
        assert not wait(2, lambda: mode()[0]), "First SA bypassed lock"
        set_switch(0, False)
        wait(1)
        set_switch(0, True)
        assert wait(6, lambda: mode()[0]), "Second SA failed"
        set_switch(0, False)
        assert wait(4, lambda: not mode()[0])
        log("Manual RC loss, forced landing and double SA passed")
        return
    assert not wait(14, lambda: not mode()[0]), "Unexpected preflight timeout"
    log("Still armed after 14 s")
    set_switch(4, True)
    wait(1.2)
    set_switch(4, False)
    wait(1.4)
    assert mode()[0], "Short SE press stopped motors"
    set_switch(4, True)
    assert not wait(1.6, lambda: not mode()[0])
    assert wait(2, lambda: not mode()[0]), "SE stop failed"
    set_switch(4, False)
    wait(1)
    assert not mode()[0]
    def cycle():
        set_switch(0, False)
        wait(0.5)
        set_switch(0, True)
        wait(1.3)
    cycle()
    assert not mode()[0], "One SA cycle bypassed latch"
    set_switch(1, True)
    wait(0.5)
    set_switch(1, False)
    wait(0.5)
    cycle()
    assert not mode()[0], "Invalid SB did not reset count"
    cycle()
    assert mode()[0], "Two valid SA cycles failed"
    throttle = 1850
    assert not wait(3, lambda: height() > 0.08), "Takeoff inside the +70 deadzone"
    throttle = 2000
    assert wait(18, lambda: height() >= 1.0), "Full up failed to take off"
    up = sample_height(3)
    up_speed = (up[-1][1] - up[0][1]) / (up[-1][0] - up[0][0])
    throttle = 1500
    wait(2)
    hold = sample_height(5)
    drift = max(z for _, z in hold) - min(z for _, z in hold)
    for edge in (1150, 1850):
        throttle = edge
        wait(1)
        boundary = sample_height(4)
        spread = max(z for _, z in boundary) - min(z for _, z in boundary)
        log(f"CH3={edge} us, height spread={spread:.3f} m")
        assert spread < 0.15, "Height departed inside the deadzone"
    throttle = 1000
    wait(1)
    down = sample_height(2)
    down_speed = (down[0][1] - down[-1][1]) / (down[-1][0] - down[0][0])
    log(f"full up={up_speed:.3f} m/s, center height spread={drift:.3f} m, full down={down_speed:.3f} m/s")
    assert 0.30 <= up_speed <= 0.62 and 0.28 <= down_speed <= 0.62
    assert drift < 0.12
    assert wait(20, lambda: height() < 0.08)
    assert not wait(7, lambda: not mode()[0] or mode()[1] != 2 or height() > 0.12), "Manual landing lost idle"
    log("Remained armed for 7 s after crossing 8 cm on descent")
    set_switch(0, False)
    assert wait(4, lambda: not mode()[0]), "SA failed to disarm on ground"
    wait(1)
    set_switch(0, True)
    assert wait(5, lambda: mode()[0])
    throttle = 2000
    assert wait(15, lambda: height() > 2)
    set_switch(4, True)
    assert wait(3.5, lambda: not mode()[0]), "Airborne SE failed"
    log("Airborne emergency stop passed")
    log("Altitude takeoff, hold, descent and ground disarm passed")


if __name__ == "__main__":
    main()
