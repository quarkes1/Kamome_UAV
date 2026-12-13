#!/usr/bin/env bash
set -euo pipefail
experiment=$(cd -- "$(dirname -- "$0")/.." && pwd)
uav=$(cd -- "$experiment/../.." && pwd)
export PYTHONPATH="/usr/lib/python3/dist-packages${PYTHONPATH:+:$PYTHONPATH}"
exec "$uav/.venv-px4/bin/python" "$experiment/scripts/run_ex1.py" "$@"
