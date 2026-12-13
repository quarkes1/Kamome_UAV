#!/usr/bin/env bash
set -euo pipefail
experiment=$(cd -- "$(dirname -- "$0")/.." && pwd)
if [[ ${1:-} != unpowered && ${1:-} != powered ]]; then
    printf 'Usage: %s unpowered|powered [--no-gui] [--no-qgc]\n' "$0" >&2
    exit 2
fi
phase=$1
seconds=105
if [[ $phase == powered ]]; then seconds=260; fi
shift
exec "$experiment/../EX1/scripts/start_ex1.sh" hitl --mission --motor-bench "$phase" --seconds "$seconds" "$@"
