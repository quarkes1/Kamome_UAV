#!/bin/bash
set -eo pipefail
cd "$HOME/uav/taskmgr"
test "$(curl -fsS --unix-socket "$XDG_RUNTIME_DIR/uav-taskmgr/control.sock" http://localhost/status|python3 -c 'import json,sys;print(json.load(sys.stdin)["state"])')" = idle
systemd-run --user --wait --pipe --collect --working-directory="$PWD" -p RuntimeMaxSec=150 -p KillMode=control-group bash -ec '
source ../lio_filter_ws/install/setup.bash
source ../lidar_clock_ws/install/local_setup.bash
export ROS_DOMAIN_ID=161 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
KAMOME_FREE_SPACE=1 python3 -u worker.py lio >../temp/kmgr/ab-filter.log 2>&1 &
ros2 run fast_lio fastlio_mapping --ros-args -r __node:=baseline -r /Odometry:=/reference --params-file ../Experiment/EX3/mid360.yaml >../temp/kmgr/ab-base.log 2>&1 &
exec python3 -u ../Experiment/EX3/compare.py
'
