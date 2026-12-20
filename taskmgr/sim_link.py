"""Stream simulated state to an isolated FAST-LIO2 process over authenticated SSH."""
import json
import os
import subprocess
import threading
import time
from ev import ExternalVision


class Link:
    def __init__(self):
        overlay='lio_filter_ws' if os.getenv("KAMOME_FREE_SPACE")=="1" else 'lio_ws'
        options='export KAMOME_FREE_SPACE=1; ' if overlay=='lio_filter_ws' else ''
        if os.getenv("KAMOME_MOVING")=="1":
            options+='export KAMOME_MOVING=1; '
        self.proc=subprocess.Popen(['ssh','-T','-o','BatchMode=yes','-o','StrictHostKeyChecking=yes',
            '-i',os.environ['JETSON_SSH_KEY'],os.environ['JETSON_HOST'],
            'cd ~/uav && source '+overlay+'/install/setup.bash && '
            'ROS_DOMAIN_ID=163 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST '
            'exec systemd-run --user --pipe --wait --collect --quiet -p RuntimeMaxSec=140 '
            '--working-directory="$PWD" bash -c "source '+overlay+'/install/setup.bash && '+options+
            'export ROS_DOMAIN_ID=163 ROS_AUTOMATIC_DISCOVERY_RANGE=LOCALHOST; exec python3 -u Experiment/EX4/sim_lio.py"'],
            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,bufsize=1)
        self.ev=ExternalVision()
        self.latest=None
        self.used=None
        self.last_warn=0
        threading.Thread(target=self.read,daemon=True).start()

    def read(self):
        for line in self.proc.stdout:
            self.latest=json.loads(line)

    def send(self, mav, pose, quaternion, imu):
        x,y,z=pose
        a,g=imu.linear_acceleration,imu.angular_velocity
        self.proc.stdin.write(json.dumps([time.monotonic(),x,y,z,a.x,a.y,a.z,g.x,g.y,g.z,*quaternion])+'\n')
        current=self.latest
        if current is not None and current is not self.used:
            self.used=current
            try:
                self.ev.forward(mav,*current)
            except ValueError as e:
                print(e,flush=True)

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.terminate()
