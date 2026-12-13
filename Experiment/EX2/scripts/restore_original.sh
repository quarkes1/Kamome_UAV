#!/usr/bin/env bash
# Restore the application and parameter sectors from a verified EX2 DFU backup.
set -euo pipefail
ex1=$(cd -- "$(dirname -- "$0")/.." && pwd)
backup_dir=$ex1/logs/preflight
cd "$ex1/../.."
if [[ -f config/local.env ]]; then
    source config/local.env
fi
sha256sum --check "$backup_dir/original-flash.sha256"
expected=$(cut -d ' ' -f 1 "$backup_dir/original-flash.sha256")
dfu_serial=$(sed -n 's/.*alt=0,.*serial="\([^"]*\)".*/\1/p' "$backup_dir/dfu-layout.log")
[[ $dfu_serial =~ ^[A-Za-z0-9]+$ && $expected =~ ^[0-9a-f]{64}$ ]]
ssh_cmd=(ssh -T -o BatchMode=yes -o ConnectTimeout=5)
if [[ -n ${JETSON_SSH_KEY:-} ]]; then
    ssh_cmd+=(-o IdentitiesOnly=yes -i "$JETSON_SSH_KEY")
fi
ssh_cmd+=("${JETSON_HOST:?Set JETSON_HOST to your user and Jetson USB address}")
"${ssh_cmd[@]}" "bash -se -- $expected $dfu_serial" <<'REMOTE'
set -euo pipefail
cd ~/uav/temp/ex2-dfu
expected=$1
dfu=(sudo -n dfu-util -d 0483:df11 -S "$2" -a 0)
printf '%s  original-a.bin\n' "$expected" | sha256sum --check -
dd if=original-a.bin of=original-app-and-params.bin bs=131072 skip=1 status=none
"${dfu[@]}" -s 0x08020000 -D original-app-and-params.bin
"${dfu[@]}" -s 0x08000000:0x200000 -U restored-full.bin
printf '%s  restored-full.bin\n' "$expected" | sha256sum --check -
# DFU can disconnect before reporting the final status after jumping to the bootloader.
"${dfu[@]}" -s 0x08000000:4:leave -U restored-vector.bin || true
for _ in {1..24}; do
    if lsusb -d 1b8c:0036; then
        exit 0
    fi
    sleep 1
done
exit 1
REMOTE
"${ssh_cmd[@]}" 'exec ~/uav/.venv/bin/python -u -' < "$ex1/../EX1/scripts/px4_parameters.py" > "$backup_dir/restored-parameters.json"
cmp "$backup_dir/original-parameters.json" "$backup_dir/restored-parameters.json"
"${ssh_cmd[@]}" 'exec ~/uav/.venv/bin/python -u -' < "$ex1/../EX1/scripts/check_px4_hitl.py"
