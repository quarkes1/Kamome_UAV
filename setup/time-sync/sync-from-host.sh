#!/usr/bin/env bash
set -euo pipefail

project_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)"
source "$project_dir/config/local.env"
[[ $# == 0 || ( $# == 1 && $1 == --boot ) ]] || exit 2

if [[ "$(timedatectl show --property=NTPSynchronized --value)" != yes ]]; then
    echo 'Development host time is not synchronized. Establish a trusted time source first.' >&2
    exit 1
fi

remote=(ssh -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=yes
        -i "$JETSON_SSH_KEY" "$JETSON_HOST")
"${remote[@]}" 'bash -s' <<'CHECK'
set -euo pipefail
sock="$XDG_RUNTIME_DIR/uav-taskmgr/control.sock"
idle() {
    curl -fsS --max-time 3 --unix-socket "$sock" http://localhost/status |
        python3 -c 'import json,sys; sys.exit(json.load(sys.stdin)["state"]!="idle")'
}
idle
cd ~/uav
.venv/bin/python - <<'PYTHON'
import glob, subprocess, sys
from pymavlink import mavutil
port, = glob.glob('/dev/serial/by-id/*NxtPX4*')
if subprocess.run(['fuser', '-s', port]).returncode != 1:
    sys.exit("PX4 busy")
link = mavutil.mavlink_connection(port, baud=115200)
try:
    link.port.exclusive = True
    h = link.wait_heartbeat(timeout=3)
    if not h or h.autopilot != mavutil.mavlink.MAV_AUTOPILOT_PX4 or h.base_mode & 128:
        sys.exit("Disarmed PX4 required")
finally:
    link.close()
PYTHON
idle
CHECK
host_epoch="$(date -u +%s.%N)"
ssh -o BatchMode=yes -o ConnectTimeout=5 -o StrictHostKeyChecking=yes \
    -i "$JETSON_SSH_KEY" "$JETSON_HOST" "sudo -n bash -s -- $host_epoch ${1:---manual}" <<'REMOTE'
set -euo pipefail
host_epoch="$1"
[[ "$host_epoch" =~ ^[0-9]{10}\.[0-9]{9}$ ]]
if [[ "$2" == --boot ]]; then
    [[ ! -e /run/kamome-host-clock && ! -e /run/systemd/timesync/synchronized ]]
    awk '$1 < 240 {exit 0} {exit 1}' /proc/uptime
fi

before="$(date -u +%s)"
printf 'Jetson before: %s\n' "$(date --iso-8601=seconds)"

# Allow SSH transit time and avoid stepping an already close clock.
if (( before < ${host_epoch%.*} - 1 || before > ${host_epoch%.*} + 1 )); then
    date -u --set="@$host_epoch" >/dev/null
fi

# This mtime supplies a disk-backed time floor on offline boots.
clock_file=/var/lib/systemd/timesync/clock
if [[ ! -f "$clock_file" ]]; then
    install -o systemd-timesync -g systemd-timesync -m 0644 /dev/null "$clock_file"
fi
touch -m "$clock_file"
sync -f "$clock_file"
printf 'Saved time floor: %s\n' "$(stat -c %y "$clock_file")"

# Use the RTC selected by the kernel rather than an unbound alternate RTC.
for rtc in /sys/class/rtc/rtc*; do
    [[ "$(cat "$rtc/hctosys" 2>/dev/null || true)" == 1 ]] || continue
    RTC="/dev/${rtc##*/}"
    hwclock --rtc "$RTC" --systohc --utc
    printf 'Startup RTC (%s): %s\n' "$RTC" "$(hwclock --rtc "$RTC" --show --utc)"
    break
done
if [[ -z "${RTC:-}" ]]; then
    echo 'No kernel startup RTC detected. Saved the disk time floor only.' >&2
fi
date +%s > /run/kamome-host-clock
printf 'Jetson after: %s\n' "$(date --iso-8601=seconds)"
timedatectl show --property=NTPSynchronized --property=NTP
REMOTE
