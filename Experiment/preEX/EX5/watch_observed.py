"""Local, read-only EX5 monitor for the independent LIO run."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
import json,subprocess,threading,time,webbrowser,os
from datetime import datetime

here=Path(__file__).resolve().parent
page=(here/'observed.html').read_bytes()
output=here.parents[2]/'temp'/('observed-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'.jsonl')
output.parent.mkdir(exist_ok=True)
last=(0,None)
proc=subprocess.Popen(['ssh','-T','-o','BatchMode=yes','kamome-jetson',
    'cd ~/uav/taskmgr && source ./lio-env.sh && exec ../.venv/bin/python -u observed.py'],
    stdout=subprocess.PIPE,text=True)


def feed():
    global last
    with output.open('x',buffering=1) as log:
        for line in proc.stdout:
            try:
                frame=json.loads(line)
            except ValueError:
                continue
            frame['received']=datetime.now().isoformat(timespec='milliseconds')
            last=(time.monotonic(),frame)
            log.write(json.dumps(frame,ensure_ascii=False)+'\n')
    last=(time.monotonic(),dict(error='采集已结束，请检查独立 LIO 状态'))


class Monitor(BaseHTTPRequestHandler):
    def log_message(self,*args):
        pass

    def do_GET(self):
        if self.headers.get('Host')!=self.server.address:
            return self.send_error(403)
        if self.path=='/':
            body,mime=page,'text/html'
        elif self.path=='/data':
            t,f=last
            if proc.poll() is not None:
                f=dict(error='采集已结束，请检查独立 LIO 状态')
            elif time.monotonic()-t>.65:
                f=dict(error='等待新鲜点云和定位')
            body,mime=json.dumps(f).encode(),'application/json'
        else:
            return self.send_error(404)
        self.send_response(200)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(body)

try:
    with ThreadingHTTPServer(('127.0.0.1',int(os.getenv('EX5_MONITOR_PORT','0'))),Monitor) as server:
        server.address='127.0.0.1:'+str(server.server_port)
        threading.Thread(target=feed,daemon=True).start()
        url='http://'+server.address+'/'
        print(url,output,flush=True)
        if not os.getenv('KAMOME_NO_BROWSER'):
            webbrowser.open(url)
        server.serve_forever()
except KeyboardInterrupt:
    pass
finally:
    proc.terminate()
    proc.wait(timeout=5)
