#!/usr/bin/env bash
set -eo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
here="$root/Experiment/landmark/search"
stage=$(bash Experiment/preEX/EX6/ex6.sh check |tail -1|cut -d' ' -f2)
echo "$stage"
python3 "$here/sim.py" "$stage" "$@"
printf 'lidar_init();takeoff(0.8m);hold(3s);altitude_to(1.45m);hold(1s);land();wait_for_lock();\n' > "$stage/missions/sim-only.kmgr"
export GZ_IP=127.0.0.1 PYTHONPATH="$here:$root/temp/visionlib" KAMOME_KLOG="$stage/search.klog"
"$stage/ptaskmgr" --sitl "$stage/missions/sim-only.kmgr"
