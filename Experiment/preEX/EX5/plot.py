"""Plot synthetic scan returns and measured Gazebo paths without GUI dependencies."""
from pathlib import Path
import sys
from verify import check, HERE
import math

root = next(p for p in HERE.parents if (p/'taskmgr/virtual.py').exists())
sys.path.insert(0,str(root/'taskmgr'))
from virtual import room_scan
from route import clearance

out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="500" viewBox="0 0 1440 500">',
       '<rect width="1440" height="500" fill="#101b2c"/>',
       '<g font-family="Noto Sans CJK SC, sans-serif" fill="#eaf3ff">']
def text(x,y,msg,size=17,color='#eaf3ff'):
    out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{msg}</text>')
def line(a,b,c,d,color='#314156',width=1):
    out.append(f'<path d="M{a} {b}L{c} {d}" stroke="{color}" stroke-width="{width}"/>')
def dot(x,y,r,color):
    out.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{color}"/>')

text(28,43,'EX5   /   Gazebo 仿真',26)
text(895,41,'上方为起飞时机头方向     ·     横轴向右     ·     单位 m',17,'#a7bdd6')
for i,title in enumerate(['虚拟雷达点云','四向平移','偏航正方形','避障平移']):
    x,y=180+360*i,263
    text(x-145,90,'0'+str(i+1)+'   '+title,21)
    scale = 35 if i==0 else 106
    for b in range(-4,5) if i==0 else range(-2,3):
        t = b*scale if i==0 else b*scale/2
        line(x+t,y-141,x+t,y+141)
        line(x-141,y+t,x+141,y+t)
    line(x-140,y,x+140,y,'#65778f')
    line(x,y-140,x,y+140,'#65778f')
    if i==0:
        scan = room_scan(0j,0,True)
        for a,b in zip(*scan[:2]):
            dot(x+b*scale,y+a*scale,1.7,'#ffb55c' if math.hypot(a,b)<2 else '#5fe1c6')
        text(x-145,447,'8 × 8 m 场地  /  720 条射线')
        text(x-145,476,'左右立柱最近回波  0.66、1.33 m',16,'#a7bdd6')
        assert abs(clearance(scan,-math.pi/2)-.66)<.01
        assert abs(clearance(scan,math.pi/2)-1.33)<.01
    else:
        name = ['cross','square','posts'][i-1]
        raw = (HERE/'evidence'/(name+'.log')).read_text()
        trace = check(name,raw)
        if i==3:
            for pos in (-.78,1.45):
                dot(x+pos*scale,y,.12*scale,'#ffb55c')
        pts = ' '.join(f'{x+r*scale:.2f},{y-f*scale:.2f}' for _,_,f,r,_,_ in trace)
        out.append(f'<polyline fill="none" stroke="#5fe1c6" stroke-width="3" points="{pts}"/>')
        for _,_,f,r,h,angle in trace[::35]:
            a,b = x+r*scale,y-f*scale
            line(a,b,a+11*math.sin(math.radians(angle)),b-11*math.cos(math.radians(angle)),'#d6f8fc',1.8)
        text(x-145,447,['左右、后前各 1 m','边长 2 m  /  顺时针','左侧跳过  /  右侧提前停止'][i-1])
        text(x-145,476,'航段高度  %.3f – %.3f m' % (min(p[4] for p in trace),max(p[4] for p in trace)),16,'#a7bdd6')
    dot(x,y,4,'#fbf5ec')
out.append('</g></svg>')
(HERE/'flight.svg').write_text('\n'.join(out))
