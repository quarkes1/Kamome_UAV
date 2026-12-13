#!/usr/bin/env bash
set -euo pipefail
experiment=$(cd -- "$(dirname -- "$0")/.." && pwd)
uav=$(cd -- "$experiment/../.." && pwd)
if [[ -f "$uav/config/local.env" ]]; then
    source "$uav/config/local.env"
fi
export PYTHONPATH="/usr/lib/python3/dist-packages${PYTHONPATH:+:$PYTHONPATH}"
exec "$uav/.venv-px4/bin/python" "$experiment/scripts/run_ex1.py" "$@"
