#!/usr/bin/env bash
set -e -o pipefail
profile=$(cd -- "$(dirname -- "$0")" && pwd)
project=$(cd -- "$profile/../.." && pwd)
cd "$project/third_party/PX4-Autopilot"
board=boards/hkust/nxt-dual/nosd.px4board
patch=$profile/nuttx.patch
build=build/hkust_nxt-dual_nosd

test ! -e "$board"
git apply --check "$patch"
git apply "$patch"
cleanup() {
    git apply -R "$patch"
    rm -f -- "$board"
}
trap cleanup EXIT
cp "$profile/nosd.px4board" "$board"
source "$project/.venv-px4/bin/activate"
make -j "${JOBS:-10}" hkust_nxt-dual_nosd

nuttx_config=$build/NuttX/nuttx/.config
for disabled in CONFIG_MMCSD CONFIG_STM32H7_SDMMC1; do
    if ! grep -qx "# $disabled is not set" "$nuttx_config"; then
        printf 'Expected disabled NuttX option: %s\n' "$disabled" >&2
        exit 1
    fi
done
grep -qx '# CONFIG_DATAMAN_PERSISTENT_STORAGE is not set' "$build/boardconfig"
test -s "$build/hkust_nxt-dual_nosd.px4"
