"""Synthetic camera, no device connections."""
import cv2 as cv
import numpy as np
import cmath
from pattern import wrap
cv.setNumThreads(1)
OFFSET=.0808+.0024j

def render(z,angle,h,marked=True):
    frame=np.full((540,960,3),160,np.uint8)
    scale=584/(h+.1326)
    def rect(f,r,l,w,color):
        def uv(a,b):
            x=z-OFFSET+complex(a,b)*cmath.exp(1j*angle)
            return [round(479.5+scale*x.imag),round(269.5-scale*x.real)]
        cv.fillConvexPoly(frame,np.array([uv(f+i*l/2,r+j*w/2) for i,j in
                          [(1,1),(-1,1),(-1,-1),(1,-1)]]),color)
    rect(0,0,.19,.149,(188,134,87))
    for s in [-1,1]:
        rect(s*.095,0,.105,.035,(30,30,30))
    if marked: rect(.145,0,.033,.128,(30,30,30))
    return frame
