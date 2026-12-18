"""Private HTTP endpoint forwarded over authenticated SSH."""
import collections
import http.server
import json
import os
from pathlib import Path
import re
import signal
import socketserver
import subprocess
import threading
import time
import uuid

ROOT = Path(__file__).resolve().parent
SOCKET = Path(os.environ["XDG_RUNTIME_DIR"]) / "uav-taskmgr/control.sock"
TASKS = {
    "check": ["python3", "-u", "worker.py", "check"],
    "mid360": ["bash", "-c", 'source ../ros_ws/install/setup.bash && exec python3 -u worker.py mid360'],
}


class Manager:
    def __init__(self):
        self.lock = threading.RLock()
        self.events = collections.deque(maxlen=40)
        self.proc = None
        self.run = self.task = self.error = None
        self.last = None
        self.detail = ""
        self.log("Taskmgr 待命")

    def log(self, msg):
        line = f"启动后 {time.monotonic():.1f}s  {msg}"
        print(line, flush=True)
        self.events.append(line)

    def start(self, task):
        with self.lock:
            if task not in TASKS or self.proc:
                return False
            p = subprocess.Popen(TASKS[task], cwd=ROOT, stdout=subprocess.PIPE,
                                 text=True, errors="replace", start_new_session=True)
            self.proc, self.task, self.run = p, task, uuid.uuid4().hex
            self.last = self.error = None
            self.detail = ""
            self.started = time.monotonic()
            self.log(f"启动 {task} {self.run} PID {p.pid}")
            threading.Thread(target=self.read, args=(p,), daemon=True).start()
            return True

    def read(self, p):
        with p.stdout:
            for line in p.stdout:
                with self.lock:
                    if self.proc is not p:
                        continue
                    if line.startswith("READY "):
                        if self.last is None:
                            self.log("数据就绪")
                        self.last = time.monotonic()
                        self.detail = line[6:].strip()[:200]
                    else:
                        self.log(line.strip()[:240])

    def stop(self, run, error=None):
        with self.lock:
            if not self.proc or run != self.run:
                return False
            p = self.proc
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(p.pid, sig)
                except ProcessLookupError:
                    break
                try:
                    p.wait(timeout=3)
                    break
                except subprocess.TimeoutExpired:
                    continue
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            p.wait()
            self.proc = None
            self.error = error
            self.log(f"{self.task} {error or '已停止'}")
            return True

    def tick(self):
        with self.lock:
            if not self.proc:
                return
            code = self.proc.poll()
            if code is not None:
                self.stop(self.run, f"进程退出 {code}")
            elif time.monotonic() - (self.last or self.started) > (3 if self.last else 15):
                self.stop(self.run, "数据更新超时" if self.last else "启动超时，未收到有效数据")

    def status(self):
        with self.lock:
            state = ("running" if self.last else "starting") if self.proc else (
                "failed" if self.error else "idle")
            return dict(state=state, task=self.task, run=self.run,
                        pid=self.proc.pid if self.proc else None, error=self.error,
                        detail=self.detail if self.proc else "", events=list(self.events))


manager = Manager()


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if not re.fullmatch(r"(localhost|127\.0\.0\.1)(:\d+)?", self.headers.get("Host", "")):
            return self.send_error(403)
        if self.path == "/" and self.command == "GET":
            data = (ROOT / "index.html").read_bytes()
            mime = "text/html"
        else:
            if self.command == "POST":
                if self.headers.get("X-Taskmgr") != "1":
                    return self.send_error(403)
                action, _, arg = self.path[1:].partition("/")
                fn = {"start": manager.start, "stop": manager.stop}.get(action)
                if not fn or not fn(arg):
                    return self.send_error(409)
            elif self.path != "/status":
                return self.send_error(404)
            data = json.dumps(manager.status(), ensure_ascii=False).encode()
            mime = "application/json"
        self.send_response(200)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_POST = do_GET


class Server(socketserver.ThreadingUnixStreamServer):
    daemon_threads = True

    def service_actions(self):
        manager.tick()

    def get_request(self):
        conn, addr = super().get_request()
        conn.settimeout(5)
        return conn, addr


if __name__ == "__main__":
    SOCKET.unlink(missing_ok=True)
    with Server(str(SOCKET), Handler) as server:
        server.serve_forever(0.25)
