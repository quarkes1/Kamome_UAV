#!/usr/bin/env bash
# Run on Jetson, with Taskmgr's sensor publishers already active.
set -eo pipefail
cd "$HOME/uav/taskmgr"
source ./lio-env.sh
cd ..
run=$1
seconds=${2:-360}
[[ $run = /* && ! -e "$run" && $seconds =~ ^[0-9]+$ && $seconds -le 900 && $seconds -ge 5 ]]
test "$(df -B1 --output=avail "$HOME" | tail -1)" -gt $((seconds*18000000+5000000000))
mkdir -p "$run"
python3 Experiment/landmark/record.py "$run/video" --seconds "$seconds" >"$run/video.log" 2>&1 &
cam=$!
ros2 bag record -s mcap -o "$run/lidar" --topics /livox/lidar /livox/imu /Odometry >"$run/bag.log" 2>&1 &
bag=$!
finish() {
    rm -f "$run/READY"
    touch "$run/video/STOP" || true
    kill -TERM "$bag" 2>/dev/null || true
    wait "$bag" || true
    wait "$cam" || true
    ros2 bag info "$run/lidar" >"$run/summary.txt"
}
trap finish EXIT
trap 'exit 130' INT TERM
last=0
warm=0
while kill -0 "$cam" 2>/dev/null && kill -0 "$bag" 2>/dev/null; do
    [[ ! -e "$run/STOP" ]] || break
    if [[ -f "$run/video/frames.csv" ]] && grep -q "All requested topics are subscribed" "$run/bag.log"; then
        bytes=$(stat -c %s "$run/video/camera.mjpg")
        if (( bytes > last )); then
            warm=$((warm+1))
            if ((warm>=5)); then
                date +%s%N >"$run/READY"
                if [[ ! -f "$run/first-ready" ]]; then cp "$run/READY" "$run/first-ready"; fi
            fi
        else
            warm=0
            rm -f "$run/READY"
        fi
        last=$bytes
    fi
    sleep 1
done
