#!/bin/bash
set -eo pipefail
cd "$HOME/uav"
source /opt/ros/jazzy/setup.bash
orig=ros_ws/src/livox_ros_driver2
test "$(git -C "$orig" rev-parse HEAD)" = 13eb05e4e6dd7a765b934d0c5fd6236676a57b49
mkdir -p lidar_clock_ws/src
src=lidar_clock_ws/src/livox_ros_driver2
test ! -e "$src"
cp -a "$orig" "$src"
cp "$src/package_ROS2.xml" "$src/package.xml"
mkdir -p "$src/launch"
cp -r "$src/launch_ROS2/." "$src/launch/"
python3 - "$src/src/comm" <<'PY'
from pathlib import Path
import sys
d=Path(sys.argv[1])
p=d/'pub_handler.cpp'
s=p.read_text()
old='return std::chrono::high_resolution_clock::now().time_since_epoch().count();'
assert s.count(old)==1
s=s.replace(old,'''// Anchor once for both point packets and IMU. Never follow wall-clock steps.
  using namespace std::chrono;
  static const auto offset = duration_cast<nanoseconds>(system_clock::now().time_since_epoch())
                           - duration_cast<nanoseconds>(steady_clock::now().time_since_epoch());
  return (offset + duration_cast<nanoseconds>(steady_clock::now().time_since_epoch())).count();''')
p.write_text(s.replace('std::chrono::high_resolution_clock','std::chrono::steady_clock'))
p=d/'pub_handler.h'
p.write_text(p.read_text().replace('std::chrono::high_resolution_clock','std::chrono::steady_clock'))
PY
cd lidar_clock_ws
export CMAKE_BUILD_PARALLEL_LEVEL=2 MAKEFLAGS=-j2
colcon build --packages-select livox_ros_driver2 --cmake-args -DROS_EDITION=ROS2 -DDISTRO_ROS=jazzy
