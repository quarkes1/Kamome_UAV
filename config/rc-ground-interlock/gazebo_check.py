#!/usr/bin/env python3
"""Exercise the interlock and companion loss against the isolated x500 SITL."""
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
local = local_vz = yaw = None
ack = None
last_mode = None
last_gcs = 0.0
last_status = None
started = time.monotonic()
rc_enabled = False
vision_enabled = True
goal = None
landed_state = None
switches = [1000] * 5
trace = []


def log(message):
    print(f"{time.monotonic() - started:6.1f} {message}", flush=True)


def receive_pose(message):
    global pose
    for entity in message.pose:
        if entity.name == "x500_4":
            p = entity.position
            pose = (p.y, p.x, -p.z, time.monotonic())
            break


def mode():
    if heartbeat is None:
        return None
    return (bool(heartbeat.base_mode & m.MAV_MODE_FLAG_SAFETY_ARMED),
            heartbeat.custom_mode >> 16 & 255, heartbeat.custom_mode >> 24 & 255)


def step():
    global heartbeat, local, local_vz, ack, last_mode, last_gcs, last_status
    now = time.monotonic()
    if now - last_gcs > 0.8:
        link.mav.heartbeat_send(m.MAV_TYPE_GCS, m.MAV_AUTOPILOT_INVALID, 0, 0, m.MAV_STATE_ACTIVE)
        last_gcs = now
    if rc_enabled:
        link.mav.rc_channels_override_send(*target, 1500, 1500, 1000, 1500,
                                       *switches, *([1500] * 7), 65535, 65535)
    if vision_enabled and pose and now - pose[3] < 0.3:
        link.mav.vision_position_estimate_send(int(time.time() * 1e6), *pose[:3], 0, 0, 0,
                                               [0.01] * 21, 0)
    if goal == "ground":
        link.mav.set_position_target_local_ned_send(0, *target, m.MAV_FRAME_LOCAL_NED,
                                                    0xDC7, *([0.0] * 11))
    elif goal is not None and len(goal) == 4:
        link.mav.set_position_target_local_ned_send(0, *target, m.MAV_FRAME_LOCAL_NED,
                                                    0x9F8, *goal[:3], *([0.0]*6), goal[3], 0.)
    elif goal is not None:
        link.mav.set_position_target_local_ned_send(0, *target, m.MAV_FRAME_LOCAL_NED,
                                                    0xDF8, *goal, *([0.0] * 8))
    while (msg := link.recv_match()) is not None:
        if (msg.get_srcSystem(), msg.get_srcComponent()) != target:
            continue
        kind = msg.get_type()
        if kind == "HEARTBEAT":
            heartbeat = msg
            if mode() != last_mode:
                last_mode = mode()
                trace.append(last_mode)
                log(f"armed/main/sub={last_mode}, Gazebo height={height()}")
        elif kind == "EXTENDED_SYS_STATE":
            global landed_state
            landed_state = msg.landed_state
        elif kind == "ATTITUDE":
            global yaw
            yaw = msg.yaw
        elif kind == "LOCAL_POSITION_NED":
            local = (msg.x, msg.y, msg.z)
            local_vz = msg.vz
        elif kind == "COMMAND_ACK":
            ack = msg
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
    return None if pose is None or base_z is None else round(base_z - pose[2], 3)


def request_arm():
    link.mav.command_long_send(*target, m.MAV_CMD_COMPONENT_ARM_DISARM, 0, 1, 0, 0, 0, 0, 0, 0)


def arming_checks():
    request_arm()
    assert wait(4, lambda: ack is not None and ack.command == m.MAV_CMD_COMPONENT_ARM_DISARM)
    assert ack.result in (m.MAV_RESULT_DENIED, m.MAV_RESULT_TEMPORARILY_REJECTED) and not mode()[0]
    for blocker in (1, 2):
        set_switch(blocker, True)
        set_switch(0, True)
        assert not wait(2, lambda: mode()[0]), "Armed with SB or SC high"
        set_switch(blocker, False)
        assert not wait(2, lambda: mode()[0]), "Armed without a fresh SA transition"
        set_switch(0, False)
        wait(0.5)
        set_switch(0, True)
        assert wait(6, lambda: mode()[0]), "Valid switch combination failed to arm"
        set_switch(blocker, True)
        assert wait(5, lambda: not mode()[0]), "Ground interlock failed to disarm"
        set_switch(blocker, False)
        assert not wait(2, lambda: mode()[0]), "Armed when blocker returned low"
        set_switch(0, False)
        wait(0.5)
    set_switch(0, True)
    assert wait(6, lambda: mode()[0])
    set_switch(0, False)
    assert wait(5, lambda: not mode()[0])
    log("Ground interlock passed")


def flight(drop_vision, normal_land=False, lose_rc=False):
    global goal, vision_enabled, rc_enabled
    set_switch(0, False)
    set_switch(3, False)
    vision_enabled = True
    assert wait(12, lambda: mode()[1] == 7 and not mode()[0])
    wait(3)
    origin = local
    assert origin is not None
    set_switch(0, True)
    assert wait(8, lambda: mode()[0]), "Unable to arm before takeoff"
    goal = origin
    wait(1.6)
    set_switch(3, True)
    assert wait(8, lambda: mode()[1] == 6), "Offboard did not engage"
    goal = (origin[0], origin[1], origin[2] - 5.0)
    assert wait(20, lambda: height() is not None and height() > 4.6), "Did not reach test height"
    if normal_land:
        link.mav.command_long_send(*target, m.MAV_CMD_NAV_LAND, 0, 0, 0, 0, 0,
                                   float("nan"), float("nan"), float("nan"))
        assert wait(5, lambda: mode() == (True, 4, 6)), "AUTO.LAND not selected"
        goal = None
        assert wait(40, lambda: not mode()[0]), "Automatic landing did not disarm"
        assert abs(height()) < 0.15, "Disarmed above the ground"
        log("Normal AUTO.LAND disarmed on ground")
        return
    wait(2.0)
    set_switch(0, False)
    set_switch(1, True)
    assert not wait(2, lambda: not mode()[0]), "Interlock disarmed in flight"
    set_switch(1, False)
    set_switch(0, True)
    start = len(trace)
    if lose_rc:
        rc_enabled = False
    else:
        goal = None
    vision_enabled = not drop_vision
    log(f"RC loss={lose_rc}, stream loss={not lose_rc}, vision loss={drop_vision}")
    assert wait(5, lambda: mode()[0] and mode()[1:] == (4, 6)), "No landing"
    rc_enabled = True
    if not drop_vision:
        goal = (origin[0], origin[1], origin[2] - 5.0)
        set_switch(3, False)
    assert wait(50, lambda: not mode()[0]), "Landing interrupted"
    assert abs(height()) < 0.15, "Airborne disarm"
    log(f"Result landed_and_disarmed=True, height={height()}, transitions={trace[start:]}")
    goal = None
    vision_enabled = True
    set_switch(3, False)
    set_switch(0, False)
    if not wait(2, lambda: mode() == (False, 7, 0)):
        # PX4 can ignore the initial switch position on an airborne reconnect.
        # Explicitly select manual after landing before either SA cycle.
        assert not mode()[0]
        set_switch(3, True)
        wait(1)
        set_switch(3, False)
        assert wait(5, lambda: mode() == (False, 7, 0))
    wait(2)
    set_switch(0, True)
    assert not wait(2, lambda: mode()[0]), "First SA bypassed link lock"
    set_switch(0, False)
    wait(1)
    set_switch(0, True)
    assert wait(5, lambda: mode()[0]), "Double SA recovery failed"
    set_switch(0, False)
    assert wait(4, lambda: not mode()[0])
    log("Link lock double SA passed")


def main():
    global base_z, rc_enabled, goal
    set_switch(0, True)
    node.subscribe(Pose_V, "/world/default/dynamic_pose/info", receive_pose)
    assert wait(25, lambda: pose is not None and mode() is not None), "SITL or Gazebo pose unavailable"
    base_z = pose[2]
    link.mav.command_long_send(*target, m.MAV_CMD_SET_MESSAGE_INTERVAL, 0,
                               m.MAVLINK_MSG_ID_LOCAL_POSITION_NED, 100000, 0, 0, 0, 0, 0)
    assert wait(6, lambda: mode() == (False, 6, 0)), "No RC must select locked Offboard"
    log("No RC: locked Offboard")
    rc_enabled = True
    assert wait(6, lambda: mode() == (False, 7, 0)), "RC did not restore manual"
    assert not wait(3, lambda: mode()[0]), "SA high on reconnect"
    case = os.getenv("LINK_CASE")
    if case and case != "ground":
        assert case in ("stream", "both", "rc")
        wait(5)
        flight(case == "both", lose_rc=case == "rc")
        return
    set_switch(0, False)
    set_switch(3, True)
    assert wait(5, lambda: mode() == (False, 6, 0))
    set_switch(0, True)
    assert not wait(3, lambda: mode()[0]), "Armed without Offboard stream"
    goal = local
    assert goal is not None
    assert not wait(3, lambda: mode()[0]), "Stream recovery armed automatically"
    set_switch(0, False)
    wait(1)
    set_switch(0, True)
    assert not wait(2, lambda: mode()[0]), "Direct Offboard arming bypassed PX4"
    set_switch(0, False)
    set_switch(3, False)
    assert wait(6, lambda: mode() == (False, 7, 0))
    wait(1)
    set_switch(0, True)
    assert wait(5, lambda: mode()[0])
    set_switch(3, True)
    assert wait(5, lambda: mode() == (True, 6, 0)), "Healthy Offboard transfer failed"
    goal = None
    assert wait(5, lambda: mode() == (False, 6, 0)), "Offboard ground loss"
    set_switch(0, False)
    set_switch(3, False)
    assert wait(6, lambda: mode()[1] == 7)
    wait(1)
    set_switch(0, True)
    assert wait(5, lambda: mode()[0])
    set_switch(3, True)
    assert wait(5, lambda: mode() == (False, 6, 0)), "Missing stream at SD transition"
    set_switch(0, False)
    set_switch(3, False)
    assert wait(6, lambda: mode()[1] == 7)
    wait(1)
    set_switch(0, True)
    assert wait(5, lambda: mode()[0])
    rc_enabled = False
    assert wait(5, lambda: mode() == (False, 6, 0)), "Ground RC loss"
    wait(1)
    rc_enabled = True
    assert wait(6, lambda: mode() == (False, 7, 0)), "Ground RC recovery"
    assert not wait(2, lambda: mode()[0])
    set_switch(0, False)
    wait(1)
    log("Link interlocks passed")
    arming_checks()
    flight(False, normal_land=True)


if __name__ == "__main__":
    try:
        main()
    finally:
        node.unsubscribe("/world/default/dynamic_pose/info")
        link.close()
        del node
