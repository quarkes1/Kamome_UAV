# K230 · 原地偏航观测

飞机按[偏航脚本](yaw.kmgr)在目标高度 0.8 m 依次转到初始机头的 +45°、−45° 和 0°。相机只录像，飞行结束后才比较图像和里程计。2026 年 12 月 23 日第一次起飞时地标被吹走，第二次才取得可比数据。要复现视觉参与控制的任务，请看[地标搜索实验](search/README.md)。

分析采用[双框台架初值](../../docs/HARDWARE.md#双框偏移初测)，前 80.8 mm、右 2.4 mm。0.8 m 是相对起飞高度，计算影像尺度还要考虑镜头到起飞面的距离。

## 复现仿真与现场采集

[仿真记录](../../logs/261223/landmark/gazebo.log) 使用 EX6 冻结版本，route.py、flight.py、kmgr.py 摘要与板端一致。无真实图像或真实控制输出。复现时独占 PX4 仿真实例 4。

```bash
stage=$(bash Experiment/preEX/EX6/ex6.sh check | tail -1 | cut -d' ' -f2)
GZ_IP=127.0.0.1 KAMOME_KLOG="$stage/yaw.klog" "$stage/ptaskmgr" --sitl "$PWD/Experiment/landmark/yaw.kmgr"
```

在 Jetson 的 `~/uav` 中，将 `run` 设为本轮尚不存在的绝对目录。先确认录像帧数增长，再由现场飞手按既有联锁操作。任务经过 Taskmgr 发布，偏航任务成功后会自动重新进入等待流程，禁止重复触发。退出前确认落地上锁。录像独立于控制，故障或到时不会改变飞行状态。

```bash
source .venv/bin/activate
python Experiment/landmark/record.py "$run" --seconds 300
```

录像结束后，将 `height_csv` 和 `map_klog` 分别设为同轮高度 CSV 与点云日志的路径。然后在同一环境执行以下命令。

```bash
python Experiment/landmark/detect.py "$run"
python Experiment/landmark/align.py "$run" "$height_csv" "$map_klog"
```

录制时可从另一终端创建本轮目录下的 `STOP` 文件提前收尾。高度与地图取自 `~/.local/state/kamome/height/` 和 `maps/`，保留原文件名。

### 对齐时间与解释候选框

`camera.mjpg` 为原始连续 JPEG，`frames.csv` 为接收时间和字节索引，`status.jsonl` 为任务状态。按本机单调时钟匹配高度，按 klog 文件名的系统时间及录像启动时钟对估算 LIO 时刻。时钟跳变会导致错配，接收时间含相机和 USB 延迟。高度相差超过 100 ms 或 LIO 相差超过 250 ms 留空。

`candidates.csv` 为旋转 180° 后的候选框，可能一帧多个或无结果。方框角度模 90°，需要通过连续跟踪和独立航向消除歧义。需确认地标固定、核对双框身份，区分实际机体平移和相机旋转产生的位移。禁止将漏检当作零偏移。台架记录位于 Jetson ~/uav/logs/261223/landmark-bench。

## 第一次起飞因地标移位中止

[起飞片段](../../logs/261223/landmark/attempt01/takeoff.mp4) 取自 Jetson 开机后 718 至 731 秒，原始帧号 5662 至 6046，旋转 180° 后按 30 fps 预览。时间分析使用 [对时记录](../../logs/261223/landmark/attempt01/aligned.csv)。地标被吹离原位，ToF 从 16 cm 降至 6 cm，最后记录 PX4 相对升高 0.235 m、ToF 相对升高 −0.100 m。下一次检查触发位置偏离保护，触发瞬间未写入高度表。未完成定高偏航，不作有效标定。任务退出不能证明已落地上锁。再次试验前确认地标固定、测距光路通畅及独立落地上锁反馈。

## 第二次实飞的航向对照

任务 `d80b26f607e1497f9c9e9b75dc9aa6ce` 于当天完成。飞手报告飞行正常，任务日志三段结束航向 +44.9°、−44.9°、+0.1°，14:06:38 确认落地上锁。Jetson 原始录像保存在 ~/uav/logs/261223/landmark-yaw02。[飞行片段](../../logs/261223/landmark/attempt02/flight.mp4) 截取开机后 1172–1212 s，共 1184 帧，预览为固定 29.6 fps。精确帧时刻见 [对时表](../../logs/261223/landmark/attempt02/aligned.csv)。

在本机日志目录使用带 OpenCV 和 NumPy 的 Python 运行 [cover.py](../../logs/261223/landmark/attempt02/cover.py)。机头朝上图像按蓝色通道减红色通道大于 20 分割，最大轮廓拟合旋转矩形。1183.60–1203.05 s 的 576 帧均有尺寸合格候选。物体长轴取反表示机体偏航，存在 180° 歧义。按以下窗口分别取中位数，视觉和 LIO 各自减去首次悬停中位数。

| 开机后秒数 | 视觉相对角 | LIO 相对角 | ToF 相对升高 |
|---|---:|---:|---:|
| 1184–1186 | 0° | 0° | 0.79 m |
| 1189–1192 | +45.00° | +45.33° | 0.82 m |
| 1196–1198 | −44.40° | −44.26° | 0.84 m |
| 1201–1203 | 0.00° | +0.64° | 0.85 m |

此对比只验证各保持段相对航向的一致性。PX4 相对高度在这些窗口中位数约 0.94–0.96 m。固定带、姿态倾斜、机体平移与时延均可能影响结果。未据此修改相机外参或飞控参数。

两轮偏航实验的原始 MJPEG 保留在本机 `logs/261223/landmark/attempt01/takeoff.mjpg` 与 `logs/261223/landmark/attempt02/flight.mjpg`，仓库验收记录使用对应 MP4 和时间戳。
