"""Top-mounted MID-360. No floor returns required."""
import numpy as np


def scan(xyz):
    x,y,z = xyz
    radius = np.sqrt(x*x+y*y+z*z)
    valid = np.isfinite(radius) & (radius > .10) & (radius < 100)
    # Negative X faces the nose. Exclude the body and isolated close returns.
    forward = valid & (-x > np.abs(y)) & (np.abs(z)<.5)
    nearest = float(np.percentile(radius[forward], 5)) if forward.sum() >= 10 else None
    return int(valid.sum()), nearest


def unpack(payload):
    import struct
    if payload[:2] != b'\x00\x01':
        raise ValueError('Expected little-endian ROS CDR')
    size, = struct.unpack_from('<I',payload,12)
    offset = 4 + ((12+size+7)&~7)
    count, = struct.unpack_from('<I',payload,offset+8)
    length, = struct.unpack_from('<I',payload,offset+16)
    if count != length or count > 200000 or len(payload)<offset+19+20*count:
        raise ValueError('Malformed point cloud')
    return np.ndarray((3,count),dtype='<f4',buffer=payload,offset=offset+24,strides=(4,20))
