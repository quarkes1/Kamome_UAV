#!/usr/bin/env python3
import argparse
from contextlib import ExitStack
from datetime import datetime
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import time
from zoneinfo import ZoneInfo

experiment = Path(__file__).resolve().parents[1]
uav = experiment.parents[1]
px4 = uav/'third_party/PX4-Autopilot'
scripts = experiment/'scripts'

parser = argparse.ArgumentParser()
parser.add_argument('mode', choices=('attitude','hitl'))
parser.add_argument('--usb-only-confirmed', action='store_true')
parser.add_argument('--seconds', type=float, default=0, help='Stop after N seconds. 0 waits for Ctrl+C.')
parser.add_argument('--mission', action='store_true', help='Run the virtual flight sequence from Jetson')
parser.add_argument('--no-gui', action='store_true')
parser.add_argument('--no-qgc', action='store_true')
parser.add_argument('--motor-bench', choices=('unpowered','powered'),
                    help='Use EX2 guarded physical PWM and the short bench mission')
parser.add_argument('--kmgr',type=Path)
args = parser.parse_args()
if args.kmgr:
    if not args.motor_bench or not args.no_qgc:
        parser.error('kmgr requires EX2 and --no-qgc')
    import base64
    import sys
    sys.path.insert(0,str(uav/'taskmgr'))
    from kmgr import parse,bench_check
    source = args.kmgr.read_bytes()
    bench_check(parse(source.decode()))
    encoded = base64.b64encode(source).decode()
    import json
    status = json.loads(subprocess.check_output([uav/'taskmgr/ctl','status']))
    if status.get('state') != 'idle' or status.get('mission_saved') is not False:
        parser.error('HIL requires idle Taskmgr without a saved boot mission')
if args.mission and args.mode != 'hitl':
    parser.error('--mission requires hitl mode')
if args.motor_bench and (args.mode != 'hitl' or not args.mission or args.usb_only_confirmed):
    parser.error('--motor-bench requires hitl --mission and its own bench setup')
if args.mode == 'hitl' and not (args.usb_only_confirmed or args.motor_bench):
    parser.error('Physically disconnect ESC signal and power before using --usb-only-confirmed')

jetson = os.getenv('JETSON_HOST')
if not jetson or jetson.startswith('-'):
    parser.error('Set JETSON_HOST to the Jetson SSH user and IPv4 USB address')
jetson_ip = jetson.rsplit('@', 1)[-1]
ssh = ['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5']
if key := os.getenv('JETSON_SSH_KEY'):
    ssh += ['-o', 'IdentitiesOnly=yes', '-i', os.path.expanduser(key)]
ssh.append(jetson)
route = subprocess.check_output(['ip', '-4', 'route', 'get', jetson_ip], text=True)
host_ip = re.search(r'\bsrc (\d+(?:\.\d+){3})\b', route)
if not host_ip:
    raise SystemExit('Jetson USB network is not active')
host_ip = host_ip[1]
now = datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y%m%d-%H%M%S')
logs = experiment.parent/'EX2/logs' if args.motor_bench else experiment/'logs'
suffix = args.motor_bench or args.mode
log = logs/f'{now}-{suffix}'
log.mkdir(parents=True)
print(log, flush=True)

env = dict(os.environ, GZ_PARTITION='uav-ex1', PYTHONUNBUFFERED='1', ROS_DOMAIN_ID='157')
env['GZ_SIM_RESOURCE_PATH'] = str(px4/'Tools/simulation/gz/models')
env['GZ_SIM_SERVER_CONFIG_PATH'] = str(px4/'src/modules/simulation/gz_bridge/server.config')
env['GZ_SIM_SYSTEM_PLUGIN_PATH'] = str(px4/'build/px4_sitl_default/src/modules/simulation/gz_plugins')

def remote(name, argv=()):
    cmd = shlex.join(argv)
    py = 'python3' if name == 'livox_probe' else '$HOME/uav/.venv/bin/python'
    setup = 'source "$HOME/uav/ros_ws/install/setup.bash" && export ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST ROS_DOMAIN_ID=157 && ' if name == 'livox_probe' else ''
    statement = setup + f'exec {py} -u - {cmd}'
    return ssh+['bash -c '+shlex.quote(statement)]

with ExitStack() as stack:
    processes = []
    def launch(name, cmd, input_file=None, local_env=env):
        stream = stack.enter_context((log/f'{name}.log').open('w'))
        source = stack.enter_context(input_file.open('rb')) if input_file else subprocess.DEVNULL
        process = subprocess.Popen(cmd, env=local_env, stdin=source, stdout=stream,
                                   stderr=subprocess.STDOUT, cwd=log, start_new_session=True)
        processes.append((name,process))
        return process

    def cleanup():
        for _,p in reversed(processes):
            if p.poll() is None:
                os.killpg(p.pid,signal.SIGTERM)
        for _,p in processes:
            try:
                p.wait(timeout=4)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid,signal.SIGKILL)
    stack.callback(cleanup)
    if args.mode == 'hitl':
        prefix='bench-' if args.motor_bench else ''
        def restore():
            cleanup()
            time.sleep(3)
            with (scripts/'px4_mode.py').open('rb') as source, (log/'px4-mode.log').open('a') as output:
                result = subprocess.run(remote('px4_mode',(prefix+'restore',)), stdin=source,
                                        stdout=output,stderr=subprocess.STDOUT,timeout=35)
                if result.returncode:
                    raise RuntimeError('PX4 restore failed; see px4-mode.log')
        stack.callback(restore)
        control = (scripts/'px4_mode.py').open('rb')
        with control, (log/'px4-mode.log').open('w') as status_log:
            subprocess.run(remote('px4_mode',(prefix+'enter',)),stdin=control,stdout=status_log,
                           stderr=subprocess.STDOUT,check=True,timeout=35)
    livox_args = ('--wait-network',) if args.motor_bench=='powered' else ()
    if not args.kmgr:
        launch('jetson-livox',remote('livox_probe',livox_args),scripts/'livox_probe.py')
    launch('jetson-usb',remote('serial_relay',(host_ip,)),scripts/'serial_relay.py')
    launch('gazebo-server',['gz','sim','-r','-s',str(experiment/'config'/f'{args.mode}.sdf')])
    if not args.no_gui:
        launch('gazebo-gui',['gz','sim','-g'])
    if not args.no_qgc:
        launch('qgc',[str(uav/'downloads/QGroundControl-x86_64.AppImage')])
    bridge = launch('bridge',[os.sys.executable,str(scripts/'gazebo_bridge.py'),args.mode,host_ip,jetson_ip]+(['--kmgr'] if args.kmgr else []))
    mission_args = ('--motor-bench',) if args.motor_bench else ()
    if args.motor_bench=='powered':
        mission_args += (f'ex2-power-{now}.ready',)
    if args.kmgr:
        mission_args += ('--kmgr',encoded,host_ip)
        if args.motor_bench == 'powered':
            print(f'After waiting_for_power, confirm only on site: ~/uav/temp/ex2-power-{now}.ready',flush=True)
    mission = launch('jetson-mission',remote('jetson_flight',mission_args),scripts/'jetson_flight.py') if args.mission else None
    deadline = time.monotonic()+args.seconds if args.seconds else float('inf')
    print('HIL bench running; Ctrl+C to stop' if args.motor_bench else 'EX1 running; Ctrl+C to stop',flush=True)
    try:
        while time.monotonic()<deadline:
            if bridge.poll() is not None:
                raise SystemExit(f'Gazebo bridge exited ({bridge.returncode}); see bridge.log')
            if any(n=='jetson-usb' and p.poll() is not None for n,p in processes):
                raise SystemExit('Jetson USB relay exited; see jetson-usb.log')
            if mission is not None and mission.poll() is not None:
                if mission.returncode:
                    raise SystemExit('Jetson mission did not complete; see jetson-mission.log')
                time.sleep(3)
                break
            time.sleep(.3)
        else:
            if args.kmgr:
                raise SystemExit('kmgr bench deadline expired')
    except KeyboardInterrupt:
        if args.kmgr:
            raise SystemExit(130)
