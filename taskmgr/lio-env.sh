# Source from the taskmgr directory. Scope discovery to onboard ROS nodes.
export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST
if [[ ${KAMOME_FREE_SPACE:-0} == 1 ]]; then
    source ../lio_filter_ws/install/setup.bash || return 1
else
    unset KAMOME_FREE_SPACE
    source ../lio_ws/install/setup.bash || return 1
fi
source ../lidar_clock_ws/install/local_setup.bash || return 1
[[ "$(ros2 pkg prefix livox_ros_driver2)" == "$HOME/uav/lidar_clock_ws/install/livox_ros_driver2" ]] || return 1
