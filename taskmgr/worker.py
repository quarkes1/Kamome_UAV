import os
import math
from pathlib import Path
import struct
import subprocess
import sys
import time

if sys.argv[1] == "check":
    while True:
        print(f"READY 系统负载 {os.getloadavg()[0]:.2f} · 自检心跳正常")
        time.sleep(1)

import rclpy
from rclpy.qos import qos_profile_sensor_data
from livox_ros_driver2.msg import CustomMsg
from sensor_msgs.msg import Imu

rclpy.init()
node = rclpy.create_node("taskmgr_monitor")
seen = {}
stamps = {}
counts = {"lidar": 0, "imu": 0}
latest = None


def sample_stamp(key, payload):
    # ROS 2 CDR encapsulation identifies the endianness. Alignment starts
    # after the four-byte encapsulation header.
    if len(payload) < 16:
        return 0
    byte_order = {b"\x00\x00": ">", b"\x00\x01": "<"}.get(payload[:2])
    if byte_order is None:
        return 0
    seconds, nanoseconds, frame_id_size = struct.unpack_from(byte_order + "iII", payload, 4)
    header_end = 16 + frame_id_size
    if seconds < 0 or nanoseconds >= 10**9 or not 16 < header_end <= len(payload):
        return 0
    if payload[header_end - 1] != 0:
        return 0
    if key == "lidar":
        # CustomMsg stores uint64 timebase and uint32 point_num after Header.
        timebase_offset = 4 + ((header_end - 4 + 7) & ~7)
        if timebase_offset + 12 > len(payload):
            return 0
        point_num, = struct.unpack_from(byte_order + "I", payload, timebase_offset + 8)
        if not point_num:
            return 0
    return seconds * 10**9 + nanoseconds


def receive(key, payload):
    ns = sample_stamp(key, payload)
    if ns <= stamps.get(key, 0):
        return
    stamps[key] = ns
    seen[key] = time.monotonic()
    counts[key] += 1
    if key == 'lidar' and sys.argv[1]=='lio':
        global latest
        latest = payload


for key, cls in (("lidar", CustomMsg), ("imu", Imu)):
    # Avoid converting the whole point cloud to Python objects. This lets
    # the same executor keep up with the faster IMU topic.
    node.create_subscription(cls, "/livox/" + key, lambda msg, k=key: receive(k, msg),
                             qos_profile_sensor_data, raw=True)

config = Path("../config/mid360.json").resolve(strict=True)
driver = subprocess.Popen([
    "ros2", "run", "livox_ros_driver2", "livox_ros_driver2_node", "--ros-args",
    "-r", "__node:=livox_lidar_publisher", "-p", f"user_config_path:={config}",
    "-p", "xfer_format:=1", "-p", "multi_topic:=0", "-p", "data_src:=0",
    "-p", "publish_freq:=10.0", "-p", "output_data_type:=0", "-p", "frame_id:=livox_frame"
], stdout=sys.stderr)
mapper = None
if sys.argv[1] == "lio":
    from nav_msgs.msg import Odometry
    from klog import Recorder, lio_pose
    from cloud import unpack
    runtime = Path(os.environ.get('XDG_RUNTIME_DIR',f'/run/user/{os.getuid()}'))
    live = Recorder(runtime/'uav-taskmgr/lidar.frame',live=True)
    def odometry(msg):
        stamp = msg.header.stamp.sec*10**9 + msg.header.stamp.nanosec
        pos = msg.pose.pose.position
        q = msg.pose.pose.orientation
        if (stamp > stamps.get('lio',0) and all(map(math.isfinite,(pos.x,pos.y,pos.z)))
                and .98 < math.hypot(q.x,q.y,q.z,q.w) < 1.02):
            stamps['lio'] = stamp
            seen['lio'] = time.monotonic()
            counts['lio'] += 1
            if latest is not None and abs(stamp-stamps['lidar']) < 200_000_000:
                position,yaw,roll,pitch = lio_pose(pos,q)
                try:
                    live.push(time.monotonic(),position,yaw,unpack(latest),'lio',roll,pitch)
                except ValueError as exc:
                    print(f'无效预览帧 {exc}',flush=True)
    counts['lio'] = 0
    node.create_subscription(Odometry, '/Odometry', odometry, qos_profile_sensor_data)
    mapper = subprocess.Popen(['ros2','run','fast_lio','fastlio_mapping','--ros-args',
                               '--params-file',str(Path('../Experiment/EX3/mid360.yaml').resolve(strict=True))],
                              stdout=sys.stderr)

last = time.monotonic()
while rclpy.ok() and driver.poll() is None and (mapper is None or mapper.poll() is None):
    rclpy.spin_once(node, timeout_sec=0.1)
    now = time.monotonic()
    if now - last >= 1:
        if all(counts[k] >= 2 and now - seen[k] < 0.6 for k in counts):
            extra = f" · LIO {counts['lio']/(now-last):.1f} Hz" if mapper else ""
            print(f"READY 点云 {counts['lidar']/(now-last):.1f} Hz · IMU {counts['imu']/(now-last):.1f} Hz{extra}")
        else:
            print("等待有效数据", counts)
        last = now
        counts = dict.fromkeys(counts, 0)
sys.exit(1)
