"""Send the GC2093 image through CanMV's virtual display and USB JPEG encoder."""
import os
import time

from media.display import Display
from media.media import MediaManager
from media.sensor import Sensor

WIDTH = 1920
HEIGHT = 1080
SENSOR_FPS = 60
JPEG_QUALITY = 85

sensor = Sensor(width=WIDTH, height=HEIGHT, fps=SENSOR_FPS)
sensor.reset()
sensor.set_framesize(width=WIDTH, height=HEIGHT)
sensor.set_pixformat(Sensor.YUV420SP)
Display.bind_layer(**sensor.bind_info(), layer=Display.LAYER_VIDEO1)
Display.init(Display.VIRT, width=WIDTH, height=HEIGHT, fps=SENSOR_FPS,
             to_ide=True, quality=JPEG_QUALITY)
MediaManager.init()

try:
    sensor.run()
    while True:
        os.exitpoint()
        time.sleep_ms(50)
finally:
    sensor.stop()
    Display.deinit()
    MediaManager.deinit()
