# EX3 · FAST-LIO2 独立里程计

本实验让 MID-360 和 FAST-LIO2 独立运行，检查静止时的位置漂移和消息间隔。2026 年 12 月 19 日的 155 帧样本约为 10.23 Hz，最大水平偏移 1.82 cm。机架当时无法安全移动，已知位移与回原点误差仍待测。[EX4](../EX4/README.md)才把定位接入飞控。

全程隔离动力，不向 PX4 注入位置或发送运动指令。避免同时运行其他 Livox 驱动或同名里程计发布者。

## 构建定位和时钟工作区

Jetson 先按[复建手册](../../docs/REBUILD.md)准备 Jazzy、Livox ROS 2、PCL、Eigen、tf2_ros 和 pcl_conversions。开发机执行 `bash Experiment/EX3/prepare.sh`。脚本下载 [HKU-MARS FAST_LIO ROS2](https://github.com/hku-mars/FAST_LIO/tree/cc3c9e8b1469b33b8072764d6db2348ed6dc597f)，使用该提交锁定的 ikd-Tree 子模块，在 Jetson 的独立 `lio_ws` 内以 C++17 构建。此版本直接使用 tf2_ros，构建脚本替换了未使用的 pcl_ros 依赖。保留上游内部 IMU 与 LiDAR 外参，关闭 PCD 写入和地图发布。

[机载环境脚本](../../taskmgr/lio-env.sh)同时加载 `lio_ws` 和 `lidar_clock_ws`。第一次构建时，在 Jetson 仓库根目录完成以下检查。时钟脚本要求目标源码目录尚不存在，已有工作区时先核对版本。

```bash
mkdir -p temp
bash Experiment/EX3/build-clock.sh
python3 Experiment/EX3/check-clock.py
```

脚本以已检出的 Livox 驱动 13eb05e 为源，在 `lidar_clock_ws` 中建立独立覆盖层。未授时的点云与 IMU 共用一次性系统时钟锚点和单调时钟增量，发布间隔也用单调时间。保留 GPS/PTP 硬件时间。校时后本次采集的时间戳可能与日历时间有固定差异，跨传感器标定需另查。Taskmgr 的 lio 和 mission 使用该覆盖层。不要在采集中改变授时来源。

## 采样与判断

1. 确认 Taskmgr 为 `idle`，飞行任务已停止，雷达无其他占用。开发机执行 `./taskmgr/ctl start lio`，记录返回的 run 值。通过 `./kamome status` 检查点云、IMU、LIO 频率。
2. 在 Jetson 的项目根目录运行 `source lio_ws/install/setup.bash` 和 `python3 Experiment/EX3/sample.py`，采样时保持机架静止。
3. 开发机执行 `./taskmgr/ctl stop "$RUN_ID"`，其中 RUN_ID 取本次 run 值。

`/Odometry` 是雷达惯性里程计局部坐标。静止采样检查时间戳单调、有限位置和四元数范数，并计算最大接收间隔、相对首帧的最大水平位移。频率正常不能证明定位有效。移动测试还须核对时间对齐及雷达与飞控间的杆臂。机头沿雷达 −X，详见[实测轴向](../../docs/HARDWARE.md#mid-360-与机体轴向)。不要把这项安装旋转写入雷达内部 IMU 外参。

## 动态点过滤对照

原始配准仍是实飞基线。机架静止、人员横穿时，两个版本各采集 90 s、900 帧。过滤后最大偏移由 7.10 cm 降至 6.29 cm，终点偏移却从 4.90 cm 增至 4.98 cm。仅凭这一轮无法确认过滤能稳定改善定位。

可选实验使用 `bash Experiment/EX3/build-filter.sh` 在 `lio_filter_ws` 构建独立版本。构建脚本要求目标源码目录不存在，保留原版。该实现借鉴 [Dynablox](https://github.com/ethz-asl/dynablox) 的历史自由空间思想和 [FAST-LIO-WithoutDynObj](https://github.com/LeeWhisper/FAST-LIO-WithoutDynObj) 的光路判定，未移植其 ROS 1 节点。IMU 去畸变后按预测位姿投到世界坐标，在 6 m 范围内记录 20 cm 体素。至少 4 帧光束穿过、最近没有稳定表面证据的空间新出现回波时，从配准与地图插入中排除候选点。只作用于定位，原始点云不删点。近距离遮挡、慢速移动和初始场景内的动态物体可能漏判。候选超过三分之一或剩余不足 50 个特征时不更新该帧。

机架静止、拆桨且动力隔离时，在 Jetson 上确认 Taskmgr 待命后，从项目根目录执行 `mkdir -p temp/kmgr` 和 `bash Experiment/EX3/compare.sh`。两个进程使用同一组实物点云和 IMU，不连接 PX4。看到 READY 后横向走过视场，比较 90 秒内的水平偏移和消息最大间隔。仿真使用 `KAMOME_MOVING=1 KAMOME_FREE_SPACE=1 ./ptaskmgr --lio-sitl missions/hover.kmgr`。需在多个场景复测。
