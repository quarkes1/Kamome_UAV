#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p temp/kmgr/ts
cd temp/kmgr/ts
url=https://pkgs.tailscale.com/stable/ubuntu
for f in noble.noarmor.gpg dists/noble/InRelease dists/noble/main/binary-amd64/Packages; do
    curl -fsSL --retry 2 --max-time 30 "$url/$f" -o "${f##*/}"
done
gpgv --keyring "$PWD/noble.noarmor.gpg" --status-fd=1 InRelease | grep 'VALIDSIG 2596A99EAAB33821893C0A79458CA832957F5868 '
awk 'length($1)==64 && $3=="main/binary-amd64/Packages"{print $1," Packages"}' InRelease |sha256sum -c -
file=$(awk '/^Filename: pool\/tailscale_[0-9].*_amd64.deb$/{print $2}' Packages|sort -V|tail -1)
[[ $file == pool/tailscale_*_amd64.deb ]]
curl -fsSL --retry 2 --max-time 120 "$url/$file" -o client.deb
awk -v file="$file" '/^Filename:/{pick=$2==file} pick && /^SHA256:/{print $2," client.deb"}' Packages|sha256sum -c -
target="$HOME/.local/opt/kamome-tailscale"
mkdir -p "$target" "$HOME/.config/systemd/user"
dpkg-deb -x client.deb "$target"
cat >"$HOME/.config/systemd/user/kamome-tailscale.service" <<'UNIT'
[Unit]
Description=KAMOME userspace Tailscale
[Service]
UMask=0077
StateDirectory=kamome-tailscale
StateDirectoryMode=0700
RuntimeDirectory=kamome-tailscale
RuntimeDirectoryMode=0700
ExecStart=%h/.local/opt/kamome-tailscale/usr/sbin/tailscaled --tun=userspace-networking --state=%S/kamome-tailscale/state --socket=%t/kamome-tailscale/tailscaled.sock
Restart=on-failure
RestartSec=5
[Install]
WantedBy=default.target
UNIT
systemctl --user daemon-reload
systemctl --user enable --now kamome-tailscale
