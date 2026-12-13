#!/usr/bin/env bash
set -eo pipefail
experiment=$(cd -- "$(dirname -- "$0")/.." && pwd)
uav=$(cd -- "$experiment/../.." && pwd)
px4="$uav/third_party/PX4-Autopilot"
config="$px4/boards/hkust/nxt-dual/ex1hitl.px4board"
test ! -e "$config"
cp -- "$experiment/config/ex1hitl.px4board" "$config"
trap 'rm -- "$config"' EXIT
source "$uav/.venv-px4/bin/activate"
cd "$px4"
make -j 5 hkust_nxt-dual_ex1hitl
mkdir -p "$experiment/firmware"
install -m 0644 build/hkust_nxt-dual_ex1hitl/hkust_nxt-dual_ex1hitl.px4 "$experiment/firmware/"
