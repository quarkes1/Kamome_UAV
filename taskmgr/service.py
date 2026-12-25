"""Private HTTP endpoint forwarded over authenticated SSH."""
import hashlib
from kmgr import parse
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
STORE = Path.home() / ".local/state/kamome"
MISSION = STORE / "current.kmgr"
PROFILE = os.environ.get("KAMOME_MISSION_PROFILE", "bench")
if PROFILE not in ("bench", "flight"):
    raise ValueError("Unknown mission profile")



def save_plan(raw):
    parse(raw.decode())
    STORE.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = STORE / (uuid.uuid4().hex + ".tmp")
    try:
        with temp.open("xb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        temp.replace(MISSION)
        fd = os.open(STORE, os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)
    finally:
        temp.unlink(missing_ok=True)
    return hashlib.sha256(MISSION.read_bytes()).hexdigest()


TASKS = {
    "mission": ["bash", "-c", 'source ./lio-env.sh && exec ../.venv/bin/python -u flight.py "$1" "$2"', "kmgr", str(MISSION), "--dry" if PROFILE == "bench" else "--mission"],
    "check": ["python3", "-u", "worker.py", "check"],
    "lio": ["bash", "-c", 'source ./lio-env.sh && exec python3 -u worker.py lio'],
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
        self.recovery = None
        self.retry_recovery = 0.
        self.log("Taskmgr 待命")

    def log(self, msg):
        line = f"启动后 {time.monotonic():.1f}s  {msg}"
        print(line, flush=True)
        self.events.append(line)

    def boot(self):
        STORE.mkdir(mode=0o700, parents=True, exist_ok=True)
        marker = STORE / "mission.failed"
        if marker.is_file():
            self.task, self.error = "mission", marker.read_text().strip() or "任务失败"
            return False
        return self.prepare()

    def stop_recovery(self):
        if self.recovery is not None:
            self.recovery.terminate()
            try:
                self.recovery.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self.recovery.kill()
                self.recovery.wait()
            self.recovery = None

    def recover(self):
        now = time.monotonic()
        if self.recovery is not None:
            code = self.recovery.poll()
            if code is None:
                return
            self.recovery = None
            if code == 0:
                try:
                    (STORE / "mission.failed").unlink(missing_ok=True)
                except OSError as exc:
                    self.log(f"无法清除已复位任务的失败标记：{exc}")
                else:
                    self.error = None
                    self.task = self.run = None
                    self.detail = ""
                    self.log("SA 两次触发并上锁，恢复任务待命")
                    self.prepare()
            self.retry_recovery = now + 2
        elif now >= self.retry_recovery:
            self.retry_recovery = now + 2
            try:
                self.recovery = subprocess.Popen([ROOT.parent / ".venv/bin/python", ROOT / "recover.py"])
            except OSError as exc:
                self.log(f"无法监听 SA 恢复：{exc}")

    def prepare(self, *, published=False):
        with self.lock:
            if self.proc or not MISSION.is_file():
                return False
            try:
                plan = parse(MISSION.read_text())
                if plan.qr_offset is not None and not published:
                    self.log("二维码接续任务为单次试验，需重新发布")
                    return False
                return self.start("mission")
            except (ValueError, OSError) as exc:
                self.error = str(exc)
                self.log("任务未启动 " + self.error)
                return False

    def publish(self, raw):
        with self.lock:
            if self.proc:
                raise ValueError("已有任务运行")
            digest = save_plan(raw)
            return dict(sha256=digest, started=self.prepare(published=True), profile=PROFILE)

    def start(self, task):
        with self.lock:
            if task not in TASKS or self.proc:
                return False
            self.stop_recovery()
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
        last_phase = None
        with p.stdout:
            for line in p.stdout:
                with self.lock:
                    if self.proc is not p:
                        continue
                    if line.startswith("READY "):
                        if self.last is None:
                            self.log("数据就绪")
                        if self.task == "mission" and self.last is None:
                            (STORE / "mission.failed").unlink(missing_ok=True)
                        self.last = time.monotonic()
                        self.detail = line[6:].strip()[:240]
                        phase = self.detail.split(" · ")[0]
                        if self.task == "mission" and phase != last_phase:
                            self.log(self.detail)
                            last_phase = phase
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
            if self.task == "mission" and error:
                (STORE / "mission.failed").write_text(error + "\n")
            self.log(f"{self.task} {error or '已停止'}")
            return True

    def tick(self):
        with self.lock:
            if not self.proc:
                if self.task == "mission" and self.error and MISSION.is_file():
                    self.recover()
                return
            code = self.proc.poll()
            if code is not None:
                completed = self.task == "mission" and code == 0
                self.stop(self.run, None if completed else f"进程退出 {code}")
                if completed:
                    self.prepare()
            elif time.monotonic() - (self.last or self.started) > (3 if self.last else 15):
                self.stop(self.run, "数据更新超时" if self.last else "启动超时，未收到有效数据")

    def status(self):
        with self.lock:
            state = ("running" if self.last else "starting") if self.proc else (
                "failed" if self.error else "idle")
            return dict(profile=PROFILE, mission_saved=MISSION.is_file(), state=state, task=self.task, run=self.run,
                        pid=self.proc.pid if self.proc else None, error=self.error,
                        detail=(self.detail if self.proc else "等待 SA 两次触发并上锁复位"
                                if self.task == "mission" and self.error else ""),
                        events=list(self.events))


manager = Manager()
sample_lock = threading.Lock()
sample = {}
sample_time = 0.0


def health():
    global sample, sample_time
    with manager.lock:
        if manager.task == "mission" and manager.proc:
            recent = manager.last and time.monotonic() - manager.last < 2
            return {"PX4 / MID-360": dict(state="busy" if recent else "warn",
                    detail=manager.detail if recent else "等待任务状态，未独立采样")}
    with sample_lock:
        if not sample or time.monotonic() - sample_time > 1:
            try:
                raw = subprocess.check_output([ROOT.parent / ".venv/bin/python", ROOT / "health.py"],
                                              timeout=6, text=True)
                sample = json.loads(raw)
            except (OSError, ValueError, subprocess.SubprocessError):
                sample = {"采样器": {"state": "warn", "detail": "采样失败或超时"}}
            sample_time = time.monotonic()
        rows = sample.copy()
    with manager.lock:
        state, detail = "idle", "采集未运行"
        if manager.task in ("mid360", "lio"):
            if manager.proc:
                if manager.last and time.monotonic() - manager.last < 2:
                    state, detail = "ok", manager.detail
                else:
                    state, detail = "warn", "等待有效点云和 IMU"
            elif manager.error:
                state, detail = "warn", manager.error
        rows["MID-360"] = dict(state=state, detail=detail)
    return rows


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
                if self.path in ("/mission", "/clear", "/prepare"):
                    with manager.lock:
                        if manager.proc:
                            return self.send_error(409)
                        try:
                            if self.path == "/mission":
                                size = int(self.headers.get("Content-Length", "0"))
                                if not 0 < size <= 4096:
                                    return self.send_error(400)
                                raw = self.rfile.read(size)
                                if len(raw) != size:
                                    return self.send_error(400)
                                result = manager.publish(raw)
                            elif self.path == "/prepare":
                                if not manager.prepare():
                                    return self.send_error(409)
                                result = manager.status()
                            else:
                                manager.stop_recovery()
                                MISSION.unlink(missing_ok=True)
                                (STORE / "mission.failed").unlink(missing_ok=True)
                                manager.error = None
                                result = {"mission_saved": False}
                        except ValueError:
                            return self.send_error(400)
                        self.send_response(200)
                        self.send_header("Content-Type", "application/json")
                        self.end_headers()
                        self.wfile.write(json.dumps(result).encode())
                        return
                action, _, arg = self.path[1:].partition("/")
                fn = {"start": manager.start, "stop": manager.stop}.get(action)
                if not fn or arg == "mission" or not fn(arg):
                    return self.send_error(409)
            elif self.path not in ("/status", "/health"):
                return self.send_error(404)
            data = json.dumps(health() if self.path == "/health" else manager.status(), ensure_ascii=False).encode()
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
        manager.boot()
        server.serve_forever(0.25)
