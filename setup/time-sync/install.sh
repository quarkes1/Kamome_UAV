#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
dir="$HOME/.config/systemd/user"
mkdir -p "$dir"
cat > "$dir/kamome-clock.service" <<UNIT
[Unit]
Description=KAMOME USB boot clock fallback
[Service]
Type=oneshot
WorkingDirectory=$PWD
ExecStart=/usr/bin/bash setup/time-sync/auto.sh
TimeoutStartSec=20
UNIT
cat > "$dir/kamome-clock.timer" <<'UNIT'
[Unit]
Description=Check for a newly booted KAMOME Jetson on USB
[Timer]
OnActiveSec=5
OnUnitInactiveSec=45
AccuracySec=3
[Install]
WantedBy=timers.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now kamome-clock.timer
