"""Taskmgr stationary perception check. No MAVLink connection or flight command."""
import json
from pathlib import Path
import subprocess
import time
import urllib.request

import cv2 as cv
import numpy as np

from marker import detect
from shadow import Shadow

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def main():
    cv.setNumThreads(1)
    folder = ROOT / 'logs' / time.strftime('%y%m%d') / 'search' / ('probe-' + str(time.time_ns()))
    print('READY 只读检查', folder, flush=True)
    worker = subprocess.Popen(['python3', '-u', 'worker.py', 'lio'], stdout=subprocess.DEVNULL)
    capture = shadow = None
    try:
        shadow = Shadow()
        capture = subprocess.Popen(['bash', str(HERE/'capture.sh'), str(folder), '108'])
        start = time.monotonic()
        next_report = start
        frames = hits = 0
        while not folder.is_dir():
            if capture.poll() is not None or time.monotonic()-start>7:
                raise RuntimeError('采集未启动')
            time.sleep(.1)
        with (folder/'probe.jsonl').open('x',buffering=1) as log:
            while capture.poll() is None:
                if worker.poll() is not None or time.monotonic()-start>130:
                    raise RuntimeError('传感器进程异常或采集未正常结束')
                with urllib.request.urlopen('http://127.0.0.1:8766/snapshot.jpg',timeout=1) as resp:
                    raw=resp.read()
                stamp=time.monotonic()
                img=cv.imdecode(np.frombuffer(raw,np.uint8),cv.IMREAD_REDUCED_COLOR_2)
                if img is None or img.shape!=(540,960,3):
                    raise ValueError('无效画面')
                # Multi-scale negative test only, no claim of measured flight altitude.
                candidates=[]
                for h in (.60,.8,1.1,1.45):
                    found=detect(img[::-1,::-1],h)
                    if found:
                        z,a=found
                        candidates.append([h,z.real,z.imag,a])
                phase=shadow.tick(folder,stamp,candidates)
                frames+=1
                hits+=bool(candidates)
                print(json.dumps([stamp,candidates]),file=log)
                if stamp>=next_report:
                    ready=(folder/'READY').exists()
                    print(f'READY 只读 K230 {frames} 帧 · T 候选 {hits} · 联录 {ready} · 只读航段 {phase}',flush=True)
                    next_report=stamp+.75
                time.sleep(.07)
        if capture.returncode or not (folder/'first-ready').exists() or frames<100:
            raise RuntimeError('联录未就绪或帧数不足')
        print('READY 回读验证 MCAP',flush=True)
        with (folder/'audit.log').open('x') as log:
            subprocess.run(['python3',str(HERE/'audit.py'),str(folder)],stdout=log,check=True)
        print('只读检查结束',folder,frames,hits,flush=True)
    finally:
        if capture and capture.poll() is None:
            if folder.is_dir():
                (folder/'STOP').touch()
            try:
                capture.wait(2)
            except subprocess.TimeoutExpired:
                capture.terminate()
        if shadow is not None:
            shadow.close()
        if worker.poll() is None:
            worker.terminate()
            worker.wait(2)


if __name__=='__main__':
    main()
