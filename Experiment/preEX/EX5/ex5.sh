#!/usr/bin/env bash
# Run from the repository root. This script never sends arming or mode commands.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(git rev-parse --show-toplevel)
cd "$root"
base=afc32227a8497b0cce3ffa599b663af9a6fe8a78
(cd "$here" && sha256sum -c --quiet SHA256SUMS)
mkdir -p "$root/temp"
stage=$(mktemp -d "$root/temp/EX5.XXXXXXXX")
git archive "$base" taskmgr kamome ptaskmgr missions/hover.kmgr config/rc-ground-interlock | tar -x -C "$stage"
(cd "$stage" && GIT_CEILING_DIRECTORIES="$root/temp" git apply --no-index "$here/runtime.patch")
cp "$here"/{cross,cross-08,square,distance}.kmgr "$stage/missions/"
ln -s "$root/.venv-px4" "$stage/.venv-px4"
ln -s "$root/third_party" "$stage/third_party"
ln -s "$root/temp" "$stage/temp"
ln -s "$root/config/local.env" "$stage/config/local.env"
for f in cross cross-08 square distance hover; do "$stage/kamome" check "$stage/missions/$f.kmgr"; done
case ${1:-check} in
    check) echo "EX5: $stage";;
    sim)
        for case_name in cross square posts distance; do
            mission=$case_name
            if [[ $mission == posts ]]; then mission=cross; fi
            EX5_POSTS=$([[ $case_name == posts || $case_name == distance ]] && echo 1 || echo 0) \
              "$stage/ptaskmgr" --sitl "$stage/missions/$mission.kmgr" | tee "$stage/$case_name.log"
        done
        python3 "$here/verify.py" "$stage";;
    install|check-install)
        (cd "$stage" && GIT_CEILING_DIRECTORIES="$root/temp" git apply --no-index "$here/logging.patch")
        (cd "$stage" && GIT_CEILING_DIRECTORIES="$root/temp" git apply --no-index "$here/sphere.patch")
        (cd "$stage" && GIT_CEILING_DIRECTORIES="$root/temp" git apply --no-index "$here/memory.patch")
        (cd "$stage" && GIT_CEILING_DIRECTORIES="$root/temp" git apply --no-index "$here/flight_guard.patch")
        (cd "$stage" && GIT_CEILING_DIRECTORIES="$root/temp" git apply --no-index "$here/ground_fit.patch")
        (cd "$stage" && GIT_CEILING_DIRECTORIES="$root/temp" git apply --no-index "$here/brake.patch")
        cp "$here/brake.py" "$stage/taskmgr/"
        cp "$here/brake.kmgr" "$stage/missions/"
        "$stage/kamome" check "$stage/missions/brake.kmgr"
        cp "$here/ground_fit.py" "$stage/taskmgr/"
        cp "$here/observed.py" "$stage/taskmgr/"
        cp "$here/flight_guard.py" "$stage/taskmgr/"
        cp "$here/obstacle_map.py" "$stage/taskmgr/"
        cp "$here/sphere.py" "$stage/taskmgr/sphere.py"
        "$stage/.venv-px4/bin/python" -m compileall -q "$stage/taskmgr"
        PYTHONPATH="$stage/taskmgr" "$stage/.venv-px4/bin/python" "$here/test_sphere.py"
        PYTHONPATH="$stage/taskmgr" "$stage/.venv-px4/bin/python" "$here/test_memory.py"
        PYTHONPATH="$stage/taskmgr" "$stage/.venv-px4/bin/python" "$here/test_flight_guard.py"
        PYTHONPATH="$stage/taskmgr" "$stage/.venv-px4/bin/python" "$here/test_ground_fit.py"
        PYTHONPATH="$stage/taskmgr" "$stage/.venv-px4/bin/python" "$here/test_observed.py"
        PYTHONPATH="$stage/taskmgr" "$stage/.venv-px4/bin/python" "$here/test_brake.py"
        if [[ $1 == check-install ]]; then echo "EX5: $stage"; exit 0; fi
        # Require an idle, flight-configured Jetson. Do not stop an active task.
        remote=$(ssh kamome-jetson 'cd ~/uav && mkdir -p temp && mktemp -d temp/EX5.XXXXXXXX')
        [[ $remote =~ ^temp/EX5\.[a-zA-Z0-9]+$ ]]
        tar -C "$stage" -cf - taskmgr missions | ssh kamome-jetson "cd ~/uav/$remote && tar -xf -"
        ssh kamome-jetson bash -s -- "$remote" <<'REMOTE'
set -euo pipefail
cd ~/uav
new=$1
status=$(curl -fsS --unix-socket "$XDG_RUNTIME_DIR/uav-taskmgr/control.sock" http://localhost/status)
python3 -c 'import json,sys
s=json.loads(sys.argv[1])
if s["profile"]!="flight" or s["state"]!="idle" or s["mission_saved"]:
    sys.exit("需要 flight、idle 且已清除旧任务")' "$status"
python3 -m compileall -q "$new/taskmgr"
(cd taskmgr && bash -ec 'source ./lio-env.sh && ../.venv/bin/python -c "import numpy, rclpy, pymavlink, livox_ros_driver2"')
echo "Rollback directory: $new"
systemctl --user stop taskmgr.service
mv taskmgr "$new/before"
mv "$new/taskmgr" taskmgr
systemctl --user start taskmgr.service
systemctl --user is-active taskmgr.service
REMOTE
        echo "EX5 installed. Backup: $remote/before";;
    rollback)
        [[ ${2:-} =~ ^temp/EX5\.[a-zA-Z0-9]+$ ]] || exit 2
        ssh kamome-jetson bash -s -- "$2" <<'REMOTE'
set -euo pipefail
cd ~/uav
test -f "$1/before/service.py" && test ! -e "$1/after" || exit 1
curl -fsS --unix-socket "$XDG_RUNTIME_DIR/uav-taskmgr/control.sock" http://localhost/status |
 python3 -c 'import json,sys
s=json.load(sys.stdin)
if s["state"]!="idle" or s["mission_saved"]: sys.exit("请先进入 idle 并清除任务")'
systemctl --user stop taskmgr.service
mv taskmgr "$1/after"
mv "$1/before" taskmgr
systemctl --user start taskmgr.service
systemctl --user is-active taskmgr.service
REMOTE
        ;;
    cross|square|hover)
        "$stage/kamome" status | python3 -c 'import json,sys
s=json.load(sys.stdin)
if s["profile"]!="flight" or s["state"]!="idle": sys.exit("需要 flight 和 idle")'
        "$stage/kamome" taskmgr "$stage/missions/$1.kmgr";;
    *) echo 'check | sim | install | cross | square | hover | rollback BACKUP' >&2; exit 2;;
esac
