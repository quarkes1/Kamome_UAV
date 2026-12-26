# KAMOME 软件部署与验证

新设备先按[复建手册](REBUILD.md)搭好两端环境。日常发布脚本按[任务手册](../missions/README.md)操作。本页用于更新机载软件、检查数据链路和核对飞控参数。所有实物检查都要遵守[安全与联锁](SAFETY.md)。

| 需要解决的问题 | 从这里开始 |
|---|---|
| 服务启动后没有进入预期阶段 | [Taskmgr](#taskmgr) · [任务日志](#任务日志) |
| 定位、测高或相机没有数据 | [MID-360](#mid-360-数据采集) · [高度输入](#任务高度与坐标换算) · [K230](#k230-下视-usb-图像) · [ToF](#下视测距接入) |
| 需要复查一轮飞行 | [ULog 与联录](#px4-ulog-与传感器联录) · [点云回放](#ex6-实时地图和回放) |
| 飞控不在线或控制权异常 | [USB MAVLink](#jetson-与-px4-的-usb-mavlink) · [遥控和失联保护](#px4-地面解锁联锁与-se-急停) |
| 更换固件或重建输出参数 | [无卡固件](#无-microsd-固件) · [PWM 配置](#恢复-m100-pwm-配置) · [电池保护](#6s-电池低压保护与遥测) |

## Taskmgr

Jetson 以 systemd 用户服务运行 Taskmgr。每次只运行一个任务。飞行进程启动驱动和定位，通过 ROS 2 接收数据，并独占 USB MAVLink 串口。PX4 独立执行实时控制、遥控联锁和失联保护。调试机断网不会直接切断机载控制流。

### 部署与更新

安装会重启服务。先确认落地上锁、隔离电调动力、停止活动任务，并检查旧脚本是否会在启动后加载。首次安装见[服务自检](../taskmgr/README.md#部署)。更新前核对两端提交和未提交改动，备份板端需要保留的文件。定位任务依赖 [EX3](../Experiment/EX3/README.md) 的工作区，视觉任务还需要同版本的识别和搜索模块。

若两端没有通过 Git 同步，可在开发机仓库根目录用已核验的 USB SSH 连接更新运行文件。以下操作覆盖同名文件，保留板端其他文件。它不会发布任务或安装模型。

```bash
source config/local.env
tar --exclude=__pycache__ -cf - taskmgr Experiment/landmark/search Experiment/landmark/record.py missions |
  ssh -i "$JETSON_SSH_KEY" "$JETSON_HOST" 'cd ~/uav && tar xmf - && bash taskmgr/install.sh'
```

安装脚本启用用户服务和 linger，让 Jetson 无人登录时也能启动。板端用 `systemctl --user status taskmgr` 核查。维护时可在满足上述停机条件后执行 `systemctl --user disable --now taskmgr`，其他用户服务共用的 linger 保持不变。

### 启动与调试

开发机运行 `./kamome status` 看调度状态，`./kamome health` 查设备数据，`./kamome watch` 跟踪当前交接提示。配置[SSH 选路](../setup/remote/README.md)后优先通过同网 Wi-Fi 访问同一服务。USB 和跨网访问都沿用已核验的主机密钥。

| 入口 | 观察什么 |
|---|---|
| `./taskmgr/ctl web` | 通过 SSH 把私有套接字转发到[本机面板](http://127.0.0.1:8765/)。共享调试机上的其他本地用户也可能访问，使用后按 Ctrl+C 关闭隧道 |
| `./taskmgr/ctl start check` | 空闲时启动自检，核对负载和心跳 |
| `./taskmgr/ctl start mid360` | 单独检查点云与 IMU 时间戳是否持续递增 |
| `./taskmgr/ctl start lio` | 同时运行驱动和定位，用已知位移、回到原点的偏差及最大间隔检查定位 |
| `./taskmgr/ctl stop "$RUN_ID"` | 用状态中的 32 位 `run` 指定要停止的任务。自检和独立采集不会自动恢复 |

服务等待首次更新最多 15 s，此后连续 3 s 无更新就停止进程组并报错。检查最近 40 条事件和 `detail`，区分启动失败、传感器未就绪和等待人工许可。服务重启会清空内存事件，但飞行失败标记保留。普通任务可重新加载，QR-T 必须重新发布。[状态与恢复](../missions/README.md#发布和撤销)

### 更新后如何复核

无调试机时冷启动，分别核对空闲、已有任务和失败暂停状态。换 Wi-Fi 与 USB 查询时确认运行编号一致。隔离动力后先检查雷达，再检查定位。记录静止漂移、已知位移、往返误差、频率、延迟和资源占用。独立采集期间可检查断流报告与进程退出，不能据此推断实飞接管结果。

### 机载定位时基和远程调试

Jetson 的 lio、mission 在本机 ROS 发现范围内运行。默认使用 [EX3 连续时钟覆盖层](../Experiment/EX3/README.md)，MAVLink 里程计发送时间也使用固定纪元与单调时钟差。动态过滤实验仅在显式启用时参与配准。不得用时钟修复代替处理真实丢帧、动态遮挡或移动外参误差。

Jetson 的 NetworkManager 只自动连接指定手机热点，保留原配置手动选择。热点密码保存在设备受限配置中。USB 调试与机载雷达以太网独立。跨网调试使用[私网 SSH](../setup/remote/README.md)，飞控串口保持板端独占。

### 任务日志

2026-12-24 起，垂直包线拒收的控制帧在 Taskmgr 日志中以 `VERTICAL phase=` 标识，正常高度 CSV 仍只写通过检查的帧。历史版本的 `trip=delta` 表示 PX4 与 LIO 相对高度差绝对值超过 0.35 m，`height` 表示 LIO 高度非有限或超出 −0.2 至 1.85 m，`accel` 表示竖直加速度绝对值超过 6 m/s²。多项同时触发用 `+` 连接。`t` 是 Jetson 单调秒，`diff_m` 为 PX4 减 LIO，`bias_m` 为上一有效帧的修正量。以首次异常及对应阶段为准，退出时的 traceback 可能重复同一条异常。

地标任务进入重捕时，同一条阶段切换事件给出 `vision`、`camera`、`age_ms` 和任务高度 `h_m`。无切换时，持续拒收的诊断最多每秒一条。详见[地标诊断](../Experiment/landmark/search/README.md#降落诊断)。

`./kamome watch` 显示实时状态和最近一轮飞行阶段时刻。Jetson 日志目录为 `~/.local/state/kamome/height/` 和 `~/.local/state/kamome/voltage/`。每个任务按启动时间和 PID 分文件。定高记录 PX4 与 LIO 相对高度、任务反馈高度、垂速、ToF 和计时。电压记录带飞控模式、任务阶段、四路 PWM 和 PWM 样本年龄。用 `sudo journalctl -b _SYSTEMD_USER_UNIT=taskmgr.service -o short-iso-precise` 对照事件。

### PX4 ULog 与传感器联录

1. 在任务未启动时，为 Taskmgr 用户服务设置 `KAMOME_ULOG_DIR`，指向 Jetson 上本轮新建的可写绝对目录。修改服务配置后在上锁、动力隔离的条件下重载并重启服务。只有配置了此变量的 `flight` 进程才会请求 ULog。每个解释器进程创建独立的 `.ulg`，接收与确认均复用原 USB MAVLink 串口。
2. 在等候人工交接、传感器已发布时，从 Jetson 项目根目录运行下列命令。`run` 设为本轮已创建的绝对目录，子目录 `sensors` 必须尚不存在。300 为本次示例时长，允许 5–900 s。

```bash
bash Experiment/landmark/search/capture.sh "$run/sensors" 300
```

3. 起飞前核对 ULog 预检、`sensors/READY` 和视频、MCAP、ULog 实际增量。READY 只代表话题已订阅且视频连续增长。任务结束后，在另一个已设置相同 `run` 的终端执行 `touch "$run/sensors/STOP"`，等待采集进程退出，再核查时间覆盖。

```bash
cd ~/uav/taskmgr
source ./lio-env.sh
python3 ../Experiment/landmark/search/audit.py "$run/sensors"
```

保留 `bag.log`、`summary.txt`、视频帧表和本轮任务编号。按 `first-ready` 排除预热段，检查各流最大间隔和共同覆盖时长。ULog 接收器在任务退出时请求停止并报告丢失分片。故障退出后的模式、触地和上锁可能没有录入，[低压退出轮](../logs/261223/search/ulog-flight-155802/analysis.md)就是一例。

### Jetson 任务日志保留

[清理程序](../taskmgr/prune_logs.py)统计 `~/uav/logs` 和 `~/.local/state/kamome/` 下的 `height`、`voltage`、`maps`。硬链接按实际占用只计一次。总量超过 20 GB 时，从最旧文件开始，目标至少释放 5 GB，并尽量降到 20 GB 以内。当前打开、两分钟内写过或有范围外硬链接的文件会跳过，因此实际释放量可能不足。整文件删除也可能超过目标。

先归档需要保留的证据。运行 `python3 taskmgr/prune_logs.py` 只预览，带 `--apply` 才删除。[用户定时器](../taskmgr/kamome-log-prune.timer)启用后每分钟执行一次清理，`taskmgr/install.sh` 不会安装它。用 `systemctl --user list-timers kamome-log-prune.timer` 核对板端是否启用。

### EX6 实时地图和回放

- `./kamome watch -lidar` 通过 SSH 别名 kamome-jetson 被动读取 Taskmgr 的最新定位帧。需要板端运行 LIO 或飞行任务，预览不会改变控制权。若无新帧，页面提示等待更新。可在 `-lidar` 后附加正在增长的本地 .klog，改为跟随该文件。
- `./kamome replay Experiment/preEX/EX6/evidence/chair.klog` 在本地默认浏览器回放。拖动旋转，滚轮缩放，双击恢复。支持暂停、进度跳转和倍速。两种模式只监听 127.0.0.1 随机端口，Ctrl+C 关闭。无桌面时设置 `KAMOME_NO_BROWSER=1` 可只输出地址。
- Jetson 执行正式飞行任务时，从交接开始将日志写入 `~/.local/state/kamome/maps/<时间戳>.klog`。用 `scp kamome-jetson:~/.local/state/kamome/maps/文件名.klog temp/` 取回指定文件。开发机仿真通过环境变量 KAMOME_KLOG 指向新文件，已有文件不会覆盖。
- .klog 为逐行 JSON，每帧依次为相对时间（秒）、位置（前、右、上，米）、航向（弧度）、阶段和展开的点坐标（厘米）。LIO 位姿和雷达采样时间差须小于 0.2 s，约 5 Hz 抽样。后台队列最多四帧，拥堵时跳帧，不阻塞飞控。地图使用 6 cm 网格，最多显示 65000 个点，回放文件上限 128 MiB。日志可能包含场地信息，原始记录保留在本机。

回放样例来自 [EX6 冻结包](../Experiment/preEX/EX6/README.md)。该包的单项升降使用 LIO 修正 PX4 高度慢漂。现行代码直接以 LIO 为高度反馈。判读 `control_up_m` 前先确定版本。

## MID-360 数据采集

2026-12-19 整机已接线。独立 ROS 2 原始订阅约 5 秒收到 51 帧点云、1001 条 IMU，旧版 Taskmgr 每路只统计到约 8 Hz。现改用 ROS 2 原始消息订阅，检查时间戳递增和非空点云，整机复测约 10 Hz 和 200 Hz。以下流程适用于供电和网络已接通的台架。独立启动前确认 Taskmgr 的 `mid360`、`lio` 和 `mission` 均未占用驱动。

Jetson 使用 ROS 2 Jazzy、Livox SDK2 和 Livox ROS Driver 2。驱动读取板上的 `config/mid360.json`。该文件保存本机与实物雷达的地址，留在部署设备上。雷达接口的 NetworkManager 连接配置为随网线接入自动激活。

在 Jetson 项目根目录执行以下命令。

```bash
source ros_ws/install/setup.bash
ros2 run livox_ros_driver2 livox_ros_driver2_node --ros-args \
  -r __node:=livox_lidar_publisher \
  -p "user_config_path:=$PWD/config/mid360.json" \
  -p xfer_format:=1 -p multi_topic:=0 -p data_src:=0 \
  -p publish_freq:=10.0 -p output_data_type:=0 -p frame_id:=livox_frame
```

- `/livox/lidar` 发布 `livox_ros_driver2/msg/CustomMsg`，台架测得约 10 Hz。抽样帧约含 2 万点，实际点数与消息字段一致。
- `/livox/imu` 发布 `sensor_msgs/msg/Imu`，单独订阅测得约 200 Hz。当前版本驱动将原始加速度直接写入消息，实测静止模长约为 1 g。需要 SI 单位的下游节点应将加速度乘以 9.80665。角速度为 rad/s。[Livox MID-360 通信协议](https://github.com/Livox-SDK/livox_wiki_en/blob/master/source/tutorials/new_product/mid360/livox_eth_protocol_mid360.md)
- 已验证网口收包、ROS 话题和板端连续时基。跨传感器时间对齐及杆臂仍需定量核对。

## 笔记本 WebViewer

在笔记本项目根目录运行以下命令。

```bash
./livoxviewer2/Viewer2_2.6.2_Linux/JetsonPreview.sh
```

笔记本通过 USB SSH 从 Jetson 读取 ROS 2 点云，WebViewer 只监听本机回环地址，启动时自动打开默认浏览器。默认订阅 `/livox/lidar`，优先复用已有发布者，找不到时临时启动 MID-360 驱动。预览为纯黑底，只显示点云和细灰坐标轴。拖动旋转，滚轮缩放，双击重置视角。终端按 Ctrl+C 停止预览，并退出由脚本启动的驱动。

- `--check` 收到有效点云后输出摘要并退出。`--no-browser` 只打印预览地址。
- `--points` 和 `--rate` 控制预览点数上限与帧率上限，默认每帧传输全部有限坐标点、每秒最多 6 帧。需要降低本机预览负载时可指定 `--points`，取样只影响预览。
- 在环仿真使用 `--no-start --topic /仿真点云话题 --domain 0` 订阅已有发布者，域号按仿真环境设置。发布者与 Jetson 跨主机通信时，可用 `--discovery subnet` 启用子网发现。
- 已验证实物 MID-360 的 `CustomMsg` 可通过 USB SSH 到达本机 WebViewer 数据接口，并用测试发布者验证了 `PointCloud2` 订阅。完整在环链路待接入实际仿真发布者后验证。

## 任务高度与坐标换算

当前 Jetson Taskmgr 以 FAST-LIO2 相对起飞高度作为任务反馈。PX4 本地高度用于换算设定点，PX4 垂速用于短时起飞及定高稳定判据。保留 LIO 新鲜度、跳变和高度包线保护。两路高度差用于日志诊断。ToF 保留原始值、相对值与数据年龄供回读，缺测或跳变不影响任务判定。历史冻结实验包保留各轮的原始实现。

### FAST-LIO2 高度融合候选

[台架参数](../config/nxtpx4-v2-lio-height.params) 用于 PX4 1.17。现有 MAVLink ODOMETRY 已传 FAST-LIO2 的垂直位置。`EKF2_EV_CTRL=3` 启用水平和垂直位置融合，`EKF2_HGT_REF=3` 选择外部视觉为高度参考，保留气压辅助。备份实机参数后，在拆桨台架应用并重启飞控。核对 ULog 的 `cs_ev_hgt`、高度创新及重置计数，用独立量测核对高度，再检查 LIO 中断与恢复时的高度连续性。融合后 PX4 高度与 LIO 共用观测，历史版本的 0.35 m 一致性检查无法检测两路共同漂移。候选参数尚待实机台架验证。

## K230 下视 USB 图像

[地标任务](../missions/landmark.kmgr)通过 Taskmgr 的 `flight` 进程读取 K230 快照，预检需要新帧。相机联录和[偏航离线分析](../Experiment/landmark/README.md)另读 MJPEG。两个读取路径采样时刻不同，不能凭录像检出目标就断定控制器采用了该帧。

### 采集与传输

- Jetson 的 `k230-camera.service` 开机启动，连接 K230 后通过 CanMV 协议在运行内存加载 `config/k230-camera/camera.py`。GC2093 采集模式为 1920×1080、60 FPS，传感器输出绑定到虚拟显示的视频层，由板端 JPEG 编码和 USB 传输，Jetson 收到约 30 FPS。K230 端无需运行本地屏幕预览、目标识别或融合。镜头朝下固定后，画面即为机体下方视角。设备暂离时接收端停止提供旧帧并自动重试。
- 台架观察到旧版直接对 YUV 帧调用 `compress_for_ide()` 时有紫绿偏色、重影和底部噪点。改用传感器到虚拟显示的视频层后，1080p 实拍画面恢复正常。1080p60 采集和 1280×960@90 采集的 USB 实收均约 30 FPS。JPEG 质量 95 的测试未输出有效帧，当前采用 85。[CanMV USB 图像说明](https://www.kendryte.com/k230_canmv/en/main/faq.html)
- Jetson 上的 OpenCV 可通过 `cv2.VideoCapture('http://127.0.0.1:8766/stream.mjpg', cv2.CAP_FFMPEG)` 读取 MJPEG，`/snapshot.jpg` 提供最新一帧。HTTP 仅绑定 Jetson 回环地址。配置别名后，在开发机执行 `ssh -N -L 8767:127.0.0.1:8766 kamome-jetson`，打开[转发画面](http://127.0.0.1:8767/stream.mjpg)。
- 部署文件在 `config/k230-camera/`。将该目录放在 Jetson 的 `~/uav/config/`，运行 `bash setup/install-camera.sh` 按实际用户及检出路径安装 systemd 服务。用 `journalctl -u k230-camera.service` 查看接收状态。CanMV IDE 与接收服务共用串口，需切换到 IDE 时可先停止服务。[CanMV 图像接口](https://www.kendryte.com/k230_canmv/en/main/userguide/how_to_use_ide.html)

### 下视图方向约定（2026-12-23）

以重新摆正的练习本封面文字上方为机头。5 帧中[原图](../logs/261223/k230/aligned-raw.jpg)文字倒置，中央图案右侧长边与竖直方向偏差约 0.4° 以内，采用 180° 旋转。原始像素 (u,v) 映射为 (1919−u,1079−v)。[校正图](../logs/261223/k230/aligned-up.jpg) 上为机头，下为机尾，右为机体右侧。安装或传感器翻转设置变化后须复测。

Jetson 将 `~/uav/config/k230-camera` 加入 Python 模块路径，使用 [body_frame.py](../config/k230-camera/body_frame.py)。快照和 MJPEG 保持原始 1920×1080。解码后调用 `body_frame.nose_up(frame)` 一次，输出同尺寸，无裁切或补边。也可直接检测原图，对原始像素点调用 `body_frame.nose_up_pixels(points)`，勿重复旋转。校正像素 (u,v) 相对图像中心的前、右偏移分别为 539.5−v、u−959.5 像素。仅确定平面朝向，图像中心不代表已标定光心或机体原点，米制定位仍需内参、畸变和安装外参。

### 设备识别与备选接口

- 笔记本已验证 USB 枚举为 CanMV CDC ACM，稳定设备名含 `Kendryte_CanMV`。当前固件通过 CanMV 帧缓冲传图，Jetson 端从上述 MJPEG 地址读图。
- 2026-12-13 旧预览诊断曾返回空帧缓冲。部署上方的 USB MJPEG 采集后已获得实拍图像，整机取流约 30 FPS。此后已接入 T 形和二维码识别，AprilTag 输出仍待验证。
- 板端可识别 AprilTag、颜色和其他目标。Yahboom 的 Jetson AprilTag 例程使用 USB 转 TTL，波特率 115200，发送像素边界框、标签 ID 和图像内旋转角。要用于米制相对定位，需用已知标签尺寸及实际采图分辨率下的内参标定，获取角点或经验证的相对位姿，再根据相机安装外参转换到机体坐标系。[Jetson 串口例程](https://www.yahboom.net/study/K230/15099/) · [AprilTag 板端例程](https://www.yahboom.net/study/K230/15018/)
- Wi-Fi RTSP 为可选取流方案，帧率和端到端延迟待测。现行 Jetson 取流用上方的 USB MJPEG。[RTSP 例程](https://www.yahboom.net/study/K230/15065/)

## 下视测距接入

本机 NxtPX4 V2 无卡固件的构建配置已启用 `vl53l0x` 和 `vl53l1x`。模块原理图标记 VL53L0X，但实物型号经用户确认为 VL53L1X。台架使用 I²C4 上的 `vl53l1x` 驱动，量程以实测为准。台架检查 PX4 的 `distance_sensor` 距离、朝向及有效性，再经现有 USB MAVLink 验证 Jetson 接收。先保持高度融合参数原值，测出不同地面上的有效范围、倾斜影响及失效行为，再决定是否启用测距辅助高度融合。[PX4 v1.17 测距驱动](https://docs.px4.io/v1.17/en/modules/modules_driver_distance_sensor)

2026-12-19 在外设正常供电、动力隔离时将 PX4 原生参数 `SENS_EN_VL53L1X` 设置为 1。重启读回 922 项，仅该项变化。无需 Jetson 发送启动命令，驱动已自动在外部 I²C4 的 0x29 启动，朝下方向 25，Jetson 收到约 16–17 cm。保持 `EKF2_RNG_CTRL=0`。复建时应先确认模块供电及总线正常。当前驱动初始化等待数据就绪缺少超时，异常上电顺序需要额外验证。

早期手动加载时曾观察到跳值。约 0.5 m 偶发跳至 1.2 m，需用大靶板排查多区域回波。当前未启用高度融合。

## Jetson 与 PX4 的 USB MAVLink

2026-12-18 整机复核通过。开发机经 USB 网络访问待命的 Taskmgr，Jetson 独立读取到约 1 Hz 的 PX4 心跳并请求参数，MAIN 5–8 最小值均返回 1150 µs。飞控处于 Altitude 上锁状态。此项未测试 Offboard 接管。

笔记本连接 Jetson 的 USB-C 数据接口进行 SSH 调试。NxtPX4 V2 的 USB-C 接口经数据线接 Jetson 的 USB-A 主机口。Jetson 端通过 `/dev/serial/by-id/` 选择名称含 NxtPX4 的 CDC ACM 串口，同一接口也可能显示为 `/dev/ttyACM0`。现有 `dialout` 权限可直接访问。

已用板上的 pymavlink 验证 PX4 心跳、固件读回和参数读写。应用端通过这条 USB 接口交换 MAVLink 消息。项目统一使用 PCB 丝印 CH5–CH8、QGC Motor 1–4 和 DJI M1–M4 的对应顺序。微空 PX4 1.14.3 上，QGC 的逻辑 MAIN 编号与丝印有对应关系。实际接线、已写入的 `PWM_MAIN_FUNC5–8` 参数及逐路复测方法见 [硬件文档](HARDWARE.md#nxtpx4-v2-与-m100-的输出映射)。

### 6S 电池低压保护与遥测

已部署 [电压保护补丁](../config/lipo6s-protection/px4.patch)。主电池组端电压持续 ≤22.2 V 两秒时至少报低电量，持续 ≤21.6 V 一秒时至少报临界电量。初始阈值按 6S 组端电压设置，分别相当于 3.70 和 3.60 V 的单节平均值。保护与 PX4 原有余量告警并行，取较高等级。`COM_LOW_BAT_ACT=2` 使用 PX4 的 Land 失效动作。无 GPS 场景仍依赖可用的机载估计与 PX4 的下降降级路径。飞控只测组端电压，额定容量和平均单节电压不能代替逐节测量。[PX4 电池保护说明](https://docs.px4.io/v1.17/zh/config/safety#battery-failsafes)

实际参数为 `BAT1_N_CELLS=6`、`BAT1_CAPACITY=5400`、`BAT1_V_EMPTY=3.5`、`BAT1_V_WARN=22.2`、`BAT1_V_LAND=21.6`。因电流输入未校准，`BAT1_A_PER_V=0`，遥测电流零值不用于判断实际负载。MAVLink 电压已经过本机 USB 验证，RadioMaster 在 EdgeTX 的 Telemetry → Discover New 中已确认收到主电池电压。Jetson 可直接订阅由串口所有者转发的 `BATTERY_STATUS`，在项目虚拟环境运行 `python config/lipo6s-protection/read_voltage.py udpin:127.0.0.1:14551`，端口与实际 MAVLink 转发配置一致。2026-12-19 Jetson 经 USB 直接收到 BATTERY_STATUS，组端约 23.31 V，转发端口另验。[EdgeTX 遥测菜单](https://manual.edgetx.org/bw-radios/model-select/telemetry)

### Jetson 实机控制验收

- 2026-12-19 飞控重启前后完整比对 922 个参数，只有 `EKF2_EV_CTRL` 从 0 变为 1。沿用定制固件，未修改高度、速度、航向或 GPS 配置。Jetson 经 [EX4](../Experiment/EX4/README.md) 的转换发送水平定位，停发后不能假定位置继续有效。当时用 PX4 高度和垂速定高，ToF 参与交叉校验。现行任务以 [LIO 高度](#任务高度与坐标换算)为准。PX4 未开启测距融合。
- 本版本 PX4 的 EKF 在静止时也设置 128 位。地面要求状态包含 303 的全部位（姿态、水平与垂直速度、相对水平位置、垂直位置、水平辅助），并排除故障位 1024 和 2048。静止位 128 可以与有效水平辅助同时出现。状态 37 和 165 均不能启动。
- SD 只负责遥控器的模式请求。回归时检查 Jetson 是否遵守人工档和上锁联锁。实机依次验收 SA/SB/SC、SD 在 Offboard 和 Altitude 间的交接、遥控失联、Jetson 进程停发、USB 拔插及恢复后的行为。失联保护见上文空中失联与迫降。实机正常自动起降已验证，空中失联仍待独立验收。
- 由 Jetson 上单一进程持有 USB 飞控串口，QGC 和远程只读诊断经 MAVLink 转发。验收两端冷启动、Jetson 服务重启、USB 重插、实际供电和端口权限。无卡飞控在 Jetson 断开时缺少现有同链路日志，断连试验需要独立观测通道。
- 主电池参数已改为 6S 5400 mAh，并启用低压告警与降落。待完成飞控电压与独立仪表的带载对照及电流校准。VL53L1X 已验证重启自启动，由任务解释器读取测距。
- 最终装机后验收传感器朝向、姿态与水平、实际载荷下的振动和 Altitude 定高。已有电机顺序、共地及逆顺时针台架记录可作为装机复核基线。

## ELRS 接收机与手动接管

本项目不接 GPS，GPS1/UART1 用于 Novalink ELRS 的 CRSF 输入。先核对[接收机供电和接线](HARDWARE.md#expresslrs-接收机接线方案)，再在 QGC 设置 `GPS_1_CONFIG=0`、`RC_PORT_CONFIG=201`、`RC_INPUT_PROTO=6`。保存并重启后检查 `rc_input status` 在 `/dev/ttyS0` 锁定 CRSF，并确认 MAVLink 连续收到 16 路通道。

12 月 14 日读回时，前后共同可见的参数只有上述三项变化。禁用 GPS 后另有 11 项专用参数不再列出。最初仅接 USB 时接收机未亮灯，正常供电后串口有字节但未发布有效通道。确认对频并换用另一 USB 控制器后，30 s 收到 300 条通道消息。CH1、CH2 实测分别为 1001–2012 和 989–2012 µs。串口计数或遥控器显示连接都不足以证明飞控已有可用通道。

### 实机拨杆联锁与历史配置

| 通道 | 当前分配及读回结果 |
|---|---|
| CH1–CH4 | 横滚、俯仰、油门、偏航。四路端点为 1000–2000 µs，三轴中位 1500 µs，油门最低 1000 µs |
| CH5–CH7 | SA、SB、SC，供飞控联锁检查 |
| CH8 | SD 低位请求 Altitude，高位请求 Offboard。实际模式还取决于控制流和估计状态 |
| CH9 | SE，长按触发锁定。极性见[台架核对](HARDWARE.md#se-急停输入核对) |

早期版本曾使用 `RC_MAP_FLTMODE=8`、`COM_FLTMODE1–5=8`（Stabilized）、`COM_FLTMODE6=7`（Offboard）。实机后来改用 Altitude 作为人工档。旧版失联试验保留 `COM_FAIL_ACT_T=5.0`，下方定制 Commander 另有直接迫降逻辑。

### PX4 地面解锁联锁与 SE 急停

[Commander 补丁](../config/rc-ground-interlock/px4.patch) 在飞控上执行，使用 `COM_RC_GND_ILK=1`、`RC_MAP_ARM_SW=0`、`RC_MAP_KILL_SW=0`、`MAN_ARM_GESTURE=0`、`COM_DISARM_MAN=0`。保持 CH3 油门、CH5–CH7 对应 SA/SB/SC、CH9 对应 SE 的标定。低、高分别要求归一化值小于 −0.9、大于 +0.9。遥控至少 9 路，帧龄小于 300 ms。

**地面链路联锁**（SD 低为人工 Altitude，高为自动 Offboard）

| 地面条件 | 飞控行为 |
|---|---|
| 未收到有效遥控 | 选择 Offboard 上锁待命，即使有外部指令也不允许解锁 |
| 遥控有效，SD 高，无有效 Offboard 指令 | 上锁待命。若从人工档未起飞怠速切入，先上锁，避免模式切换被拒后仍处于人工怠速 |
| 遥控有效，SD 低 | 允许按下述人工联锁操作，不要求 Jetson 在线 |
| 指令恢复或遥控重连 | 保持上锁，SA 保持高位不能触发解锁。PX4 要求先在人工档解锁，有效指令流建立后才可切入 Offboard |

飞控以 PX4 对 Offboard 控制消息时效、控制类型及对应估计有效性的检查为准，`COM_OF_LOSS_T=1`。该检查不识别发送端硬件身份。只有 USB、MAVLink 心跳或当前版本 Taskmgr 在线均不够。无遥控待命时 QGC 可显示 Offboard 信号缺失。起飞后按下表处理，断链不会直接触发 SE 停桨。

- 正常解锁前确认落地、SE 松开、SB 和 SC 均低、油门最低。SA 低→高发起一次标准解锁检查。上电时 SA 已高不会解锁，普通外部 Arm 不能绕过联锁。QR-T 的一次性复飞另见[许可条件](SAFETY.md#二维码接续任务)。地面 SA 降低或 SB/SC 离开低位会请求上锁，空中不因这三个开关直接停桨。
- **人工落地后仍处于解锁状态，电机可能持续怠速。** 飞控实际处于 Altitude、遥控有效、SA 高、SB/SC 低且没有触发失效保护时，暂停未起飞和落地两种自动上锁计时。落地后将 SA 拨低，确认飞控已上锁、电机停转再靠近。仅收油门不会上锁。SD 请求自动时退出人工保持。
- 自动降落沿用 PX4 落地上锁逻辑，`COM_DISARM_LAND=2`，从飞控确认落地开始计时。按实时飞行模式判断，不能只看 SD 的位置。离开人工保持条件恢复 PX4 原有计时和保护，失联、低电量、SE 急停和地面开关联锁优先。
- **SE 连续按下 2 秒会强制上锁，空中也会停桨坠落。** 以飞控接收的 CH9 高位帧计时。松开、无效帧或帧间隔达到 300 ms 会打断计时。失联时无法通过 SE 发送指令。急停锁定期间强制输出上锁值，禁止执行器测试及新 ESC 校准。SE 松开不恢复动力。
- 急停或失联迫降后先检查故障与机体，确认落地、SA 低位、SD 低位且飞控实际回到人工档。空中重连时 PX4 可能忽略初始 SD 位置，若仍显示 Offboard，保持 SA 低位重新拨 SD 高→低并核对模式。SE 松开、SB/SC 均低、CH3 低于 −0.8，SA 依次低→高→低→高。第一次仍锁定，第二次通过正常检查才解锁。许可中断、信号失效或检查失败需重新计数。`COM_SE_LATCHED` 由固件维护，禁止手改。锁定状态由 PX4 异步保存，立即掉电可能来不及写入，不得以重启代替安全检查。

**空中失联与迫降**

| 空中状态 | 处理 |
|---|---|
| 任意模式遥控丢失，包括同时丢失 Offboard | 持续请求 Land。RC 无效、接收帧超过 300 ms 或 PX4 判定人工控制信号丢失均可触发 |
| 实际处于 Offboard，控制流失效 | 持续请求 Land。即使遥控有效也进入迫降 |
| 人工 Altitude，遥控有效，仅 Jetson 失联 | 保持人工控制。低电量等其他保护仍可触发 |
| 已因上述断链迫降 | 重连、移动摇杆、切换 SD 均不取消迫降。落地上锁后复用 SE 锁定，先排查故障，再按 SE 恢复流程操作 |

Commander 通过飞控失效处理请求降落，跳过普通等待与接管，保留更高优先级的紧急保护。配置 `NAV_RCL_ACT=3`、`COM_OBL_RC_ACT=4`、`COM_OF_LOSS_T=1`、`COM_DISARM_LAND=2`。没有有效水平定位时 PX4 可能退为 Descend，仅控制下降，飞机可能水平漂移。受控下降仍要求姿态与高度估计有效。SE 人工急停独立，空中触发会停桨。飞控不能判断人工排查是否完成。

用 `TEST_RC_LOSS=1 bash config/manual-altitude/run.sh` 验证人工档失去外部指令、随后失去遥控及重连。自动档用下述联锁脚本覆盖正常降落、单独中断控制流、同时失去外部定位及保留外部指令时的遥控丢失。

完整板端固件用 `bash config/lipo6s-protection/build.sh` 构建，含无卡、联锁、定高及 6S 电压保护。单独的 `rc-ground-interlock` 与 `manual-altitude` 构建仅用于分项验证。仿真执行 `bash config/manual-altitude/build.sh sitl` 和 `bash config/manual-altitude/run.sh`，空中急停仅在仿真验收。另运行 `bash config/rc-ground-interlock/run-gazebo.sh` 检查正常 AUTO.LAND 与 Offboard 失联降落。自动测试分别在独立仿真中运行。设置 `LINK_CASE=ground`、`stream`、`both` 或 `rc` 可单测地面及正常降落、断控制流、断控制流和定位、仅断遥控。两个脚本默认共用实例 4，依次运行。

### 实机人工定高档

实机已刷写并重启读回参数。SD 低位已实测选择 PX4 Altitude，SD 高位仍配置为 Offboard。CH3 归一化行程的 −70 至 +70 是高度保持区，按当前 1000–2000 µs 标定约为 1150–1850 µs。高于 +70 请求上升，低于 −70 请求下降，满杆目标约 0.5 m/s。油门死区和限速由 `MPC_ALT_THR_DZ=0.70`、`MPC_ALT_VEL_MAX=0.50` 实现，只用于 Altitude 模式。机载高度参考为气压高度，关闭 ToF 高度融合，测距继续通过 MAVLink 独立观测。Altitude 控制垂直高度，水平位置可随动量或风漂移。

用 `bash config/manual-altitude/build.sh sitl` 构建并运行 `bash config/manual-altitude/run.sh` 可复现 Gazebo 试验。用 `bash config/manual-altitude/build.sh board` 构建 NxtPX4 V2 固件。该构建包含地面解锁联锁补丁。Gazebo 记录的满杆速度约为上升 0.49 m/s、下降 0.51 m/s，±70 边界各观察 4 秒的高度波动均约 0.017 m。实机飞行动态待验收。

### 历史拨杆仿真

2026-12-14 使用独立 PX4 SITL（系统编号 5）和 Gazebo x500。实体飞控通过 USB 提供 `RC_CHANNELS`，本机转发到回环地址上的模拟飞控。QGC 仅连接模拟飞控。RadioMaster 的 SC 拨杆实测为 CH7，三档约为 999、1503 和 2000 µs，SITL 分别切到 Stabilized、Altitude 和 Acro。重试前已重置仿真，Gazebo GUI 确认跟随 `x500_4`。第二次试飞已记录 Acro 解锁和离地，用户确认试飞通过。验收结束时 PX4 报告虚拟机已落地、已上锁。参数只配置到 SITL，实体飞控保持原设置。日志见 `TRASH/elrs-gps1-20261214/acro-sitl/`。

## 固件构建与诊断

### 无 microSD 固件

2026-12-12 构建并刷写了基于 PX4 1.17.0 的 `hkust_nxt-dual_nosd`。板级配置禁用 NuttX 的 MMC/SD 和 STM32 SDMMC1，保留 USB CDC、MAVLink 和内部 Flash 参数。`dataman` 使用 RAM，任务和围栏数据随断电丢失，飞控不再能把 ULog 写入 microSD。缺卡预检配置沿用原设置。运行时已确认 `/dev/mmcsd0` 不存在且 `dataman` 分配了 68,528 字节 RAM。

只重建基础无卡版时，从项目根目录执行 `bash config/nxtpx4-v2-no-sd/build.sh` 可重建。镜像从 PX4 的 `build/hkust_nxt-dual_nosd/hkust_nxt-dual_nosd.px4` 获取。原厂 PX4 1.14.3 的整片 Flash 和独立参数备份仅保存在本机的 [EX2 实验目录](../Experiment/EX2/README.md)。升级后核对并恢复了六项被新版本默认值替换的电机位置参数，第一次冷启动读回的 69 项 DJI 项目配置与基线一致。

刷写由 PX4 引导程序校验 CRC。在仅连接 USB 的条件下，断电 10 秒后冷启动两次，引导程序至 PX4 USB 枚举均约 6 秒。QGC 两次均收到 PX4 心跳，第二次由同一个进程自动重连。验收期间电调全程断开，未实测新固件的电调响应。此前原厂固件也有的 MTD 初始化报错仍会出现。

### 恢复 M100 PWM 配置

[QGC 参数基线](../config/nxtpx4-v2-m100-pwm.params) 源于本机 NxtPX4 V2 的微空 PX4 1.14.3 配置，2026-12-18 在定制 PX4 1.17.0 上将 MAIN 5–8 最小值更新为 1150 µs，上锁和最大值分别保留 1000 和 1900 µs。文件包含电机几何、MAIN 功能及 400 Hz PWM 设置。导入前确认机架是 Generic Quadcopter X（`SYS_AUTOSTART=4001`）、`SYS_HITL=0`，并保持电调断开。

在 QGC 的 **车辆配置 → 参数 → 工具 → 从文件加载** 选择该文件，确认参数差异后应用。重启飞控，读回 [四路输出映射](HARDWARE.md#nxtpx4-v2-与-m100-的输出映射) 并逐路复测。更换固件或飞控时，先核对逻辑 MAIN 与物理针脚的映射。[QGC 参数操作说明](https://docs.qgroundcontrol.com/master/en/qgc-user-guide/setup_view/parameters.html)

### 笔记本直连时的 USB 识别

用 `lsusb` 和 `journalctl -k -f` 核对 VID:PID。`3162:004b` 是 PX4 引导程序，`1b8c:0036` 是 PX4 运行态，按住 BOOT 上电后出现的 `0483:df11` 是 STM32 ROM DFU。引导程序和运行态都可能显示 `HKUST UAV NxtPX4`，也都可能创建 `/dev/ttyACM0`。QGC 正常连接的验收依据是运行态串口持续存在并收到 PX4 的 MAVLink 心跳。

2026-12-14 遥控联调期间，飞控已进入 PX4 运行态并在线近 20 分钟。随后笔记本 xHCI 控制器报告停止响应，该控制器上的飞控、集线器和内置摄像头同时掉线。另一控制器已确认能重新枚举 USB 键盘。此时从 `journalctl -kf` 检查插入事件，优先将飞控接至已验证可用的另一控制器端口。普通用户执行 `dmesg` 出现权限错误时，可使用上述日志命令。换到另一 USB 控制器后，飞控从引导程序切换至正常的 PX4 USB 串口。原故障端口尚未复验。

#### 12 月 12 日无卡启动排查

1. **核对镜像。** ROM DFU 读回 Flash 与 EX2 备份一致。RDP 为 Level 0（`0xAA`），正常和 BOOT 高位启动地址分别为 `0x08000000`、`0x1FF00000`。重刷原厂 1.14.3 应用区 `0x08020000` 至 `0x081DFFFF` 后，整片读回仍一致。断电 10 s 再开机只见约 4 s 引导程序。
2. **定位等待位置。** 核对 [J11 接线](HARDWARE.md#nxtpx4-v2-的-swd-调试接口)后，从 DFU 建立 SWD 并复位。多次采样停在 `0x08156414`，向量表指向 `0x08020000`。该指令轮询 SDMMC1 的 `STA`（`0x52007034`），读到 `0x00002000`，未见完成、超时或 CRC 事件。CFSR、HFSR 均为零。约 109 s 后运行态短暂出现，约 1 s 后又断开。卡槽无法插卡，未完成插卡对照。
3. **复核冷启动。** 重新插紧排线并复位后，运行态恢复，909 项参数与 EX2 一致。日志仍报告 `/dev/mmcsd0` 格式化失败、dataman 启动失败和缺卡。移除 ST-LINK 与排线、电调断电，仅用 USB 供电，连续三次间隔至少 10 s 的冷启动均在约 5 s 后收到心跳，第三次 QGC 自动重连。SDMMC 长等待及短暂掉线的根因仍未确认。

原厂参数备份中，MAVLink 实例 0 使用 TELEM1（UART2，57600 波特）。只读监听时，3.3 V USB‑TTL 的 RX 接飞控 J4 3 脚（TX），GND 接 J4 1 脚。笔记本接入 CH340 时，若内核日志显示 `brltty` 占用随后移除 `ttyUSB0`，可将适配器移出触发冲突的 Terminus `1a40:0101` 扩展坞。2026-12-12 台架上曾临时停止误启动的 `brltty-udev.service` 并重新绑定 `ch341`，串口随即恢复。[微空串口映射](https://micoair.com/zh/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual#串口映射) · [Ubuntu BRLTTY 问题记录](https://lists.ubuntu.com/archives/foundations-bugs/2023-October/504370.html)

## 历史实验与专用软件

[EX1](../Experiment/EX1/README.md)将实物姿态和虚拟执行器接入 Gazebo，[EX2](../Experiment/EX2/README.md)另接真实 PWM，只支持基础起降台架测试。两项实验的 MID-360 数据只验证通信。实机通过 USB MAVLink 和 [Offboard](https://docs.px4.io/v1.14/en/flight_modes/offboard) 接口控制，定位融合见 [EX4](../Experiment/EX4/README.md)。

以下三项仅适用于 [EX5 的独立安装包](../Experiment/preEX/EX5/README.md)。低凳制动未通过，避障复飞暂停。现行 Taskmgr 未安装这些候选保护。

### EX5 单次制动试验

板端回归时将 verify_handoff.py、test_brake.py 与 brake.kmgr 放到隔离的配套安装副本内，在 ROS 环境中运行 verify_handoff.py。模拟 SA 提前 0.9 秒及启动时 SA 已高，检查主循环只向模拟接口发出允许的零速度预发送。

用 `Experiment/preEX/EX5/ex5.sh check-install` 在本机检查安装包。历史试验通过安装脚本生成的临时目录内的 `kamome` 校验和发布配套 `brake.kmgr`。通用解释器不接受 brake_test()。只在发布时启动，服务重启或任务退出不会自动重跑。用开发机 `./kamome watch` 查看状态，核对制动悬停、原路返回、起点降落及最终上锁。日志记录实物触发来源、位置、高度、水平速度和目标，保留 .klog 回放。

### EX5 平地可见障碍地面验证

在开发机仓库根目录运行 `./kamome status` 核对无已保存任务。空闲时用 `bash taskmgr/ctl start lio` 启动独立建图。已在运行 lio 时直接执行 `python3 Experiment/preEX/EX5/watch_observed.py`。使用 SSH 别名 kamome-jetson 运行已安装的 observed.py。本机网页只监听回环地址，实时报告写入 temp/observed-时间.jsonl。Ctrl+C 关闭监看，独立 LIO 继续运行。重新启动监看会新建地图，刷新网页保留地图。原有点云预览与 .klog 回放入口不变。

保持静止采集，先看过滤前后读数。让固定目标进入雷达可见范围，分别核对实时触发、累计地图触发和模拟航段提示。地图仅在有穿透证据时清除对应格。人员进入也可能留下历史占用。数据过期或定位中断时停止判读，检查状态后重新采集。详见 [EX5 现场验证](../Experiment/preEX/EX5/README.md)。

### EX5 自适应地面估计验证

2026-12-22 部署时，原 cross-08.kmgr 备份在 Jetson 的 ~/uav/temp/ground.MrabMEVc/current.kmgr，旧 Taskmgr 在 ~/uav/temp/EX5.rVvR40YZ/before。仅在已上锁落地且独立 LIO 运行、PX4 串口空闲时，使用 Jetson 的 ~/uav/taskmgr 作为工作目录，执行下列只读验证。验证程序和任务副本在本次验证目录内，不会发布航线。重新部署时从开发机 Experiment/preEX/EX5 复制 verify_ground.py 与 cross-08.kmgr 到同一个独立目录并替换路径。

```bash
source ./lio-env.sh
PYTHONPATH="$PWD:$PYTHONPATH" ../.venv/bin/python ../temp/adaptive.B6cXuVjb/verify_ground.py
```

输出包含有效样本、拟合窗数、通过窗数、ToF 波动、平面截距、支持方向、残差、内点比例和耗时。传感器采样成功并不表示通过飞行检查。参见 [EX5](../Experiment/preEX/EX5/README.md)。

## 原厂 N1 与 DJI Onboard SDK 参考

原厂 N1 保留时，可用 DJI OSDK 读取遥测并发送飞行控制指令，由 N1 执行闭环控制。DJI 的 M100 设置流程包括通过 Micro-USB 接入 DJI Assistant 2、启用 API Control、匹配串口波特率和核对固件对应的 SDK 版本。M100 遥测使用 Broadcast，其遥控器 F 档允许 SDK 控制。此路径为资料核对，尚未在项目实物上验证。[软件设置](https://developer.dji.com/onboard-sdk/documentation/development-workflow/environment-setup.html) · [固件版本对应表](https://developer.dji.com/onboard-sdk/documentation/appendix/versioning.html) · [遥测](https://developer.dji.com/onboard-sdk/documentation/guides/component-guide-telemetry.html) · [控制权](https://developer.dji.com/onboard-sdk/documentation/guides/component-guide-control-authority.html) · [飞控示例](https://developer.dji.com/onboard-sdk/documentation/sample-doc/flight-control.html)
