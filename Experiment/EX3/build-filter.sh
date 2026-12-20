#!/bin/bash
set -eo pipefail
cd "$HOME/uav"
source ros_ws/install/setup.bash
mkdir -p lio_filter_ws/src
test ! -e lio_filter_ws/src/fast_lio || exit 2
cp -a lio_ws/src/fast_lio lio_filter_ws/src/
src=lio_filter_ws/src/fast_lio/src
cp Experiment/EX3/free_space.hpp "$src/"
sed -i '/^class LaserMappingNode/i #include "free_space.hpp"' "$src/laserMapping.cpp"
sed -i '/downSizeFilterSurf.filter(\*feats_down_body);/r Experiment/EX3/filter.inc' "$src/laserMapping.cpp"
grep -q 'grid.begin' "$src/laserMapping.cpp"
cd lio_filter_ws
export CMAKE_BUILD_PARALLEL_LEVEL=1 MAKEFLAGS=-j1
colcon build --executor sequential --packages-select fast_lio --cmake-args -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_FLAGS_RELEASE="-O1 -DNDEBUG" -DBUILD_TESTING=OFF
