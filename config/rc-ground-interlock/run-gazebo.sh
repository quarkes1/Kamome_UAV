#!/usr/bin/env bash
set -euo pipefail
profile=$(cd -- "$(dirname -- "$0")" && pwd)
# Reset the estimator and world before each flight scenario.
if [[ -z ${LINK_CASE:-} ]]; then
    for scenario in ground stream both rc; do
        LINK_CASE="$scenario" bash "$profile/run-gazebo.sh"
    done
    exit 0
fi
project=$(cd -- "$profile/../.." && pwd)
px4=$project/third_party/PX4-Autopilot
build=$px4/build/px4_sitl_default
run=$(mktemp -d "$project/temp/rc-ground-interlock-run.XXXXXXXX")
export GZ_PARTITION="uav-interlock-$$" HEADLESS=1
export PX4_GZ_MODELS="$px4/Tools/simulation/gz/models"
export PX4_GZ_WORLDS="$px4/Tools/simulation/gz/worlds"
export GZ_SIM_RESOURCE_PATH="$PX4_GZ_MODELS:$PX4_GZ_WORLDS"
export GZ_SIM_SYSTEM_PLUGIN_PATH="$build/src/modules/simulation/gz_plugins"
export GZ_SIM_SERVER_CONFIG_PATH="$px4/src/modules/simulation/gz_bridge/server.config"
export PX4_SYS_AUTOSTART=4001 PX4_SIM_MODEL=gz_x500
export PX4_PARAM_COM_RC_GND_ILK=1 PX4_PARAM_COM_OBL_RC_ACT=4
export PX4_PARAM_NAV_RCL_ACT=3
export PX4_PARAM_COM_DISARM_LAND=2
export PX4_PARAM_MAN_ARM_GESTURE=0 PX4_PARAM_COM_DISARM_MAN=0
export PX4_PARAM_COM_RC_IN_MODE=0 PX4_PARAM_RC_CHAN_CNT=16 PX4_PARAM_RC_MAP_ROLL=1 PX4_PARAM_RC_MAP_PITCH=2
export PX4_PARAM_RC_MAP_THROTTLE=3 PX4_PARAM_RC_MAP_YAW=4
export PX4_PARAM_RC_MAP_FLTMODE=8 PX4_PARAM_COM_FLTMODE1=8 PX4_PARAM_COM_FLTMODE6=7
export PX4_PARAM_EKF2_GPS_CTRL=0 PX4_PARAM_EKF2_EV_CTRL=1 PX4_PARAM_EKF2_EV_DELAY=0
if [[ $LINK_CASE == kmgr ]]; then
    export PX4_PARAM_COM_FLTMODE1=1
    if [[ ${KAMOME_LIO_SIM:-0} == 1 ]]; then
        source "$project/config/local.env"
        export JETSON_HOST JETSON_SSH_KEY
    fi
fi
export PYTHONPATH="/usr/lib/python3/dist-packages${PYTHONPATH:+:$PYTHONPATH}"
# Start Gazebo explicitly so the PX4 bridge can discover its existing clock.
export PX4_GZ_STANDALONE=1 PX4_GZ_WORLD=default
cd "$run"
printf 'Logs: %s\n' "$run"
gz sim -r -s "$PX4_GZ_WORLDS/default.sdf" > gazebo.log 2>&1 &
gazebo_pid=$!
px4_pid=
cleanup() {
    if [[ -n "$px4_pid" ]]; then kill "$px4_pid" 2>/dev/null || true; fi
    kill "$gazebo_pid" 2>/dev/null || true
}
trap cleanup EXIT
for attempt in {1..30}; do
    if gz service -l | grep -Fx '/world/default/create' >/dev/null; then break; fi
    sleep 1
done
"$build/bin/px4" -i 4 -d "$build/etc" > sitl.log 2>&1 &
px4_pid=$!
if [[ $LINK_CASE == kmgr ]]; then
    "$project/.venv-px4/bin/python" -u "$project/taskmgr/sitl.py" "$1" | tee check.log
else
    "$project/.venv-px4/bin/python" -u "$profile/gazebo_check.py" | tee check.log
fi
