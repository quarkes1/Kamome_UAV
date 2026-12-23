"""EX5 read-only observation test on the independent LIO stream. No PX4 interface."""
import json
import os
from pathlib import Path
import struct
import time
import numpy as np
from obstacle_map import Memory, centers, RADIUS, PAD, CELL, keys as voxel_keys
from flight_guard import corridor
from sphere import FLOOR_BAND, Mount
from collections import deque

DIRECTIONS = {'前':(1,0),'右':(0,1),'后':(-1,0),'左':(0,-1)}


class FlatReference:
    """One fixed level relative to the initial LIO position, never a flight input."""
    def __init__(self):
        self.samples=deque(maxlen=12)
        self.level=None
        self.support=0
        self.tiles=np.empty(0,dtype=np.int64)

    def update(self,mem):
        if self.level is not None or mem.fault or mem.pose is None:
            return
        pos,rot=mem.pose
        offset=pos-mem.anchor
        if np.linalg.norm(offset)>.04 or rot[2,2]<.96:
            self.samples.clear()
            return
        world=rot@mem.scan+offset[:,None]
        rho2=np.sum(world[:2]**2,axis=0)
        world=world[:,(rho2>.15**2)&(rho2<6.**2)&(world[2]<-.03)&(world[2]>-2.)]
        # Use the exact same XY bins for evidence, live returns and memory.
        ids,inv=np.unique(voxel_keys(world)//256,return_inverse=True)
        lo=np.full(len(ids),np.inf)
        hi=-lo.copy()
        np.minimum.at(lo,inv,world[2])
        np.maximum.at(hi,inv,world[2])
        self.samples.append((ids,lo,hi))
        if len(self.samples)<12:
            return
        # Equal votes per horizontal cell across time, even in a single sector.
        keys,lo,hi=(np.concatenate(a) for a in zip(*self.samples))
        ids,inv,n=np.unique(keys,return_inverse=True,return_counts=True)
        low=np.full(len(ids),np.inf)
        high=-low.copy()
        np.minimum.at(low,inv,lo)
        np.maximum.at(high,inv,hi)
        keep=(n>=3)&(high-low<=.03)
        ids=ids[keep]
        z=(low[keep]+high[keep])*.5
        if len(z)<32:
            return
        # Densest 4 cm band, reject competing lower surfaces and tiny patches.
        order=np.sort(z)
        size=np.searchsorted(order,order+.04,side='right')-np.arange(len(z))
        i=int(size.argmax())
        level=float(np.median(order[i:i+size[i]]))
        mask=np.abs(z-level)<=.02
        xy=np.array([ids[mask]//256,ids[mask]%256])*CELL
        if (mask.sum()<max(32,.55*len(z)) or level>-.06 or
                np.count_nonzero(z<level-.04)>=max(5,.04*len(z)) or
                np.min(np.ptp(xy,axis=1))<.40):
            return
        self.level=level
        self.support=int(mask.sum())
        self.tiles=ids[mask]

def proximity(points, margin=0., lever=.30):
    # MID-360 (-forward,right,up), centred XY, unknown lever arm up to .30 m.
    x,y,z=points
    d2=x*x+y*y+(z+np.clip(-z,0.,lever))**2
    if not d2.size:
        return None
    i=int(d2.argmin())
    return dict(hit=bool(d2[i]<=(RADIUS+margin)**2+1e-7),
                distance=round(float(np.sqrt(d2[i])),3),
                fru=np.round([-float(x[i]),float(y[i]),float(z[i])],3).tolist())


def report(mem,ref=None):
    if mem.fault or mem.pose is None or not len(mem.ids):
        return {'error':mem.fault or '无可用地图'}
    pos,rot=mem.pose
    raw=mem.scan
    valid=np.isfinite(raw).all(axis=0)&(np.sum(raw**2,axis=0)>.001**2)
    if not valid.any() or rot[2,2]<.96:
        return {'error':'回波或姿态无效'}
    if mem.frames<12:
        return {'error':f'正在建图 {mem.frames}/12'}
    xyz=centers(mem.ids)+mem.anchor[:,None]
    scan=raw[:,valid]
    level=ref.level if ref is not None else None
    lever=max(.30,-level) if level is not None else .30
    raw_live=proximity(scan,lever=lever)
    raw_history=proximity(rot.T@(xyz-pos[:,None]),PAD,lever)
    floor=None
    if level is not None:
        # Filter only in this view. The underlying memory retains all evidence.
        local=rot@scan+(pos-mem.anchor)[:,None]
        ground=(np.abs(local[2]-level)<=FLOOR_BAND)&np.isin(voxel_keys(local)//256,ref.tiles)
        cells=(mem.low>=level-FLOOR_BAND)&(mem.high<=level+FLOOR_BAND)
        cells[cells]=np.isin(mem.ids[cells]//256,ref.tiles)
        floor=dict(level=round(level,4),support=ref.support,
                   points=int(ground.sum()),cells=int(cells.sum()))
        scan=scan[:,~ground]
        xyz=xyz[:,~cells]
    live=proximity(scan,lever=lever)
    history=proximity(rot.T@(xyz-pos[:,None]),PAD,lever)
    if not xyz.size:
        return dict(error='当前地图只有地面回波，无法检查航段')
    forward=-rot[:2,0].copy()
    forward/=np.linalg.norm(forward)
    right=np.array([forward[1],-forward[0]])
    start=pos.copy()
    start[2]+=.8
    paths={}
    mount=Mount(0.,0.,None,lever)
    for name,(f,r) in DIRECTIONS.items():
        end=start.copy()
        end[:2]+=.8*(f*forward+r*right)
        paths[name]=corridor(xyz,start,end,.8,mount)
    return dict(frames=mem.frames,cells=len(mem.ids),live=live,history=history,
                lift=corridor(xyz,pos,start,.8,mount),paths=paths,floor=floor,
                unfiltered=dict(live=raw_live,history=raw_history))


def main():
    import rclpy
    from rclpy.qos import qos_profile_sensor_data as qos
    from nav_msgs.msg import Odometry
    from livox_ros_driver2.msg import CustomMsg
    from cloud import unpack
    import socket
    import http.client

    def lio():
        sock=socket.socket(socket.AF_UNIX)
        sock.settimeout(1.)
        with sock:
            sock.connect(str(Path(os.environ['XDG_RUNTIME_DIR'])/'uav-taskmgr/control.sock'))
            sock.sendall(b'GET /status HTTP/1.0\r\nHost: localhost\r\n\r\n')
            response=http.client.HTTPResponse(sock)
            response.begin()
            s=json.load(response)
        if s['task']!='lio' or s['state']!='running' or s['mission_saved']:
            raise SystemExit('需要独立 LIO，且无已保存任务')
        return s['run']

    run=lio()
    rclpy.init()
    node=rclpy.create_node('ex5_observed_only')
    mem=Memory()
    ref=FlatReference()
    scans={}
    last_rx=last_send=0.
    def scan(raw):
        sec,ns=struct.unpack_from('<iI',raw,4)
        scans[sec+ns*1e-9]=(unpack(raw).copy(),time.monotonic())
        if len(scans)>8:
            del scans[min(scans)]
    def odom(msg):
        nonlocal last_rx,last_send
        if not scans or msg.header.frame_id!='camera_init' or msg.child_frame_id!='body':
            return
        t=msg.header.stamp.sec+msg.header.stamp.nanosec*1e-9
        k=min(scans,key=lambda x:abs(t-x))
        if abs(t-k)>.13 or (mem.last is not None and k<=mem.last):
            return
        points,rx=scans.pop(k)
        if time.monotonic()-rx>.35:
            return
        p=msg.pose.pose.position
        q=msg.pose.pose.orientation
        mem.observe(k,points,(p.x,p.y,p.z,q.w,q.x,q.y,q.z))
        ref.update(mem)
        last_rx=time.monotonic()
        if last_rx-last_send>=.16:
            print(json.dumps(report(mem,ref),ensure_ascii=False,allow_nan=False),flush=True)
            last_send=last_rx
    node.create_subscription(CustomMsg,'/livox/lidar',scan,qos,raw=True)
    node.create_subscription(Odometry,'/Odometry',odom,qos)
    try:
        next_check=time.monotonic()+.5
        while rclpy.ok():
            rclpy.spin_once(node,timeout_sec=.05)
            now=time.monotonic()
            if now>=next_check:
                if lio()!=run:
                    break
                next_check=now+.5
            if now-last_rx>.35 and now-last_send>.35:
                print('{"error":"等待新鲜点云和定位"}',flush=True)
                last_send=now
    except (KeyboardInterrupt,BrokenPipeError):
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__=='__main__':
    main()
