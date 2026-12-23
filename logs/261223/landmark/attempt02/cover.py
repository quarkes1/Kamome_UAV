import csv,cv2 as c,numpy as n,math
c.setNumThreads(2)
r=list(csv.DictReader(open('aligned.csv')))
frames=list(csv.DictReader(open('frames.csv')))
base=next(int(x['offset']) for x in frames if int(x['monotonic_ns'])>=1172000000000)
f=open('flight.mjpg','rb')
out=csv.writer(open('cover.csv','w'))
out.writerow('frame,t,u,v,visual_deg,w,h,lio_deg,tof_up'.split(','))
for row,x in zip(r,frames):
 t=float(row['monotonic_s'])
 if not 1183.6<=t<1203.05:continue
 f.seek(int(x['offset'])-base);a=c.imdecode(n.frombuffer(f.read(int(x['bytes'])),n.uint8),c.IMREAD_REDUCED_COLOR_2)[::-1,::-1]
 d=c.subtract(a[:,:,0],a[:,:,2])
 m=c.morphologyEx((d>20).astype('uint8'),c.MORPH_OPEN,n.ones((4,4),n.uint8))
 p=max(c.findContours(m,c.RETR_EXTERNAL,c.CHAIN_APPROX_SIMPLE)[0],key=c.contourArea)
 (u,v),(w,h),ang=c.minAreaRect(p)
 if w>h:w,h,ang=h,w,ang-90
 if not 65<w<140 or not 85<h<160:continue
 yaw=math.degrees(float(row['yaw_rad']))
 angle=-ang+180*round(ang/180)
 out.writerow([x['index'],t,2*u+.5,2*v+.5,angle,2*w,2*h,yaw,row['tof_up_m']])
