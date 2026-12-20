#!/bin/bash
set -euo pipefail
source /etc/os-release
[[ $VERSION_CODENAME == noble ]]
url=https://pkgs.tailscale.com/stable/ubuntu
curl -fsSL "$url/noble.noarmor.gpg" | sudo -n install -m644 /dev/stdin /usr/share/keyrings/tailscale-archive-keyring.gpg
list=/etc/apt/sources.list.d/tailscale.list
echo 'deb [signed-by=/usr/share/keyrings/tailscale-archive-keyring.gpg] https://pkgs.tailscale.com/stable/ubuntu noble main' | sudo -n tee "$list" >/dev/null
opts=(-o Dir::Etc::sourcelist="$list" -o Dir::Etc::sourceparts=- -o Acquire::Retries=2)
sudo -n apt-get "${opts[@]}" update
sudo -n env DEBIAN_FRONTEND=noninteractive apt-get "${opts[@]}" install -y --no-install-recommends tailscale
sudo -n systemctl enable --now tailscaled
tailscale version
