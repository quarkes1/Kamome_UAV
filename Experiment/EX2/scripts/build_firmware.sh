#!/usr/bin/env bash
set -eo pipefail
experiment=$(cd -- "$(dirname -- "$0")/.." && pwd)
uav=$(cd -- "$experiment/../.." && pwd)
cd "$uav/third_party/PX4-Autopilot"
patch_file="$experiment/config/pwm-bench.patch"
config="boards/hkust/nxt-dual/ex2bench.px4board"
test ! -e "$config"
git apply --check "$patch_file"
cp "$uav/Experiment/EX1/config/ex1hitl.px4board" "$config"
git apply "$patch_file"
trap 'git apply -R "$patch_file"; rm -- "$config"' EXIT
source "$uav/.venv-px4/bin/activate"
make -j 5 hkust_nxt-dual_ex2bench
mkdir -p "$experiment/firmware"
install -m 0644 build/hkust_nxt-dual_ex2bench/hkust_nxt-dual_ex2bench.px4 "$experiment/firmware/"
