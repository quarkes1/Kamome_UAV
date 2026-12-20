"""Stationary fixture only. Read two LIO tracks without opening PX4."""
import math,time,json
import rclpy
from nav_msgs.msg import Odometry
from rclpy.qos import qos_profile_sensor_data
rclpy.init()
node=rclpy.create_node('compare_lio')
data={'filtered':[], 'reference':[]}
def collect(key,msg):
    p=msg.pose.pose.position
    data[key].append((time.monotonic(),p.x,p.y,p.z))
for k,topic in [('filtered','/Odometry'),('reference','/reference')]:
    node.create_subscription(Odometry,topic,lambda m,key=k:collect(key,m),qos_profile_sensor_data)
start=time.monotonic()
while time.monotonic()-start<75:
    rclpy.spin_once(node,timeout_sec=.1)
    if all(len(v)>15 for v in data.values()):
        break
assert all(len(v)>15 for v in data.values())
start=time.monotonic()
print('READY',flush=True)
for v in data.values(): v.clear()
while time.monotonic()-start<90:
    rclpy.spin_once(node,timeout_sec=.1)
for k,v in data.items():
    print(k,json.dumps(dict(count=len(v),max_gap=max(b[0]-a[0] for a,b in zip(v,v[1:])),
         max_xy=max(math.dist(s[1:3],v[0][1:3]) for s in v),end_xy=math.dist(v[0][1:3],v[-1][1:3]))))
