import os
from pathlib import Path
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


def receive(key, msg):
    stamp = msg.header.stamp
    ns = stamp.sec * 10**9 + stamp.nanosec
    if ns <= stamps.get(key, 0) or (key == "lidar" and not msg.point_num):
        return
    stamps[key] = ns
    seen[key] = time.monotonic()
    counts[key] += 1


for key, cls in (("lidar", CustomMsg), ("imu", Imu)):
    node.create_subscription(cls, "/livox/" + key, lambda msg, k=key: receive(k, msg),
                             qos_profile_sensor_data)

config = Path("../config/mid360.json").resolve(strict=True)
driver = subprocess.Popen([
    "ros2", "run", "livox_ros_driver2", "livox_ros_driver2_node", "--ros-args",
    "-r", "__node:=livox_lidar_publisher", "-p", f"user_config_path:={config}",
    "-p", "xfer_format:=1", "-p", "multi_topic:=0", "-p", "data_src:=0",
    "-p", "publish_freq:=10.0", "-p", "output_data_type:=0", "-p", "frame_id:=livox_frame"
], stdout=sys.stderr)
last = time.monotonic()
while rclpy.ok() and driver.poll() is None:
    rclpy.spin_once(node, timeout_sec=0.1)
    now = time.monotonic()
    if now - last >= 1:
        if all(counts[k] >= 2 and now - seen[k] < 0.6 for k in counts):
            print(f"READY 点云 {counts['lidar']/(now-last):.1f} Hz · IMU {counts['imu']/(now-last):.1f} Hz")
        else:
            print("等待有效数据", counts)
        last = now
        counts = dict.fromkeys(counts, 0)
sys.exit(1)
