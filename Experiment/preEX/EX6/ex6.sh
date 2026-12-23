#!/usr/bin/env bash
# Run from the repository root. This script never sends arming or mode commands.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(git rev-parse --show-toplevel)
cd "$root"
base=afc32227a8497b0cce3ffa599b663af9a6fe8a78
(cd "$here" && sha256sum -c --quiet SHA256SUMS)
mkdir -p "$root/temp"
stage=$(mktemp -d "$root/temp/EX6.XXXXXXXX")
git archive "$base" taskmgr kamome ptaskmgr missions/hover.kmgr config/rc-ground-interlock | tar -x -C "$stage"
(cd "$stage" && GIT_CEILING_DIRECTORIES="$root/temp" git apply --no-index "$here/runtime.patch")
(cd "$stage" && GIT_CEILING_DIRECTORIES="$root/temp" git apply --no-index "$here/height.patch")
cp "$here"/{chair,height}.kmgr "$stage/missions/"
ln -s "$root/.venv-px4" "$stage/.venv-px4"
ln -s "$root/third_party" "$stage/third_party"
ln -s "$root/temp" "$stage/temp"
ln -s "$root/config/local.env" "$stage/config/local.env"
for f in chair height hover; do "$stage/kamome" check "$stage/missions/$f.kmgr"; done
case ${1:-check} in
    check) echo "EX6: $stage";;
    sim-height)
        GZ_IP=127.0.0.1 KAMOME_KLOG="$stage/height.klog" "$stage/ptaskmgr" --sitl "$stage/missions/height.kmgr" | tee "$stage/height.log"
        echo "Logs: $stage"
        python3 "$here/verify_height.py" "$stage/height.log";;
    sim)
        for scene in normal blocked ceiling below; do
            EX6_SCENE="$scene" KAMOME_KLOG="$stage/$scene.klog" \
              "$stage/ptaskmgr" --sitl "$stage/missions/chair.kmgr" | tee "$stage/$scene.log"
            sleep 3
        done
        echo "Logs: $stage"
        python3 "$here/verify.py" "$stage";;
    install)
        # Require an idle, flight-configured Jetson. Do not stop an active task.
        remote=$(ssh kamome-jetson 'cd ~/uav && mkdir -p temp && mktemp -d temp/EX6.XXXXXXXX')
        [[ $remote =~ ^temp/EX6\.[a-zA-Z0-9]+$ ]]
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
python3 -c 'import numpy'
python3 -m compileall -q "$new/taskmgr"
(cd taskmgr && bash -ec 'source ./lio-env.sh && ../.venv/bin/python -c "import numpy, rclpy, pymavlink, livox_ros_driver2"')
echo "Rollback directory: $new"
systemctl --user stop taskmgr.service
mv taskmgr "$new/before"
mv "$new/taskmgr" taskmgr
systemctl --user start taskmgr.service
systemctl --user is-active taskmgr.service
REMOTE
        echo "EX6 installed. Backup: $remote/before";;
    rollback)
        [[ ${2:-} =~ ^temp/EX6\.[a-zA-Z0-9]+$ ]] || exit 2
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
    chair|height|hover)
        "$stage/kamome" status | python3 -c 'import json,sys
s=json.load(sys.stdin)
if s["profile"]!="flight" or s["state"]!="idle": sys.exit("需要 flight 和 idle")'
        "$stage/kamome" taskmgr "$stage/missions/$1.kmgr";;
    *) echo 'check | sim | sim-height | install | chair | height | hover | rollback BACKUP' >&2; exit 2;;
esac
