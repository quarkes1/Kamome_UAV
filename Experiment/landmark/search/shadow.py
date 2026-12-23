"""Live ROS input and a virtual follower. No MAVLink or setpoint publisher."""
import json
import struct
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
import rclpy
from rclpy.qos import qos_profile_sensor_data
from livox_ros_driver2.msg import CustomMsg
sys.path.insert(0,str(Path(__file__).resolve().parents[3]/'taskmgr'))
from cloud import unpack
from flat_route import FlatRoute

class Shadow:
    def __init__(self):
        self.latest = None
        self.route = None
        rclpy.init()
        self.node = rclpy.create_node('landmark_readonly')
        self.node.create_subscription(CustomMsg,'/livox/lidar',self.receive,
                                      qos_profile_sensor_data,raw=True)
        self.thread = threading.Thread(target=rclpy.spin,args=(self.node,),daemon=True)
        self.thread.start()

    def receive(self, raw):
        stamp = struct.unpack_from('<iI',raw,4)
        if self.latest is None or stamp > self.latest[0]:
            self.latest = (stamp,time.monotonic(),unpack(raw))

    def tick(self, folder, stamp, candidates):
        cloud = self.latest
        if cloud is None:
            return 'waiting'
        if self.route is None:
            if not (folder/'READY').exists() or time.monotonic()-cloud[1]>.20:
                return 'warming'
            plan=SimpleNamespace(height=1.45,height_only=False,route=[('landmark_search',0)])
            self.route=FlatRoute(plan,(0,0),0,stamp,lambda msg:print('SHADOW',msg,flush=True))
            self.controller=SimpleNamespace(phase='route',v=0.,h=1.45)
            self.start=stamp
        r=self.route
        c=self.controller
        if c.phase=='land' or getattr(getattr(r,'search',None),'phase',None)=='takeover':
            return r.search.phase
        c.h=r.height
        r.cloud_stamp=cloud[1]
        r.observation=next(((stamp,complex(f,right),yaw) for h,f,right,yaw in candidates
                            if abs(h-c.h)<.001),None)
        now=time.monotonic()
        r.update(now,c,r.target[:2],r.target[2],cloud[2],c.h,c.h)
        with (folder/'shadow.jsonl').open('a') as log:
            print(json.dumps(dict(elapsed=now-self.start,phase=r.search.phase,
                cloud_age=now-cloud[1],virtual_target=r.target,virtual_height=r.height,
                search_seconds=r.search.search_time,observed=r.observation is not None)),file=log)
        return r.search.phase

    def close(self):
        rclpy.try_shutdown()
        self.thread.join(2)
        self.node.destroy_node()
