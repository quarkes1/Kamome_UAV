#!/usr/bin/env bash
# Fetch on the development machine, then build a separate overlay on Jetson.
set -euo pipefail
cd "$(dirname "$0")/../.."
source config/local.env
src=third_party/FAST_LIO
rev=cc3c9e8b1469b33b8072764d6db2348ed6dc597f
if [[ ! -e "$src" ]]; then
    git clone --no-checkout --filter=blob:none -b ROS2 https://github.com/hku-mars/FAST_LIO.git "$src"
    git -C "$src" checkout --detach "$rev"
fi
[[ $(git -C "$src" rev-parse HEAD) == "$rev" ]]
git -C "$src" submodule update --init
[[ -z $(git -C "$src" status --porcelain) ]]
remote=(ssh -o StrictHostKeyChecking=yes -o BatchMode=yes -i "$JETSON_SSH_KEY" "$JETSON_HOST")
tar cf - Experiment/EX3 | "${remote[@]}" 'cd ~/uav && tar xmf -'
tar --exclude=.git -C "$src" -cf - CMakeLists.txt src include package.xml msg config launch rviz |
    "${remote[@]}" 'cd ~/uav && mkdir -p lio_ws/src/fast_lio && tar xmf - -C lio_ws/src/fast_lio && bash Experiment/EX3/build.sh'
