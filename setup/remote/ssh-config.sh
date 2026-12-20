#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
source config/local.env
umask 077
peer=${1:?pass the approved Jetson Tailscale IPv4 address}
python3 -c 'import ipaddress,sys; assert ipaddress.ip_address(sys.argv[1]) in ipaddress.ip_network("100.64.0.0/10")' "$peer"
mkdir -p "$HOME/.ssh"
file="$HOME/.ssh/config"
if [[ -s $file || -L $file ]]; then
    echo 'Existing SSH configuration preserved. Add the dedicated host entry manually.' >&2
    exit 1
fi
set -C
cat > "$file" <<CFG
# KAMOME managed client
Host kamome-jetson
    HostName $peer
    User ${JETSON_HOST%@*}
    HostKeyAlias ${JETSON_HOST#*@}
    IdentityFile "$JETSON_SSH_KEY"
    IdentitiesOnly yes
    StrictHostKeyChecking yes
    BatchMode yes
    ProxyCommand "$PWD/setup/remote/connect" %h %p
    ConnectTimeout 35
    ServerAliveInterval 15
    ServerAliveCountMax 3
CFG
chmod 600 "$file"
