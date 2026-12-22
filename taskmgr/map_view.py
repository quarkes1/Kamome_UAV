"""Loopback-only LiDAR viewer, using the same validated frames for live and replay."""
import http.server
import json
import math
import os
from pathlib import Path
import subprocess
import threading
import webbrowser


def decode(line):
    if len(line)>65536:
        raise ValueError('点云帧过长')
    t,pos,yaw,phase,points = json.loads(line)
    if (not isinstance(pos,list) or len(pos)!=3 or not isinstance(phase,str) or len(phase)>40
            or not isinstance(points,list) or len(points)%3 or len(points)>6000
            or not all(type(n) in (float,int) and abs(n)<1e6 for n in [t,*pos,yaw,*points])
            or not math.isfinite(t) or t<0):
        raise ValueError('无效点云帧')
    return [t,pos,yaw,phase,points]


def serve(path=None, live=False):
    if path and (path.suffix!='.klog' or not path.is_file()):
        raise ValueError('需要可读的 .klog 文件')
    frames = []
    if not live:
        if not path or path.stat().st_size>128*1024*1024:
            raise ValueError('请提供不超过 128 MiB 的 .klog 文件')
        with path.open() as f:
            for line in f:
                frame = decode(line)
                if frames and frame[0]<frames[-1][0]:
                    raise ValueError('日志时间倒退')
                frames.append(frame)
        if not frames:
            raise ValueError('日志无点云帧')
    page = Path(__file__).with_name('map.html').read_bytes().replace(b'__LIVE__',b'true' if live else b'false')
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):
            pass

        def do_GET(self):
            if self.headers.get('Host') != self.server.address:
                return self.send_error(403)
            if self.path == '/':
                data, mime = page,'text/html'
            elif self.path == '/frames':
                data = json.dumps(frames[-1:] if live else frames,separators=(',',':')).encode()
                mime = 'application/json'
            else:
                return self.send_error(404)
            self.send_response(200)
            self.send_header('Content-Type',mime+'; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(data)))
            self.end_headers()
            self.wfile.write(data)
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
        server.address = '127.0.0.1:'+str(server.server_port)
        url = 'http://'+server.address+'/'
        proc = None
        if live:
            if path:
                stream = path.open()
            else:
                proc = subprocess.Popen(['ssh','-T','-o','BatchMode=yes','kamome-jetson',
                                         'python3 -u ~/uav/taskmgr/klog.py'],stdout=subprocess.PIPE,text=True)
                stream = proc.stdout

            def feed():
                import time
                with stream:
                    while True:
                        line = stream.readline()
                        if not line:
                            if proc:
                                print('Jetson 点云连接已断开',flush=True)
                                return
                            time.sleep(.1)
                            continue
                        try:
                            frames[:] = [decode(line)]
                        except (ValueError,TypeError):
                            continue
            threading.Thread(target=feed,daemon=True).start()
        print(url,flush=True)
        try:
            if not os.getenv('KAMOME_NO_BROWSER'):
                webbrowser.open(url)
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if proc:
                proc.terminate()
                proc.wait(timeout=5)
