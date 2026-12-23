"""Offline square candidates only. Does not infer identity or unambiguous heading."""
import cv2 as cv
import numpy as np
import csv
import sys
from pathlib import Path

def squares(gray):
    large = contours(gray, False)
    return large + contours(gray, True)


def contours(gray, small):
    if not small: gray=cv.resize(gray,(960,540),interpolation=cv.INTER_AREA)
    if small: gray=gray.astype(np.float32)
    hi=cv.subtract(cv.GaussianBlur(gray,(0,0),2 if small else 5),gray)
    found=[]
    for threshold in ((2.5,2) if small else (4,3,2,7)):
        mask=cv.morphologyEx((hi>threshold).astype('uint8'),cv.MORPH_CLOSE,np.ones((5,5) if small else (3,3),np.uint8))
        for contour in cv.findContours(mask,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
            area=cv.contourArea(contour)
            if not (900<area<10000 if small else 2500<=area<62500): continue
            if small:
                contour=cv.convexHull(contour)
                if area < .68*cv.contourArea(contour): continue
                area=cv.contourArea(contour)
            quad=cv.approxPolyDP(contour,.035*cv.arcLength(contour,True),True)
            if len(quad)!=4 or not cv.isContourConvex(quad): continue
            p=quad.reshape(4,2).astype(float)
            edges=np.roll(p,-1,axis=0)-p
            lengths=np.linalg.norm(edges,axis=1)
            if lengths.max()>1.18*lengths.min() or area<.85*lengths.mean()**2: continue
            unit=edges/lengths[:,None]
            if abs((unit*np.roll(unit,1,axis=0)).sum(axis=1)).max()>.2: continue
            center=p.mean(axis=0)
            if any(np.linalg.norm(center-q[:2])<lengths.mean()*.2 for q in found): continue
            angle=np.angle(np.mean((unit[:,0]+1j*unit[:,1])**4),deg=True)/4
            found.append(np.array([*center,lengths.mean(),angle]))
    if small: return found
    return [q * [2,2,2,1] + [.5,.5,0,0] for q in found]

def run(path):
    cap=cv.VideoCapture(str(path/'camera.mjpg'))
    if not cap.isOpened(): raise IOError(path)
    with (path/'candidates.csv').open('x',newline='') as f:
        w=csv.writer(f)
        w.writerow(['frame','u','v','side_px','clockwise_mod90_deg'])
        i=0
        while True:
            ok,frame=cap.read()
            if not ok:break
            gray=cv.rotate(cv.cvtColor(frame,cv.COLOR_BGR2GRAY),cv.ROTATE_180)
            for square in squares(gray):w.writerow([i,*square.round(3)])
            i+=1
    print(i,'decoded')
if __name__=='__main__':
    run(Path(sys.argv[1]))
