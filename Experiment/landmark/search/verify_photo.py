"""Replay the supplied oblique site photo with manually identified cover corners."""
import sys,math
import cv2 as cv
import numpy as np
from marker import detect
from pattern import wrap
cv.setNumThreads(1)
img=cv.imread(sys.argv[1])
src=np.float32([[538,833],[630,811],[660,853],[569,882]])*img.shape[1]/1368
dst=np.float32([[385,196],[575,196],[575,345],[385,345]])
plane=cv.warpPerspective(img,cv.getPerspectiveTransform(src,dst),(960,540))
for scale in (.37,.50,.64,.90):
    for deg in range(0,360,30):
        frame=cv.warpAffine(plane,cv.getRotationMatrix2D((480,270),deg,scale),
                            (960,540),borderValue=(165,165,165))
        result=detect(frame,.584/scale-.1326)
        assert result is not None
        error=math.degrees(wrap(result[1]-math.radians(90-deg)))
        print(scale,deg,round(error,3))
        assert abs(error)<5
