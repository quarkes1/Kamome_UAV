#!/bin/bash
set -eo pipefail
cd "$HOME/uav"
source ros_ws/install/setup.bash
mkdir -p lio_ws
cd lio_ws
src=src/fast_lio
test -f "$src/include/ikd-Tree/ikd_Tree.cpp"
# Jazzy needs C++17. This upstream revision uses tf2_ros directly, not pcl_ros.
sed -i 's/c++14/c++17/g;s/CXX_STANDARD 14/CXX_STANDARD 17/;s/pcl_ros/tf2_ros/g;s/ -O3/ -O1/g' "$src/CMakeLists.txt"
mkdir -p "$src/Log" "$src/PCD"
export CMAKE_BUILD_PARALLEL_LEVEL=1 MAKEFLAGS=-j1
colcon build --executor sequential --packages-select fast_lio --cmake-args -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS_RELEASE="-O1 -DNDEBUG" -DBUILD_TESTING=OFF
