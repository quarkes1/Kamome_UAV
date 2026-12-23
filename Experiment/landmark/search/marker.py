"""Nose-up BGR 960x540. Reject ambiguous or clipped T crosses."""
import cv2 as cv
import numpy as np
import math

def detect(frame,h):
    if frame.shape!=(540,960,3) or not .3<h<1.7:return
    scale=584/(h+.1326)
    mask=(cv.subtract(frame[:,:,0],frame[:,:,2])>20).astype(np.uint8)
    mask=cv.morphologyEx(mask,cv.MORPH_CLOSE,np.ones((3,3),np.uint8))
    candidates=[]
    for contour in cv.findContours(mask,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
        if cv.contourArea(contour)<.009*scale**2:continue
        (u,v),(w,l),a=cv.minAreaRect(contour)
        if w>l:w,l,a=l,w,a-90
        if not (.11*scale<w<.19*scale and .15*scale<l<.24*scale and 1.09<l/w<1.55):continue
        a=math.radians(a)
        f=np.array([math.sin(a),-math.cos(a)])
        r=np.array([math.cos(a),math.sin(a)])
        def patch(x,y):
            xx,yy=np.meshgrid(np.linspace(*x,12),np.linspace(*y,8))
            q=np.rint([u,v]+l*(xx[...,None]*f+yy[...,None]*r)).astype(int)
            if q[:,:,0].min()<0 or q[:,:,1].min()<0 or q[:,:,0].max()>=960 or q[:,:,1].max()>=540:
                raise IndexError
            return np.median(frame[q[:,:,1],q[:,:,0]])
        try:
            scores=[]
            for s in (1,-1):
                bg=patch((s*.6,s*.88),(.51,.60))
                wings=min(max(patch((s*(x-.05),s*(x+.05)),(j*.165,j*.275)) for j in (1,-1))
                          for x in (.72,.79,.86,.93,1.,1.07))
                stem=patch((s*.37,s*.64),(-.05,.05))
                scores.append(min(bg-wings,bg-stem))
        except IndexError:continue
        if max(scores)<30 or min(scores)>15:continue
        if scores[1]>scores[0]:a+=math.pi
        candidates.append((complex((269.5-v)/scale+.0808,(u-479.5)/scale+.0024),
                           math.atan2(math.sin(a),math.cos(a))))
    if len(candidates)==1:return candidates[0]
