# KAMOME 软件部署与验证

新设备按 [环境复建手册](REBUILD.md) 安装开发机与 Jetson。

[任务命令清单](API.kmsgh)列出可用函数。[新版 .kmgr 示例](../missions/README.md#新版任务脚本规范)可用于校验、仿真和发布。Taskmgr 只执行函数调用语法的 `.kmgr` 脚本。两端同步更新后，须[重新发布](../missions/README.md#发布和撤销)原先使用旧语法的任务。

## EX6 实时地图和回放

原地升降使用 [独立任务和部署入口](../Experiment/preEX/EX6/README.md)，`ex6.sh sim-height` 做闭环复验，`install` 安装，`height` 单次发布到人工交接流程。该配置禁用变高任务的自动重跑。高度日志中 px4_up_m 是原始相对高度，control_up_m 是经 LIO 慢漂校正的反馈值。

- `./kamome watch -lidar` 通过 SSH 别名 kamome-jetson 被动读取 Taskmgr 的最新定位帧。需要板端运行 LIO 或飞行任务，预览不会改变控制权。若无新帧，页面提示等待更新。可在 `-lidar` 后附加正在增长的本地 .klog，改为跟随该文件。
- `./kamome replay Experiment/preEX/EX6/evidence/chair.klog` 在本地默认浏览器回放。拖动旋转，滚轮缩放，双击恢复。支持暂停、进度跳转和倍速。两种模式只监听 127.0.0.1 随机端口，Ctrl+C 关闭。无桌面时设置 `KAMOME_NO_BROWSER=1` 可只输出地址。
- Jetson 执行正式飞行任务时，从交接开始将日志写入 `~/.local/state/kamome/maps/<时间戳>.klog`。用 `scp kamome-jetson:~/.local/state/kamome/maps/文件名.klog temp/` 取回指定文件。开发机仿真通过环境变量 KAMOME_KLOG 指向新文件，已有文件不会覆盖。
- .klog 为逐行 JSON，每帧依次为相对时间（秒）、位置（前、右、上，米）、航向（弧度）、阶段和展开的点坐标（厘米）。LIO 位姿和雷达采样时间差须小于 0.2 s，约 5 Hz 抽样。后台队列最多四帧，拥堵时跳帧，不阻塞飞控。地图使用 6 cm 网格，最多显示 65000 个点，回放文件上限 128 MiB。日志可能包含场地信息，原始记录保留在本机。

见[EX6 仿真与部署](../Experiment/preEX/EX6/README.md)。

## EX5 航线

[实验复现与部署](../Experiment/preEX/EX5/README.md)包含两套任务、模拟障碍物和校验命令。开发机与 Jetson 共用 `taskmgr/route.py`。模拟点云由 Gazebo 位姿和解析几何生成，实机从 MID-360 读取。EX2 的电机台架入口仅支持基础起降。

## Taskmgr

Taskmgr 是 KAMOME 唯一的上层任务调度中心，随 Jetson Orin Nano 开机启动。已部署系统自检、MID-360 采集与自动任务。[任务解释器](../missions/README.md)支持 FAST-LIO2 水平定位与 [Offboard 自动起降](../logs/261210/README.md)。现已接入实时 K230 视觉、双线扫掠、锁定坐标对齐和任务原点返航。

- **进程调度**。Taskmgr 按任务依赖启动和停止驱动、定位、视觉、规划及飞控通信进程。ROS 2 负责节点间通信。Taskmgr 根据数据是否持续更新判断模块就绪，同时记录进程退出和数据超时的原因。
- **控制调度**。Taskmgr 管理任务状态和控制权，同一时刻只允许一个任务向 Offboard 接口提交控制目标。PX4 保留实时飞控、遥控联锁和失联保护。开机或服务重启后加载已发布脚本并等待人工触发。存在失败标记时保持暂停。
- **调试入口**。调试机经 SSH 访问同一个 Taskmgr 实例，查看状态、健康与日志，并请求启停。首选同网 Wi-Fi，其次 USB，跨网使用 Tailscale。重连不重复启动。Jetson 与 PX4 之间的 USB MAVLink 链路独立，调试机断开不等同于飞控失联。

### 启动与调试

运行 `bash taskmgr/ctl health` 或打开 Web 面板查看[整机数据健康](../taskmgr/README.md#整机数据健康)。校时使用[USB 开机校时](../setup/time-sync/README.md)。

笔记本从项目根目录操作。沿用本机私有的 `config/local.env` 中的 `JETSON_HOST`（用户名@USB地址）和 `JETSON_SSH_KEY`。首次使用前核实并保存 USB 主机密钥。Wi-Fi 复用同一主机密钥校验。

```bash
./taskmgr/ctl web
# 在浏览器打开 http://127.0.0.1:8765/ ，Ctrl+C 关闭转发
./kamome watch
./kamome status
./taskmgr/ctl start check
./taskmgr/ctl stop "$RUN_ID"
./taskmgr/ctl start mid360
```

启动自检或独立采集前确认 Taskmgr 空闲。停止前将 `RUN_ID` 设为状态中的 32 位 run 值。强制局域网时使用 `TASKMGR_LINK=lan ./kamome status`，先配置 [SSH 选路](../setup/remote/README.md)。Web 转发前先关闭旧隧道。SSH 认证后访问板端用户私有 Unix 套接字，Web 仅监听调试机回环地址。共享调试机上的其他本地用户也可能访问开启的隧道，用完即关闭。

同一时间只运行一个任务。自检持续输出负载与心跳，手动停止。采集任务启动驱动并监视点云和 IMU 的递增时间戳，避免与手工驱动同时运行。15 秒内未就绪或就绪后 3 秒没有健康更新时停止进程组并报告故障。状态页保留最近 40 条事件，按开机后秒数显示。服务重启清空内存事件。无失败标记时加载任务并等待人工联锁，有失败标记时等待复位。自检与独立采集不会自行恢复。

仅在确认飞控已上锁、电调动力已隔离后停止任务并重新部署。安装会重启服务。普通已发布脚本可能自动加载；QR-T 单次任务须明确重新发布。运行定位任务前需完成 [EX3 构建](../Experiment/EX3/README.md)。在笔记本项目根目录执行以下命令，板端需已有 ROS 工作区和雷达配置。安装启用用户级 systemd 服务及 linger，允许用户管理器在无人登录时运行。

```bash
source config/local.env
tar cf - taskmgr | ssh -i "$JETSON_SSH_KEY" "$JETSON_HOST" 'cd ~/uav && tar xmf - && bash taskmgr/install.sh'
```

板端用 `systemctl --user status taskmgr` 排查，停用用 `systemctl --user disable --now taskmgr`。此操作不会关闭其他用户服务共用的 linger。

### 后续验收计划

1. Jetson 在没有调试机连接时冷启动，确认 Taskmgr 按脚本是否已发布进入联锁等待或空闲状态。分别经 Wi-Fi 和 USB 查询状态，切换连接后核对任务编号与进程数量。
2. 以 EX3 验证调度。保持动力断开，先启动 MID-360 驱动，确认点云和 IMU 时间戳连续，再启动 FAST-LIO2。记录静止漂移、已知距离移动误差、回到起点的误差、输出频率、延迟与资源占用。此阶段不向 PX4 注入定位或发送控制目标。
3. 中断雷达数据，检查 Taskmgr 能报告定位失效。停止任务后确认相关进程退出。EX4 已验证静态融合，仍需核对已知位移、真实动态定位和人工接管。

日常使用 [landmark.kmgr](../missions/landmark.kmgr) 或 [qr-then-landmark.kmgr](../missions/qr-then-landmark.kmgr)。最新两段实飞和超时返航见[验收记录](../logs/261225/vision-flight/README.md)。更换视觉目标的适配器和模型契约见[视觉接口](VISION-API.md)。本机校验与发布方式见[任务说明](../missions/README.md#已验收入口)。

### 任务日志

2026-12-24 起，垂直包线拒收的控制帧在 Taskmgr 日志中以 `VERTICAL phase=` 标识，正常高度 CSV 仍只写通过检查的帧。历史版本的 `trip=delta` 表示 PX4 与 LIO 相对高度差绝对值超过 0.35 m，`height` 表示 LIO 高度非有限或超出 −0.2 至 1.85 m，`accel` 表示竖直加速度绝对值超过 6 m/s²。多项同时触发用 `+` 连接。`t` 是 Jetson 单调秒，`diff_m` 为 PX4 减 LIO，`bias_m` 为上一有效帧的修正量。以首次异常及对应阶段为准，退出时的 traceback 可能重复同一条异常。

地标任务进入重捕时，同一条阶段切换事件给出 `vision`、`camera`、`age_ms` 和修正高度 `h_m`。无切换时，持续拒收的诊断最多每秒一条。详见[地标诊断](../Experiment/landmark/search/README.md#降落诊断)。

`./kamome watch` 显示实时状态和最近一轮飞行阶段时刻。Jetson 日志目录为 `~/.local/state/kamome/height/` 和 `~/.local/state/kamome/voltage/`。每个任务按启动时间和 PID 分文件。定高记录 PX4 与 LIO 相对高度、修正高度、垂速、ToF 和计时。电压记录带飞控模式、任务阶段、四路 PWM 和 PWM 样本年龄。用 `sudo journalctl -b _SYSTEMD_USER_UNIT=taskmgr.service -o short-iso-precise` 对照事件。

## MID-360 数据采集

2026-12-19 整机已接线。独立 ROS 2 原始订阅约 5 秒收到 51 帧点云、1001 条 IMU，旧版 Taskmgr 每路只统计到约 8 Hz。现改用 ROS 2 原始消息订阅，检查时间戳递增和非空点云，整机复测约 10 Hz 和 200 Hz。以下流程适用于供电和网络已接通的台架。独立启动前先停止 Taskmgr 的 mid360 任务。

Jetson 使用 ROS 2 Jazzy、Livox SDK2 和 Livox ROS Driver 2。驱动读取板上的 `config/mid360.json`。该文件保存本机与实物雷达的地址，留在部署设备上。雷达接口的 NetworkManager 连接配置为随网线接入自动激活。

在 Jetson 项目根目录执行：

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

在笔记本项目根目录运行：

```bash
./livoxviewer2/Viewer2_2.6.2_Linux/JetsonPreview.sh
```

笔记本通过 USB SSH 从 Jetson 读取 ROS 2 点云，WebViewer 只监听本机回环地址，启动时自动打开默认浏览器。默认订阅 `/livox/lidar`，优先复用已有发布者，找不到时临时启动 MID-360 驱动。预览为纯黑底，只显示点云和细灰坐标轴。拖动旋转，滚轮缩放，双击重置视角。终端按 Ctrl+C 停止预览，并退出由脚本启动的驱动。

- `--check` 收到有效点云后输出摘要并退出。`--no-browser` 只打印预览地址。
- `--points` 和 `--rate` 控制预览点数上限与帧率上限，默认每帧传输全部有限坐标点、每秒最多 6 帧。需要降低本机预览负载时可指定 `--points`，取样只影响预览。
- 在环仿真使用 `--no-start --topic /仿真点云话题 --domain 0` 订阅已有发布者，域号按仿真环境设置。发布者与 Jetson 跨主机通信时，可用 `--discovery subnet` 启用子网发现。
- 已验证实物 MID-360 的 `CustomMsg` 可通过 USB SSH 到达本机 WebViewer 数据接口，并用测试发布者验证了 `PointCloud2` 订阅。完整在环链路待接入实际仿真发布者后验证。

### PX4 ULog 与传感器联录

在 Taskmgr 用户服务设置 `KAMOME_ULOG_DIR`，令其指向 Jetson 上已创建的可写目录。当前 flight 解释器通过原 USB MAVLink 串口请求日志流，在同一进程接收并确认分片。预检在收到新的有效 ULog 数据后才允许交接。每个解释器进程创建独立 `.ulg`；任务退出时会请求停止并记录丢失分片。因此故障退出后的模式变化和落地可能不在该文件中。

雷达、IMU、里程计和相机由 [capture.sh](../Experiment/landmark/search/capture.sh) 另录入同轮的 `sensors/`。脚本的 READY 代表联录已预热。将新目录传给脚本时，该目录须尚不存在。见[实飞联录与分析](../logs/261223/search/ulog-flight-155802/analysis.md)。

## 后续实验的高度输入

当前 Jetson Taskmgr 以 FAST-LIO2 相对起飞高度作为任务反馈。PX4 本地高度用于换算设定点，PX4 垂速用于短时起飞及定高稳定判据。保留 LIO 新鲜度、跳变和高度包线保护。两路高度差用于日志诊断。ToF 保留原始值、相对值与数据年龄供回读，缺测或跳变不影响任务判定。历史冻结实验包保留各轮的原始实现。

## K230 下视 USB 图像

[T 形地标搜索与录像](../Experiment/landmark/search/README.md) 已验证 Jetson 原始 MCAP 与逐帧视频联录，地面试录保存在 Jetson 的 ~/uav/logs/261223/search/ground04。只读 landmark_probe 使用虚拟运动反馈。[地标飞行任务](../missions/landmark.kmgr) 通过 Taskmgr 的 flight 入口使用实时 K230、PX4 和 MID-360 数据，起飞预检要求新相机帧，锁定后继续按场地坐标对齐，到位后直接交给 PX4 降落。

[原地偏航录像及离线对时](../Experiment/landmark/README.md) 使用独立 MJPEG 接收进程。

### 下视图方向约定（2026-12-23）

以重新摆正的练习本封面文字上方为机头。5 帧中[原图](../logs/261223/k230/aligned-raw.jpg)文字倒置，中央图案右侧长边与竖直方向偏差约 0.4° 以内，采用 180° 旋转。原始像素 (u,v) 映射为 (1919−u,1079−v)。[校正图](../logs/261223/k230/aligned-up.jpg) 上为机头，下为机尾，右为机体右侧。安装或传感器翻转设置变化后须复测。

Jetson 将 `~/uav/config/k230-camera` 加入 Python 模块路径，使用 [body_frame.py](../config/k230-camera/body_frame.py)。快照和 MJPEG 保持原始 1920×1080。解码后调用 `body_frame.nose_up(frame)` 一次，输出同尺寸，无裁切或补边。也可直接检测原图，对原始像素点调用 `body_frame.nose_up_pixels(points)`，勿重复旋转。校正像素 (u,v) 相对图像中心的前、右偏移分别为 539.5−v、u−959.5 像素。仅确定平面朝向，图像中心不代表已标定光心或机体原点，米制定位仍需内参、畸变和安装外参。

### 采集与传输

- Jetson 的 `k230-camera.service` 开机启动，连接 K230 后通过 CanMV 协议在运行内存加载 `config/k230-camera/camera.py`。GC2093 采集模式为 1920×1080、60 FPS，传感器输出绑定到虚拟显示的视频层，由板端 JPEG 编码和 USB 传输，Jetson 收到约 30 FPS。K230 端无需运行本地屏幕预览、目标识别或融合。镜头朝下固定后，画面即为机体下方视角。设备暂离时接收端停止提供旧帧并自动重试。
- 台架观察到旧版直接对 YUV 帧调用 `compress_for_ide()` 时有紫绿偏色、重影和底部噪点。改用传感器到虚拟显示的视频层后，1080p 实拍画面恢复正常。1080p60 采集和 1280×960@90 采集的 USB 实收均约 30 FPS。JPEG 质量 95 的测试未输出有效帧，当前采用 85。[CanMV USB 图像说明](https://www.kendryte.com/k230_canmv/en/main/faq.html)
- Jetson 上的 OpenCV 可通过 `cv2.VideoCapture('http://127.0.0.1:8766/stream.mjpg', cv2.CAP_FFMPEG)` 读取 MJPEG，`/snapshot.jpg` 提供最新一帧。HTTP 仅绑定 Jetson 回环地址。电脑可通过既有 USB SSH 链路转发 `-L 8767:127.0.0.1:8766`，浏览器打开本机 8767 端口的 `/stream.mjpg`。
- 部署文件在 `config/k230-camera/`。将该目录放在 Jetson 的 `~/uav/config/`，运行 `bash setup/install-camera.sh` 按实际用户及检出路径安装 systemd 服务。用 `journalctl -u k230-camera.service` 查看接收状态。CanMV IDE 与接收服务共用串口，需切换到 IDE 时可先停止服务。[CanMV 图像接口](https://www.kendryte.com/k230_canmv/en/main/userguide/how_to_use_ide.html)

- 笔记本已验证 USB 枚举为 CanMV CDC ACM，稳定设备名含 `Kendryte_CanMV`。当前固件通过 CanMV 帧缓冲传图，Jetson 端从上述 MJPEG 地址读图。
- 2026-12-13 旧预览诊断曾返回空帧缓冲。部署上方的 USB MJPEG 采集后已获得实拍图像，整机取流约 30 FPS。当时的任务内 AprilTag 与视觉定位尚未验证。
- 板端可识别 AprilTag、颜色和其他目标。Yahboom 的 Jetson AprilTag 例程使用 USB 转 TTL，波特率 115200，发送像素边界框、标签 ID 和图像内旋转角。要用于米制相对定位，需用已知标签尺寸及实际采图分辨率下的内参标定，获取角点或经验证的相对位姿，再根据相机安装外参转换到机体坐标系。[Jetson 串口例程](https://www.yahboom.net/study/K230/15099/) · [AprilTag 板端例程](https://www.yahboom.net/study/K230/15018/)
- Wi-Fi RTSP 为可选取流方案，帧率和端到端延迟待测。现行 Jetson 取流用上方的 USB MJPEG。[RTSP 例程](https://www.yahboom.net/study/K230/15065/)

## 原厂 N1 与 DJI Onboard SDK 参考

原厂 N1 保留时，可用 DJI OSDK 读取遥测并发送飞行控制指令，由 N1 执行闭环控制。DJI 的 M100 设置流程包括通过 Micro-USB 接入 DJI Assistant 2、启用 API Control、匹配串口波特率和核对固件对应的 SDK 版本。M100 遥测使用 Broadcast，其遥控器 F 档允许 SDK 控制。此路径为资料核对，尚未在项目实物上验证。[软件设置](https://developer.dji.com/onboard-sdk/documentation/development-workflow/environment-setup.html) · [固件版本对应表](https://developer.dji.com/onboard-sdk/documentation/appendix/versioning.html) · [遥测](https://developer.dji.com/onboard-sdk/documentation/guides/component-guide-telemetry.html) · [控制权](https://developer.dji.com/onboard-sdk/documentation/guides/component-guide-control-authority.html) · [飞控示例](https://developer.dji.com/onboard-sdk/documentation/sample-doc/flight-control.html)

## 下视测距接入

2026-12-19 在外设正常供电、动力隔离时将 PX4 原生参数 `SENS_EN_VL53L1X` 设置为 1。重启读回 922 项，仅该项变化。无需 Jetson 发送启动命令，驱动已自动在外部 I²C4 的 0x29 启动，朝下方向 25，Jetson 收到约 16–17 cm。保持 `EKF2_RNG_CTRL=0`。复建时应先确认模块供电及总线正常。当前驱动初始化等待数据就绪缺少超时，异常上电顺序需要额外验证。

2026-12-17 已验证 VL53L1X 手动启动及 MAVLink 读数。约 0.5 m 偶发跳至 1.2 m，需用大靶板排查多区域回波。当前未启用高度融合。

本机 NxtPX4 V2 无卡固件的构建配置已启用 `vl53l0x` 和 `vl53l1x`。模块原理图标记 VL53L0X，但实物型号经用户确认为 VL53L1X。台架使用 I²C4 上的 `vl53l1x` 驱动，量程以实测为准。台架检查 PX4 的 `distance_sensor` 距离、朝向及有效性，再经现有 USB MAVLink 验证 Jetson 接收。先保持高度融合参数原值，测出不同地面上的有效范围、倾斜影响及失效行为，再决定是否启用测距辅助高度融合。[PX4 v1.17 测距驱动](https://docs.px4.io/v1.17/en/modules/modules_driver_distance_sensor)

## ELRS 接收机与手动接管

接收机通过 CRSF 使用 `GPS1 / UART1`，本项目不接 GPS。QGC 中将 `GPS_1_CONFIG` 设为 `Disabled`，释放该串口，再将 `RC_PORT_CONFIG` 设为 `GPS1`，保存并重启。若 `RC_INPUT_PROTO` 已锁定其他协议，将其改为 `CRSF`。当前无卡固件已包含 `rc_input` 驱动。

2026-12-14 已通过 USB MAVLink 写入并保存 `GPS_1_CONFIG=0`、`RC_PORT_CONFIG=201` 和 `RC_INPUT_PROTO=6`。重启后读回一致，前后共同可见的参数仅有上述三项变化。禁用 GPS 后有 11 项 GPS 专用参数不再列出。`rc_input status` 确认 `/dev/ttyS0` 正在以 CRSF 等待信号，首次仅接 USB 时收到 0 字节。接收机正常供电亮灯后，UART1 已收到字节，驱动仍在搜索 CRSF，尚未发布有效遥控通道。用户确认遥控器与接收机尚未对频。后续两次检查中，UART 接收计数均为 6129，PX4 未发布 `input_rc` 或有效的 `RC_CHANNELS`。用户随后确认 ExpressLRS Lua 显示 `C`，无线链路已连接。换到另一 USB 控制器后复测，PX4 在 `/dev/ttyS0` 锁定 CRSF，连续收到 16 路通道，未报告失联或失控保护。拨动横滚和俯仰时，30 秒内采得 300 条 MAVLink 遥控通道消息，CH1 为 1001–2012 µs，CH2 为 989–2012 µs。QGC 第二次校准已完成，另通过 USB 读回确认 Roll 为 CH1、Pitch 为 CH2、Throttle 为 CH3、Yaw 为 CH4。四路端点均为 1000–2000 µs，横滚、俯仰和偏航中位为 1500 µs，油门最低位为 1000 µs。已保存参数并确认退出校准状态。飞行模式拨杆、手动接管和失联行为待验收。

同日通过 USB 读到 PX4 的主电源总压约 23.08 V（MAVLink 采样约 23.05–23.10 V）。该值来自飞控电池 ADC，用户确认台架稳压源输出为 23 V，读数与供电设定相符。本次遥测同时显示 `BAT1_N_CELLS=4`、约 15 A 和 100% 电量，电流及电量参数尚未验收。

### 实机拨杆联锁与历史配置

当前有效模式为 Altitude 与 Offboard。下列 Stabilized 记录仅用于追溯旧配置。现场操作见[安全速查](SAFETY.md)。

摇杆映射为 CH1 横滚、CH2 俯仰、CH3 油门、CH4 偏航。保留 SA、SB、SC、SD 的原始通道 CH5–CH8。实机人工模式更新为 Altitude，SD 高位请求 Jetson Offboard，低位请求 Altitude。Offboard 接管须通过 PX4 的外部设定值及状态估计检查。

实机此前保存 `RC_MAP_FLTMODE=8`、`COM_FLTMODE1–5=8`（原 Stabilized 设置）、`COM_FLTMODE6=7`（Offboard）、`MAN_ARM_GESTURE=0` 和 `COM_DISARM_MAN=0`，USB 读回一致。已在上锁状态验证 SD 从高位 Offboard 拨回低位 Stabilized，Offboard 高位时报告外部控制信号缺失。实机已保存并读回 `COM_OBL_RC_ACT=4`（Land），保留 `COM_OF_LOSS_T=1.0`（Offboard 信号超时判定）和 `COM_FAIL_ACT_T=5.0`（通用失效动作延时，是否生效由 PX4 当前状态决定）。自动降落需要有效的本地高度和位置估计。Gazebo x500 关闭 GNSS 融合，由回环 MAVLink 注入模拟外部定位及 Offboard 指令。约 4.9 m 高度下，只中断指令时 PX4 进入 Land；同时中断两路时，PX4 先进入 Land，水平位置判无效后切到 Descend。两组均触地并自动上锁。Descend 依赖仍有效的姿态等机载估计，无水平位置控制。实际 Jetson 和实机降落待验收。用户确认地面上锁联锁，空中由 PX4 保护。实机已刷写联锁固件，`RC_MAP_ARM_SW=0`、`COM_RC_GND_ILK=1` 已读回。CH9 分配给 SE，SA 可保持高位。

#### PX4 地面解锁联锁与 SE 急停

[Commander 补丁](../config/rc-ground-interlock/px4.patch) 在飞控上执行，使用 `COM_RC_GND_ILK=1`、`RC_MAP_ARM_SW=0`、`RC_MAP_KILL_SW=0`、`MAN_ARM_GESTURE=0`、`COM_DISARM_MAN=0`。保持 CH3 油门、CH5–CH7 对应 SA/SB/SC、CH9 对应 SE 的标定。低、高分别要求归一化值小于 −0.9、大于 +0.9。遥控至少 9 路，帧龄小于 300 ms。

**地面链路联锁**（SD 低为人工 Altitude，高为自动 Offboard）

| 地面条件 | 飞控行为 |
|---|---|
| 未收到有效遥控 | 选择 Offboard 上锁待命，即使有外部指令也不允许解锁 |
| 遥控有效，SD 高，无有效 Offboard 指令 | 上锁待命。若从人工档未起飞怠速切入，先上锁，避免模式切换被拒后仍处于人工怠速 |
| 遥控有效，SD 低 | 允许按下述人工联锁操作，不要求 Jetson 在线 |
| 指令恢复或遥控重连 | 保持上锁，SA 保持高位不能触发解锁。PX4 要求先在人工档解锁，有效指令流建立后才可切入 Offboard |

飞控以 PX4 对 Offboard 控制消息时效、控制类型及对应估计有效性的检查为准，`COM_OF_LOSS_T=1`。该检查不识别发送端硬件身份。只有 USB、MAVLink 心跳或当前版本 Taskmgr 在线均不够。无遥控待命时 QGC 可显示 Offboard 信号缺失。起飞后按下表处理，断链不会直接触发 SE 停桨。

- 正常解锁前确认落地、SE 松开、SB 和 SC 均低、油门最低。SA 低→高发起一次标准解锁检查。上电时 SA 已高不会解锁，外部 Arm 不能绕过联锁。地面 SA 降低或 SB/SC 离开低位会请求上锁，空中不因这三个开关直接停桨。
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

#### 实机人工定高档

实机已刷写并重启读回参数。SD 低位已实测选择 PX4 Altitude，SD 高位仍配置为 Offboard。CH3 归一化行程的 −70 至 +70 是高度保持区，按当前 1000–2000 µs 标定约为 1150–1850 µs。高于 +70 请求上升，低于 −70 请求下降，满杆目标约 0.5 m/s。油门死区和限速由 `MPC_ALT_THR_DZ=0.70`、`MPC_ALT_VEL_MAX=0.50` 实现，只用于 Altitude 模式。机载高度参考为气压高度，关闭 ToF 高度融合，测距继续通过 MAVLink 独立观测。Altitude 控制垂直高度，水平位置可随动量或风漂移。

用 `bash config/manual-altitude/build.sh sitl` 构建并运行 `bash config/manual-altitude/run.sh` 可复现 Gazebo 试验。用 `bash config/manual-altitude/build.sh board` 构建 NxtPX4 V2 固件。该构建包含地面解锁联锁补丁。Gazebo 记录的满杆速度约为上升 0.49 m/s、下降 0.51 m/s，±70 边界各观察 4 秒的高度波动均约 0.017 m。实机飞行动态待验收。

### Gazebo 拨杆验收

2026-12-14 使用独立 PX4 SITL（系统编号 5）和 Gazebo x500。实体飞控通过 USB 提供 `RC_CHANNELS`，本机转发到回环地址上的模拟飞控。QGC 仅连接模拟飞控。RadioMaster 的 SC 拨杆实测为 CH7，三档约为 999、1503 和 2000 µs，SITL 分别切到 Stabilized、Altitude 和 Acro。重试前已重置仿真，Gazebo GUI 确认跟随 `x500_4`。第二次试飞已记录 Acro 解锁和离地，用户确认试飞通过。验收结束时 PX4 报告虚拟机已落地、已上锁。参数只配置到 SITL，实体飞控保持原设置。日志见 `TRASH/elrs-gps1-20261214/acro-sitl/`。

## Jetson 与 PX4 的 USB MAVLink

2026-12-18 整机复核通过。开发机经 USB 网络访问待命的 Taskmgr，Jetson 独立读取到约 1 Hz 的 PX4 心跳并请求参数，MAIN 5–8 最小值均返回 1150 µs。飞控处于 Altitude 上锁状态。此项未测试 Offboard 接管。

笔记本连接 Jetson 的 USB-C 数据接口进行 SSH 调试。NxtPX4 V2 的 USB-C 接口经数据线接 Jetson 的 USB-A 主机口。Jetson 端通过 `/dev/serial/by-id/` 选择名称含 NxtPX4 的 CDC ACM 串口，同一接口也可能显示为 `/dev/ttyACM0`。现有 `dialout` 权限可直接访问。

已用板上的 pymavlink 验证 PX4 心跳、固件读回和参数读写。应用端通过这条 USB 接口交换 MAVLink 消息。项目统一使用 PCB 丝印 CH5–CH8、QGC Motor 1–4 和 DJI M1–M4 的对应顺序。微空 PX4 1.14.3 上，QGC 的逻辑 MAIN 编号与丝印有对应关系。实际接线、已写入的 `PWM_MAIN_FUNC5–8` 参数及逐路复测方法见 [硬件文档](HARDWARE.md#nxtpx4-v2-与-m100-的输出映射)。

### 6S 电池低压保护与遥测

已部署 [电压保护补丁](../config/lipo6s-protection/px4.patch)。主电池组端电压持续 ≤22.2 V 两秒时至少报低电量，持续 ≤21.6 V 一秒时至少报临界电量。初始阈值按 6S 组端电压设置，分别相当于 3.70 和 3.60 V 的单节平均值。保护与 PX4 原有余量告警并行，取较高等级；`COM_LOW_BAT_ACT=2` 使用 PX4 的 Land 失效动作。无 GPS 场景仍依赖可用的机载估计与 PX4 的下降降级路径。飞控只测组端电压，额定容量和平均单节电压不能代替逐节测量。[PX4 电池保护说明](https://docs.px4.io/v1.17/zh/config/safety#battery-failsafes)

实际参数为 `BAT1_N_CELLS=6`、`BAT1_CAPACITY=5400`、`BAT1_V_EMPTY=3.5`、`BAT1_V_WARN=22.2`、`BAT1_V_LAND=21.6`。因电流输入未校准，`BAT1_A_PER_V=0`，遥测电流零值不用于判断实际负载。MAVLink 电压已经过本机 USB 验证，RadioMaster 在 EdgeTX 的 Telemetry → Discover New 中已确认收到主电池电压。Jetson 可直接订阅由串口所有者转发的 `BATTERY_STATUS`，在项目虚拟环境运行 `config/lipo6s-protection/read_voltage.py udpin:127.0.0.1:14551`，端口与实际 MAVLink 转发配置一致。2026-12-19 Jetson 经 USB 直接收到 BATTERY_STATUS，组端约 23.31 V，转发端口另验。[EdgeTX 遥测菜单](https://manual.edgetx.org/bw-radios/model-select/telemetry)

### Jetson 实机控制验收

- 2026-12-19 飞控重启前后完整比对 922 个参数，只有 `EKF2_EV_CTRL` 从 0 变为 1。沿用定制固件，未修改高度、速度、航向或 GPS 配置。Jetson 经 [EX4](../Experiment/EX4/README.md) 的转换发送水平定位，停发后不能假定位置继续有效。PX4 本地高度和垂速用于定高，板端 ToF 用于地面基线、包线和高度差校验。PX4 未开启测距融合。
- 本版本 PX4 的 EKF 在静止时也设置 128 位。地面要求状态包含 303 的全部位（姿态、水平与垂直速度、相对水平位置、垂直位置、水平辅助），并排除故障位 1024 和 2048。静止位 128 可以与有效水平辅助同时出现。状态 37 和 165 均不能启动。
- SD 只负责遥控器的模式请求。需要确认 Jetson 软件不会抢占人工档和上锁联锁。实机依次验收 SA/SB/SC、SD 在 Offboard 和 Altitude 间的交接、遥控失联、Jetson 进程停发、USB 拔插及恢复后的行为。失联保护见上文空中失联与迫降。实机正常自动起降已验证，空中失联仍待独立验收。
- 由 Jetson 上单一进程持有 USB 飞控串口，QGC 和远程只读诊断经 MAVLink 转发。验收两端冷启动、Jetson 服务重启、USB 重插、实际供电和端口权限。无卡飞控在 Jetson 断开时缺少现有同链路日志，断连试验需要独立观测通道。
- 主电池参数已改为 6S 5400 mAh，并启用低压告警与降落。待完成飞控电压与独立仪表的带载对照及电流校准。VL53L1X 已验证重启自启动，由任务解释器读取测距。
- 最终装机后验收传感器朝向、姿态与水平、实际载荷下的振动和 Altitude 定高。已有电机顺序、共地及逆顺时针台架记录可作为装机复核基线。

### 笔记本直连时的 USB 识别

2026-12-14 遥控联调期间，飞控已进入 PX4 运行态并在线近 20 分钟。随后笔记本 xHCI 控制器报告停止响应，该控制器上的飞控、集线器和内置摄像头同时掉线。另一控制器已确认能重新枚举 USB 键盘。此时从 `journalctl -kf` 检查插入事件，优先将飞控接至已验证可用的另一控制器端口。普通用户执行 `dmesg` 出现权限错误时，可使用上述日志命令。换到另一 USB 控制器后，飞控从引导程序切换至正常的 PX4 USB 串口。原故障端口尚未复验。

用 `lsusb` 和 `journalctl -k -f` 核对 VID:PID。`3162:004b` 是 PX4 引导程序，`1b8c:0036` 是 PX4 运行态，按住 BOOT 上电后出现的 `0483:df11` 是 STM32 ROM DFU。引导程序和运行态都可能显示 `HKUST UAV NxtPX4`，也都可能创建 `/dev/ttyACM0`。QGC 正常连接的验收依据是运行态串口持续存在并收到 PX4 的 MAVLink 心跳。

2026-12-12 通过 ROM DFU 核对本板的 Flash 与 EX2 原厂备份一致。选项字节显示 RDP 为 Level 0（`0xAA`），正常启动地址为 `0x08000000`，BOOT 置高时为 `0x1FF00000`。ST‑LINK/V2 可被笔记本识别，SWD 仍未读出目标 ID。读取启动现场需要先确认 [J11 调试接线](HARDWARE.md#nxtpx4-v2-的-swd-调试接口) 和探头的目标连接。

同日通过 ROM DFU 从 EX2 备份重刷原厂 PX4 1.14.3 的应用区（`0x08020000` 至 `0x081DFFFF`）。完整 Flash 回读与刷写前及原厂备份逐字节一致，覆盖引导程序和 DJI 参数所在扇区。退出 DFU 与断电 10 秒后从原 USB 接口冷启动时，引导程序均出现约 4 秒，PX4 运行态 USB 仍未出现。

重新接入 ST‑LINK 后，先进入 ROM DFU 成功建立 SWD，再经调试器复位回原厂应用。正常启动时多次采样均落在 `0x08156414`，向量表指向应用区 `0x08020000`。原厂镜像反汇编显示该指令轮询 SDMMC1 的 `STA` 寄存器 `0x52007034`。采样的 `STA=0x00002000`，命令状态机保持活动，没有出现该循环等待的完成、超时或 CRC 事件。CFSR 和 HFSR 在采样时均为零。已将卡点缩小至 microSD 初始化，底层原因待验证。

同一次调试复位后的 USB 日志显示，PX4 运行态 `1b8c:0036` 在引导程序枚举约 109 秒后短暂出现，约 1 秒后断开。SDMMC 等待之后可能还有第二处故障，仍需捕捉断开时的 CPU 状态。现场 microSD 卡无法插入，未完成插卡对照。

重新插紧 Debug 排线后，从 ROM DFU 通过 ST‑LINK 复位，飞控随后在无卡状态稳定枚举为 `1b8c:0036`。向 USB 串口发出 GCS 心跳后收到了 PX4 心跳。运行态读回原厂 PX4 1.14.3 和 909 项参数，与 EX2 基线一致。板上启动日志记录了 `/dev/mmcsd0` 格式化失败、`dataman` 启动失败和 `Missing FMU SD Card`。该轮验证覆盖当前 USB 和 MAVLink 会话，普通拔插冷启动的稳定性仍待复测。

随后拔掉 ST‑LINK 和 Debug 排线，在无 microSD、电调断开、仅通过 USB 给飞控供电的条件下，连续三次断电至少 10 秒再上电。引导程序枚举至运行态 `1b8c:0036` 均约 5 秒，三次 QGC 遥测日志均收到 PX4 心跳。第三次 QGC 保持同一进程，自动重连。冷启动复测期间未刷写，首次冷启动读回的 909 项参数与 EX2 基线一致。此前 SDMMC 长等待的成因仍未确认，microSD 槽及缺卡相关功能仍待处理。本次验收范围为台架 USB 和 QGC 连接。

原厂参数备份中，MAVLink 实例 0 使用 TELEM1（UART2，57600 波特）。只读监听时，3.3 V USB‑TTL 的 RX 接飞控 J4 3 脚（TX），GND 接 J4 1 脚。笔记本接入 CH340 时，若内核日志显示 `brltty` 占用随后移除 `ttyUSB0`，可将适配器移出触发冲突的 Terminus `1a40:0101` 扩展坞。2026-12-12 台架上曾临时停止误启动的 `brltty-udev.service` 并重新绑定 `ch341`，串口随即恢复。[微空串口映射](https://micoair.com/zh/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual#串口映射) · [Ubuntu BRLTTY 问题记录](https://lists.ubuntu.com/archives/foundations-bugs/2023-October/504370.html)

### 无 microSD 固件

2026-12-12 构建并刷写了基于 PX4 1.17.0 的 `hkust_nxt-dual_nosd`。板级配置禁用 NuttX 的 MMC/SD 和 STM32 SDMMC1，保留 USB CDC、MAVLink 和内部 Flash 参数。`dataman` 使用 RAM，任务和围栏数据随断电丢失，飞控不再能把 ULog 写入 microSD。缺卡预检配置沿用原设置。运行时已确认 `/dev/mmcsd0` 不存在且 `dataman` 分配了 68,528 字节 RAM。

从项目根目录执行 `bash config/nxtpx4-v2-no-sd/build.sh` 可重建。镜像从 PX4 的 `build/hkust_nxt-dual_nosd/hkust_nxt-dual_nosd.px4` 获取。原厂 PX4 1.14.3 的整片 Flash 和独立参数备份仅保存在本机的 [EX2 实验目录](../Experiment/EX2/README.md)。升级后核对并恢复了六项被新版本默认值替换的电机位置参数，第一次冷启动读回的 69 项 DJI 项目配置与基线一致。

刷写由 PX4 引导程序校验 CRC。在仅连接 USB 的条件下，断电 10 秒后冷启动两次，引导程序至 PX4 USB 枚举均约 6 秒。QGC 两次均收到 PX4 心跳，第二次由同一个进程自动重连。验收期间电调全程断开，未实测新固件的电调响应。此前原厂固件也有的 MTD 初始化报错仍会出现。

### 恢复 M100 PWM 配置

[QGC 参数基线](../config/nxtpx4-v2-m100-pwm.params) 源于本机 NxtPX4 V2 的微空 PX4 1.14.3 配置，2026-12-18 在定制 PX4 1.17.0 上将 MAIN 5–8 最小值更新为 1150 µs，上锁和最大值分别保留 1000 和 1900 µs。文件包含电机几何、MAIN 功能及 400 Hz PWM 设置。导入前确认机架是 Generic Quadcopter X（`SYS_AUTOSTART=4001`）、`SYS_HITL=0`，并保持电调断开。

在 QGC 的 **车辆配置 → 参数 → 工具 → 从文件加载** 选择该文件，确认参数差异后应用。重启飞控，读回 [四路输出映射](HARDWARE.md#nxtpx4-v2-与-m100-的输出映射) 并逐路复测。更换固件或飞控时，先核对逻辑 MAIN 与物理针脚的映射。[QGC 参数操作说明](https://docs.qgroundcontrol.com/master/en/qgc-user-guide/setup_view/parameters.html)

## EX1 姿态同步与硬件在环

[EX1 实验说明](../Experiment/EX1/README.md) 记录笔记本、Jetson、飞控和雷达的台架分工、脚本入口及日志。实物姿态阶段将飞控四元数同步到 Gazebo，同时验证 Jetson 接收飞控遥测和 MID-360 点云。虚拟飞行阶段由真实飞控处理 Gazebo 的虚拟传感器并返回电机控制量。MID-360 实物点云作为并行通信验证，尚未加入虚拟飞行的状态估计或避障。

实机沿用 USB MAVLink 遥测和 Offboard 接口。实际飞行应基于真实传感器的有效位置估计，使用 PX4 输出到实物电调，并验证 Offboard 链路中断时的失效保护。[PX4 1.14 Offboard 文档](https://docs.px4.io/v1.14/en/flight_modes/offboard)

EX1 的虚拟传感器、Gazebo 电机桥接和自动测试航线只供台架使用。


## EX2 实物电机与雷达数据

[EX2 实验记录](../Experiment/EX2/README.md) 包含受限 PWM 测试固件、启动脚本及输出日志。Jetson 经 USB 控制真实飞控完成 Gazebo 起降。MID-360 经 Jetson 以太网并行收发，点云约 10 Hz，雷达 IMU 约 173 Hz。正式运行等待雷达数据恢复再开始电机测试。

### 机载定位时基和远程调试

Jetson 的 lio、mission 在本机 ROS 发现范围内运行。默认使用 [EX3 连续时钟覆盖层](../Experiment/EX3/README.md)，MAVLink 里程计发送时间也使用固定纪元与单调时钟差。动态过滤实验仅在显式启用时参与配准。不得用时钟修复代替处理真实丢帧、动态遮挡或移动外参误差。

Jetson 的 NetworkManager 只自动连接指定手机热点，保留原配置手动选择。热点密码保存在设备受限配置中。USB 调试与机载雷达以太网独立。跨网调试使用[私网 SSH](../setup/remote/README.md)，飞控串口保持板端独占。

### EX5 单次制动试验

板端回归时将 verify_handoff.py、test_brake.py 与 brake.kmgr 放到隔离的配套安装副本内，在 ROS 环境中运行 verify_handoff.py。模拟 SA 提前 0.9 秒及启动时 SA 已高，检查主循环只向模拟接口发出允许的零速度预发送。

使用 [EX5 任务包](../Experiment/preEX/EX5/README.md) 的 ex5.sh check-install 验证，install 安装。使用脚本输出的临时目录中的 kamome 校验和发布配套 brake.kmgr。通用解释器不接受 brake_test()。只在发布时启动，服务重启或任务退出不会自动重跑。用开发机 `./kamome watch` 查看状态，核对制动悬停、原路返回、起点降落及最终上锁。日志记录实物触发来源、位置、高度、水平速度和目标，保留 .klog 回放。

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

### FAST-LIO2 高度融合候选

[台架参数](../config/nxtpx4-v2-lio-height.params) 用于 PX4 1.17。现有 MAVLink ODOMETRY 已传 FAST-LIO2 的垂直位置。`EKF2_EV_CTRL=3` 启用水平和垂直位置融合，`EKF2_HGT_REF=3` 选择外部视觉为高度参考，保留气压辅助。备份实机参数后，在拆桨台架应用并重启飞控。核对 ULog 的 `cs_ev_hgt`、高度创新及重置计数，用独立量测核对高度，再检查 LIO 中断与恢复时的高度连续性。融合后 PX4 高度与 LIO 共用观测，0.35 m 一致性检查无法检测两路共同漂移。候选参数尚待实机台架验证。

### Jetson 任务日志保留

用户级定时器每分钟检查项目 logs 目录及 Taskmgr 的 height、voltage、maps。按实际占用计算，超过 20 GB 时按文件修改时间从最早开始释放至少 5 GB，必要时多清以回到 20 GB 内。完整文件删除可能多于 5 GB。当前打开和两分钟内写过的文件跳过，硬链接只计一次。调试每轮开启联录并核验 READY，起飞前检查视频、雷达和 ULog 文件确实写入。
