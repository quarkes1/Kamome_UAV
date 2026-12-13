#!/usr/bin/env bash
set -euo pipefail
uav=$(cd -- "$(dirname -- "$0")/../.." && pwd)
if [[ -f "$uav/config/local.env" ]]; then
    source "$uav/config/local.env"
fi
exec python3 - "$@" <<'PYTHON'
import argparse
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

REMOTE = r'''
import itertools
import json
import math
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message

topic, limit, preview_hz, start = sys.argv[1:]
limit = int(limit)
period = 1 / float(preview_hz)
types = {
    'livox_ros_driver2/msg/CustomMsg',
    'sensor_msgs/msg/PointCloud2',
}

def emit(**item):
    print(json.dumps(item, separators=(',', ':'), allow_nan=False), flush=True)

def stop(*_):
    raise KeyboardInterrupt

signal.signal(signal.SIGTERM, stop)
signal.signal(signal.SIGINT, stop)
rclpy.init(args=[], signal_handler_options=rclpy.signals.SignalHandlerOptions.NO)
node = rclpy.create_node('usb_pointcloud_preview')
driver = None
subscription = None
next_frame = 0
workspace = Path.home() / 'uav'

def kind():
    return next((t for name, listed in node.get_topic_names_and_types()
                 if name == topic and node.count_publishers(topic)
                 for t in listed if t in types), None)

def send_frame(raw):
    global next_frame
    now = time.monotonic()
    if now < next_frame:
        return
    next_frame = now + period
    msg = deserialize_message(raw, message_type)
    if cloud_type.endswith('/CustomMsg'):
        count = len(msg.points)
        source = ((point.x, point.y, point.z) for point in msg.points)
    else:
        from sensor_msgs_py.point_cloud2 import read_points
        count = msg.width * msg.height
        source = read_points(msg, field_names=('x', 'y', 'z'))
    step = math.ceil(count / limit) if limit and count else 1
    points = []
    for x, y, z in itertools.islice(source, 0, None, step):
        if all(math.isfinite(v) for v in (x, y, z)):
            points.append([round(float(x), 3), round(float(y), 3), round(float(z), 3)])
    if points:
        emit(points=points, total=count, frame=msg.header.frame_id, type=cloud_type)

try:
    emit(status='已连接 Jetson，正在查找点云话题')
    deadline = time.monotonic() + 2.5
    cloud_type = kind()
    while not cloud_type and time.monotonic() < deadline:
        rclpy.spin_once(node, timeout_sec=.15)
        cloud_type = kind()
    if not cloud_type and start == 'yes':
        config = workspace / 'config/mid360.json'
        if not config.is_file():
            raise RuntimeError('Jetson 缺少 config/mid360.json')
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as port:
            host = json.loads(config.read_text())['MID360']['host_net_info']
            try:
                port.bind((host['cmd_data_ip'], host['cmd_data_port']))
            except OSError as exc:
                raise RuntimeError(f'无法使用雷达网口或控制端口已占用：{exc}') from exc
        from ament_index_python.packages import get_package_prefix
        binary = Path(get_package_prefix('livox_ros_driver2')) / 'lib/livox_ros_driver2/livox_ros_driver2_node'
        driver = subprocess.Popen([
            str(binary), '--ros-args', '-r', '__node:=usb_preview_livox',
            '-p', f'user_config_path:={config}', '-p', 'xfer_format:=1',
            '-p', 'publish_freq:=10.0', '-p', 'frame_id:=livox_frame',
        ], stdin=subprocess.DEVNULL, stdout=sys.stderr)
        emit(status='正在启动 MID-360 驱动')
    next_status = 0
    while True:
        if driver is not None and driver.poll() is not None:
            raise RuntimeError(f'MID-360 驱动已退出 ({driver.returncode})')
        if subscription is None:
            cloud_type = kind()
            if cloud_type:
                message_type = get_message(cloud_type)
                subscription = node.create_subscription(
                    message_type, topic, send_frame, qos_profile_sensor_data, raw=True)
        now = time.monotonic()
        if now >= next_status:
            emit(status='等待点云数据' if subscription else '等待点云发布者')
            next_status = now + 1
        rclpy.spin_once(node, timeout_sec=.15)
except (KeyboardInterrupt, BrokenPipeError):
    pass
except Exception as exc:
    try:
        emit(error=str(exc))
    except BrokenPipeError:
        pass
    sys.exit(1)
finally:
    if driver is not None and driver.poll() is None:
        driver.terminate()
        try:
            driver.wait(timeout=3)
        except subprocess.TimeoutExpired:
            driver.kill()
            driver.wait()
    node.destroy_node()
    rclpy.try_shutdown()
'''

PAGE = '''<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Jetson 点云预览</title>
<style>
html, body { margin: 0; width: 100%; height: 100%; background: #000; overflow: hidden; }
canvas { display: block; width: 100%; height: 100%; touch-action: none; cursor: grab; }
canvas:active { cursor: grabbing; }
</style>
</head>
<body>
<canvas aria-label="实时激光雷达三维点云"></canvas>
<script>
const canvas = document.querySelector('canvas');
const ctx = canvas.getContext('2d');
const colors = Array.from({length: 24}, (_, i) => `hsl(${195 - 5 * i} 83% 65%)`);
let points = [];
let last = 0;
let yaw = 0.7, tilt = 0.65, zoom = 1;
let dragging = false;

function draw() {
  const w = canvas.clientWidth, h = canvas.clientHeight, dpr = devicePixelRatio || 1;
  if (canvas.width !== Math.round(w*dpr) || canvas.height !== Math.round(h*dpr)) {
    canvas.width = Math.round(w*dpr);
    canvas.height = Math.round(h*dpr);
  }
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);
  const scale = Math.min(w, h)*zoom/15;
  const c = Math.cos(yaw), s = Math.sin(yaw);
  const a = Math.cos(tilt), b = Math.sin(tilt);

  function project([x, y, z]) {
    return [w/2 + scale*(c*x - s*y), h/2 + scale*((s*x + c*y)*b - z*a)];
  }

  ctx.beginPath();
  for (const end of [[1.5, 0, 0], [0, 1.5, 0], [0, 0, 1.5]]) {
    ctx.moveTo(w/2, h/2);
    ctx.lineTo(...project(end));
  }
  ctx.strokeStyle = '#656565';
  ctx.stroke();

  for (const point of points) {
    const [x, y] = project(point);
    if (x < 0 || y < 0 || x > w || y > h) continue;
    const color = Math.floor((point[2] + 2)*5);
    ctx.fillStyle = colors[Math.min(23, Math.max(0, color))];
    ctx.fillRect(x, y, 2, 2);
  }
}

canvas.onpointerdown = event => {
  dragging = true;
  canvas.setPointerCapture(event.pointerId);
};
canvas.onpointerup = canvas.onpointercancel = () => { dragging = false; };
canvas.onpointermove = event => {
  if (!dragging) return;
  yaw += event.movementX*.007;
  tilt = Math.min(1.55, Math.max(-1.55, tilt + event.movementY*.007));
  draw();
};
canvas.addEventListener('wheel', event => {
  event.preventDefault();
  zoom = Math.min(16, Math.max(.12, zoom*Math.exp(-event.deltaY*.001)));
  draw();
}, {passive: false});
canvas.ondblclick = () => {
  yaw = .7;
  tilt = .65;
  zoom = 1;
  draw();
};
window.addEventListener('resize', draw);
draw();

async function poll() {
  try {
    const response = await fetch('/frame?after=' + last, {cache: 'no-store'});
    if (response.ok && response.status !== 204) {
      const frame = await response.json();
      if (frame.seq !== last) {
        last = frame.seq;
        points = frame.points;
        draw();
      }
    }
  } catch {
    // Keep the last frame while the connection is interrupted.
  } finally {
    setTimeout(poll, 140);
  }
}
poll();
</script>
</body>
</html>'''

parser = argparse.ArgumentParser(prog='JetsonPreview.sh', description='通过 USB SSH 在本机浏览器预览 Jetson ROS 2 点云。')
parser.add_argument('--host', default=os.getenv('JETSON_HOST'))
parser.add_argument('--key', default=os.getenv('JETSON_SSH_KEY'))
parser.add_argument('--topic', default='/livox/lidar', help='ROS 2 点云话题，支持 CustomMsg 和 PointCloud2')
parser.add_argument('--domain', type=int, default=int(os.getenv('ROS_DOMAIN_ID', '0')))
parser.add_argument('--discovery', choices=('local', 'subnet'), default='local',
                    help='点云发布者在 Jetson 上用 local，跨主机 DDS 用 subnet')
parser.add_argument('--points', type=int, default=0, help='每帧最多显示的点数，0 表示全部有效点')
parser.add_argument('--rate', type=float, default=6, help='最高预览帧率')
parser.add_argument('--no-start', action='store_true', help='仅订阅已存在的话题，适合在环仿真')
parser.add_argument('--no-browser', action='store_true', help='仅打印本机 WebViewer 地址')
parser.add_argument('--check', action='store_true', help='收到有效点云后打印结果并退出')
parser.add_argument('--timeout', type=float, default=25, help='--check 的等待秒数')
args = parser.parse_args()
if not (0 <= args.points <= 20000 and .1 <= args.rate <= 20 and 0 <= args.domain <= 232 and args.timeout > 0):
    parser.error('请检查 --points、--rate、--domain 或 --timeout 的范围')
if not args.topic.startswith('/'):
    parser.error('--topic 必须是以 / 开头的绝对话题名')
if not args.host or args.host.startswith('-'):
    parser.error('--host 需要 SSH 的主机或 user@host')

start = not args.no_start and args.topic == '/livox/lidar'
shell = 'source "$HOME/uav/ros_ws/install/setup.bash" && exec env ' + shlex.join([
    f'ROS_DOMAIN_ID={args.domain}',
    'ROS_AUTOMATIC_DISCOVERY_RANGE=' + ('LOCALHOST' if args.discovery == 'local' else 'SUBNET'),
    'python3', '-u', '-', args.topic, str(args.points), str(args.rate), 'yes' if start else 'no',
])
cmd = ['ssh', '-T', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=5',
       '-o', 'ServerAliveInterval=5', '-o', 'ServerAliveCountMax=2']
if args.key:
    key = Path(args.key).expanduser()
    cmd += ['-o', 'IdentitiesOnly=yes', '-i', str(key)]
remote = subprocess.Popen(
    [*cmd, args.host, 'bash -c ' + shlex.quote(shell)],
    stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, encoding='utf-8',
)
state = dict(seq=0, points=[], status='正在连接 Jetson', topic=args.topic)
condition = threading.Condition()
last_cloud = 0.0
summary = {}

def read():
    global last_cloud
    try:
        with remote.stdin:
            remote.stdin.write(REMOTE)
        for line in remote.stdout:
            try:
                msg = json.loads(line)
            except ValueError:
                if not line.startswith('{'):
                    print(line.rstrip(), file=sys.stderr)
                continue
            with condition:
                if msg.get('points'):
                    state['seq'] += 1
                    last_cloud = time.monotonic()
                    summary.update(topic=args.topic, type=msg['type'], sampled=len(msg['points']), total=msg['total'])
                if msg.get('error'):
                    print(msg['error'], file=sys.stderr)
                state.update(msg)
                condition.notify_all()
    except BrokenPipeError:
        pass
    finally:
        rc = remote.wait()
        with condition:
            state.setdefault('error', f'Jetson SSH 或点云订阅已退出（状态 {rc}）')
            condition.notify_all()

reader = threading.Thread(target=read, daemon=True)
reader.start()

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == '/':
            payload, content = PAGE.encode(), 'text/html; charset=utf-8'
        elif self.path == '/frame' or self.path.startswith('/frame?after='):
            with condition:
                if self.path == f'/frame?after={state["seq"]}':
                    self.send_response(204)
                    self.end_headers()
                    return
                frame = dict(state, age=time.monotonic()-last_cloud if last_cloud else -1)
            payload, content = json.dumps(frame, separators=(',', ':')).encode(), 'application/json'
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', content)
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(payload)))
        self.end_headers()
        try:
            self.wfile.write(payload)
        except BrokenPipeError:
            pass

    def log_message(self, *_):
        pass

try:
    if args.check:
        with condition:
            condition.wait_for(lambda: summary or 'error' in state, timeout=args.timeout)
            if not summary:
                sys.exit(state.get('error', f'{args.timeout:g} 秒内未收到 {args.topic} 的有效点云'))
            print(json.dumps(summary, ensure_ascii=False))
    else:
        with ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
            url = f'http://127.0.0.1:{server.server_port}/'
            print(f'WebViewer {url}\n按 Ctrl+C 停止。', flush=True)
            if not args.no_browser and shutil.which('xdg-open'):
                subprocess.Popen(['xdg-open', url], stdin=subprocess.DEVNULL)
            server.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    if remote.poll() is None:
        remote.terminate()
        try:
            remote.wait(timeout=4)
        except subprocess.TimeoutExpired:
            remote.kill()
            remote.wait()
PYTHON
