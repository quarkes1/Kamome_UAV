#!/usr/bin/env python3
"""Measure real Livox data on Jetson alongside both EX1 phases."""
import json
from pathlib import Path
import signal
import subprocess
import sys
import time

import rclpy
from ament_index_python.packages import get_package_prefix
from livox_ros_driver2.msg import CustomMsg
from rclpy.qos import qos_profile_sensor_data
from rclpy.serialization import deserialize_message
from sensor_msgs.msg import Imu

def stop(*_):
    raise KeyboardInterrupt

signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
signal.signal(signal.SIGHUP, stop)
rclpy.init(signal_handler_options=rclpy.signals.SignalHandlerOptions.NO)
node = rclpy.create_node('ex1_livox_probe')
driver = None
cloud = imu = points = 0

def sample_cloud(raw):
    global cloud, points
    cloud += 1
    if cloud % 10 == 1:
        points = deserialize_message(raw, CustomMsg).point_num

def sample_imu(_):
    global imu
    imu += 1

try:
    due = time.monotonic()+2
    while not node.count_publishers('/livox/lidar') and time.monotonic() < due:
        rclpy.spin_once(node, timeout_sec=.1)
    if not node.count_publishers('/livox/lidar'):
        prefix = Path(get_package_prefix('livox_ros_driver2'))
        binary = prefix/'lib/livox_ros_driver2/livox_ros_driver2_node'
        config = Path.home()/'uav/config/mid360.json'
        if '--wait-network' in sys.argv[1:]:
            lidars = json.loads(config.read_text())['lidar_configs']
            for lidar in lidars:
                deadline = time.monotonic()+190
                while subprocess.run(['ping','-c','1','-W','1',lidar['ip']],
                                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL).returncode:
                    if time.monotonic()>=deadline:
                        raise RuntimeError(f"MID-360 unavailable at {lidar['ip']}")
                    time.sleep(1)
        driver = subprocess.Popen([
            str(binary), '--ros-args', '-r', '__node:=ex1_livox',
            '-p', f'user_config_path:={config}', '-p', 'xfer_format:=1',
            '-p', 'publish_freq:=10.0', '-p', 'frame_id:=livox_frame',
        ], stdin=subprocess.DEVNULL)
    node.create_subscription(CustomMsg, '/livox/lidar', sample_cloud, qos_profile_sensor_data, raw=True)
    node.create_subscription(Imu, '/livox/imu', sample_imu, qos_profile_sensor_data, raw=True)
    start = time.monotonic()
    old_cloud = old_imu = 0
    while True:
        if driver is not None and driver.poll() not in (None, 0):
            raise RuntimeError('Livox driver exited')
        rclpy.spin_once(node, timeout_sec=.1)
        now = time.monotonic()
        if now-start >= 3:
            print(json.dumps({'lidar_frames':cloud,'imu_msgs':imu,'points_sample':points,
                              'lidar_hz':round((cloud-old_cloud)/(now-start),2),
                              'imu_hz':round((imu-old_imu)/(now-start),2)}), flush=True)
            start, old_cloud, old_imu = now, cloud, imu
except KeyboardInterrupt:
    pass
finally:
    if driver is not None and driver.poll() is None:
        driver.terminate()
        try:
            driver.wait(timeout=5)
        except subprocess.TimeoutExpired:
            driver.kill()
            driver.wait(timeout=2)
    node.destroy_node()
    rclpy.try_shutdown()
