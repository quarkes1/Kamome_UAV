#!/bin/bash
set -eu
cd "$HOME/uav/taskmgr"
mkdir -p "$HOME/.config/systemd/user"
install -m 644 taskmgr.service "$HOME/.config/systemd/user/"
sudo -n loginctl enable-linger "$USER"
systemctl --user daemon-reload
systemctl --user enable taskmgr.service
systemctl --user restart taskmgr.service
systemctl --user is-active taskmgr.service
