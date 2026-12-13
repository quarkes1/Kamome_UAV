#!/usr/bin/env bash
set -euo pipefail
root=$(cd -- "$(dirname -- "$0")/.." && pwd)
user=$(id -un)
# The systemd unit uses a quoted absolute path and has no shell expansion.
case "$root" in
    *[!a-zA-Z0-9_./-]*) printf 'Use a checkout path containing only letters, digits, dot, underscore, dash and slash.\n' >&2; exit 2 ;;
esac
sed -e "s|@UAV_ROOT@|$root|g" -e "s|@UAV_USER@|$user|g" \
    "$root/config/k230-camera/k230-camera.service" |
    sudo tee /etc/systemd/system/k230-camera.service >/dev/null
sudo systemctl daemon-reload
sudo systemctl enable --now k230-camera.service
sudo systemctl restart k230-camera.service
