#!/usr/bin/env bash
# Only check a directly connected USB peer during its boot window.
set -euo pipefail
cd "$(dirname "$0")/../.."
source config/local.env
host=${JETSON_HOST#*@}
route=$(ip -4 route get "$host" 2>/dev/null) || exit 0
[[ $route != *" via "* ]] || exit 0
iface=$(awk 'NR==1{print $3}' <<< "$route")
[[ $(readlink -f "/sys/class/net/$iface/device") == */usb* ]] || exit 0
[[ $(timedatectl show -p NTPSynchronized --value) == yes ]] || exit 0
ssh -o BatchMode=yes -o ConnectTimeout=3 -o StrictHostKeyChecking=yes -i "$JETSON_SSH_KEY" "$JETSON_HOST" 'bash -s' <<'REMOTE' || exit 0
set -eu
[ ! -e /run/kamome-host-clock ]
[ ! -e /run/systemd/timesync/synchronized ]
awk '$1 < 240 {exit 0} {exit 1}' /proc/uptime
REMOTE
bash setup/time-sync/sync-from-host.sh --boot
