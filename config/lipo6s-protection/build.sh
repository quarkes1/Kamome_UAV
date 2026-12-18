#!/usr/bin/env bash
set -euo pipefail
profile=$(cd -- "$(dirname -- "$0")" && pwd)
project=$(cd -- "$profile/../.." && pwd)
px4=$project/third_party/PX4-Autopilot
patches=("$project/config/rc-ground-interlock/px4.patch" "$project/config/manual-altitude/px4.patch" "$profile/px4.patch")
git -C "$px4" apply --check "${patches[@]}"
git -C "$px4" apply "${patches[@]}"
trap 'git -C "$px4" apply -R "${patches[@]}"' EXIT
"$project/config/nxtpx4-v2-no-sd/build.sh"
install -Dm644 "$px4/build/hkust_nxt-dual_nosd/hkust_nxt-dual_nosd.px4" \
    "$project/downloads/nxtpx4-v2-lipo6s-protection.px4"
