"""Read-only Jetson MJPEG and Taskmgr capture. All timestamps use CLOCK_MONOTONIC."""
import argparse
import http.client
import json
import os
from pathlib import Path
import shutil
import socket
import threading
import time
import urllib.request

runtime = Path(os.environ.get('XDG_RUNTIME_DIR', f'/run/user/{os.getuid()}'))/'uav-taskmgr'


class Local(http.client.HTTPConnection):
    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.settimeout(.5)
        self.sock.connect(str(runtime/'control.sock'))


def telemetry(folder, stop):
    with (folder/'status.jsonl').open('x', buffering=1) as f:
        while not stop.is_set():
            conn = Local('localhost')
            try:
                conn.request('GET', '/status')
                state = json.load(conn.getresponse())
                state.pop('events', None)
            except (OSError, ValueError, http.client.HTTPException) as err:
                state = {'error': str(err)}
            finally:
                conn.close()
            f.write(json.dumps([time.monotonic_ns(), state], ensure_ascii=False)+'\n')
            stop.wait(.2)


def record(folder, seconds):
    folder.mkdir(parents=True, exist_ok=False)
    (folder/'meta.json').write_text(json.dumps(dict(
        boot=Path('/proc/sys/kernel/random/boot_id').read_text().strip(),
        monotonic_ns=time.monotonic_ns(), unix_ns=time.time_ns(),
        rotation_deg=180, fx=1165, fy=1171, forward_mm=80.8, right_mm=2.4,
        note='Raw K230. Host receipt, not exposure. Provisional bench offsets.')))
    stop = threading.Event()
    worker = threading.Thread(target=telemetry, args=(folder, stop))
    worker.start()
    deadline = time.monotonic()+seconds
    count = 0
    try:
        with (folder/'camera.mjpg').open('xb') as video, (folder/'frames.csv').open('x', buffering=1) as log:
            log.write('index,monotonic_ns,offset,bytes\n')
            with urllib.request.urlopen('http://127.0.0.1:8766/stream.mjpg', timeout=4) as r:
                while time.monotonic()<deadline and not (folder/'STOP').exists():
                    if r.readline(64).strip()!=b'--frame':
                        raise IOError('MJPEG boundary missing')
                    length = int(http.client.parse_headers(r)['Content-Length'])
                    if not 0 < length <= 8000000:
                        raise ValueError(length)
                    data = r.read(length)
                    stamp = time.monotonic_ns()
                    if not data.startswith(b'\xff\xd8') or not data.endswith(b'\xff\xd9') or r.read(2)!=b'\r\n':
                        raise IOError('Invalid JPEG')
                    if count%30==0 and shutil.disk_usage(folder).free < 3*1024**3:
                        raise IOError('Low disk space')
                    offset = video.tell()
                    video.write(data)
                    log.write(f'{count},{stamp},{offset},{length}\n')
                    count += 1
    finally:
        stop.set()
        worker.join()
        print(folder, count, flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('folder', type=Path)
    p.add_argument('--seconds', type=int, default=300, choices=range(1,901), metavar='1..900')
    a = p.parse_args()
    record(a.folder, a.seconds)
