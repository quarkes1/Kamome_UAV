"""Verify bag/video overlap and receive gaps after closing both writers."""
import csv,json,sys,statistics
from pathlib import Path
from rosbag2_py import SequentialReader, StorageOptions, ConverterOptions
p=Path(sys.argv[1])
reader=SequentialReader()
reader.open(StorageOptions(uri=str(p/'lidar'),storage_id='mcap'), ConverterOptions('',''))
samples={k:[] for k in ('/livox/lidar','/livox/imu','/Odometry')}
while reader.has_next():
    name,_,stamp=reader.read_next()
    if name in samples:samples[name].append(stamp)
meta=json.loads((p/'video/meta.json').read_text())
with (p/'video/frames.csv').open() as f:
    samples['camera']=[int(x['monotonic_ns'])-meta['monotonic_ns']+meta['unix_ns'] for x in csv.DictReader(f)]
if (p/'first-ready').exists():
    threshold=int((p/'first-ready').read_text())
    samples={k:[t for t in v if t>=threshold] for k,v in samples.items()}
    print("after warmup")
for k,v in samples.items():
    if len(v)<2:raise ValueError(f'Missing {k}')
    gaps=[(b-a)/1e6 for a,b in zip(v,v[1:])]
    print(k,len(v),'median_ms',round(statistics.median(gaps),2),'max_ms',round(max(gaps),2))
    if min(gaps)<0:raise ValueError('Clock reversal')
overlap=(min(v[-1] for v in samples.values())-max(v[0] for v in samples.values()))/1e9
print('overlap_s',round(overlap,3))
if overlap<=0:raise ValueError('No overlap')
