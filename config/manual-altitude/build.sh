#!/usr/bin/env bash
set -euo pipefail
profile=$(cd -- "$(dirname -- "$0")" && pwd)
project=$(cd -- "$profile/../.." && pwd)
px4=$project/third_party/PX4-Autopilot
interlock="$project/config/rc-ground-interlock/px4.patch"
target=${1:-sitl}
case "$target" in
    sitl|board) ;;
    *) printf 'Usage: %s [sitl|board]\n' "$0" >&2; exit 2 ;;
esac

git -C "$px4" apply --check "$interlock" "$profile/px4.patch"
git -C "$px4" apply "$interlock" "$profile/px4.patch"
trap 'git -C "$px4" apply -R "$interlock" "$profile/px4.patch"' EXIT
if [[ "$target" == board ]]; then
    "$project/config/nxtpx4-v2-no-sd/build.sh"
    install -Dm644 "$px4/build/hkust_nxt-dual_nosd/hkust_nxt-dual_nosd.px4" \
        "$project/downloads/nxtpx4-v2-manual-altitude.px4"
else
    source "$project/.venv-px4/bin/activate"
    make -C "$px4" -j "${JOBS:-8}" px4_sitl
fi
