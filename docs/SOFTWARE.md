# 软件部署与验证

新设备按 [环境复建手册](REBUILD.md) 安装开发机与 Jetson。

## MID-360 数据采集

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
- 本次验证覆盖网口收包和 ROS 话题发布。时间同步和机体外参仍待验证。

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

## K230 下视 USB 图像

- Jetson 的 `k230-camera.service` 开机启动，连接 K230 后通过 CanMV 协议在运行内存加载 `config/k230-camera/camera.py`。GC2093 采集模式为 1920×1080、60 FPS，传感器输出绑定到虚拟显示的视频层，由板端 JPEG 编码和 USB 传输，Jetson 收到约 30 FPS。K230 端无需运行本地屏幕预览、目标识别或融合。镜头朝下固定后，画面即为机体下方视角。设备暂离时接收端停止提供旧帧并自动重试。
- 台架观察到旧版直接对 YUV 帧调用 `compress_for_ide()` 时有紫绿偏色、重影和底部噪点。改用传感器到虚拟显示的视频层后，1080p 实拍画面恢复正常。1080p60 采集和 1280×960@90 采集的 USB 实收均约 30 FPS。JPEG 质量 95 的测试未输出有效帧，当前采用 85。[CanMV USB 图像说明](https://www.kendryte.com/k230_canmv/en/main/faq.html)
- Jetson 上的 OpenCV 可通过 `cv2.VideoCapture('http://127.0.0.1:8766/stream.mjpg', cv2.CAP_FFMPEG)` 读取 MJPEG，`/snapshot.jpg` 提供最新一帧。HTTP 仅绑定 Jetson 回环地址。电脑可通过既有 USB SSH 链路转发 `-L 8767:127.0.0.1:8766`，浏览器打开本机 8767 端口的 `/stream.mjpg`。
- 部署文件在 `config/k230-camera/`。将该目录放在 Jetson 的 `~/uav/config/`，运行 `bash setup/install-camera.sh` 按实际用户及检出路径安装 systemd 服务。用 `journalctl -u k230-camera.service` 查看接收状态。CanMV IDE 与接收服务共用串口，需切换到 IDE 时可先停止服务。[CanMV 图像接口](https://www.kendryte.com/k230_canmv/en/main/userguide/how_to_use_ide.html)

- 笔记本已验证 USB 枚举为 CanMV CDC ACM，稳定设备名含 `Kendryte_CanMV`。当前固件通过 CanMV 帧缓冲传图，Jetson 端从上述 MJPEG 地址读图。
- 2026-12-13 验证 K230 与 Jetson 直连。首次只读收到多条 `STREAM_FPS` 文本，板端报告约 28.2–28.3 FPS。随后 Jetson 发送 CanMV 查询并读回板型和协议版本响应。当前程序在预览探测中返回空帧缓冲，未取得图像，后续串口监听窗口也未再收到帧率文本。持续业务收包和 AprilTag 输出仍待用配套脚本验证。
- 板端可识别 AprilTag、颜色和其他目标。Yahboom 的 Jetson AprilTag 例程使用 USB 转 TTL，波特率 115200，发送像素边界框、标签 ID 和图像内旋转角。要用于米制相对定位，需用已知标签尺寸及实际采图分辨率下的内参标定，获取角点或经验证的相对位姿，再根据相机安装外参转换到机体坐标系。[Jetson 串口例程](https://www.yahboom.net/study/K230/15099/) · [AprilTag 板端例程](https://www.yahboom.net/study/K230/15018/)
- 若 Jetson 需要连续图像做算法，可测试厂商的 Wi-Fi RTSP 例程，实测帧率、端到端延迟和掉帧。板端 UART 结果、本机图像及 Jetson 取流仍待验证。[RTSP 例程](https://www.yahboom.net/study/K230/15065/)

## 原厂 N1 与 DJI Onboard SDK 参考

原厂 N1 保留时，可用 DJI OSDK 读取遥测并发送飞行控制指令，由 N1 执行闭环控制。DJI 的 M100 设置流程包括通过 Micro-USB 接入 DJI Assistant 2、启用 API Control、匹配串口波特率和核对固件对应的 SDK 版本。M100 遥测使用 Broadcast，其遥控器 F 档允许 SDK 控制。此路径为资料核对，尚未在项目实物上验证。[软件设置](https://developer.dji.com/onboard-sdk/documentation/development-workflow/environment-setup.html) · [固件版本对应表](https://developer.dji.com/onboard-sdk/documentation/appendix/versioning.html) · [遥测](https://developer.dji.com/onboard-sdk/documentation/guides/component-guide-telemetry.html) · [控制权](https://developer.dji.com/onboard-sdk/documentation/guides/component-guide-control-authority.html) · [飞控示例](https://developer.dji.com/onboard-sdk/documentation/sample-doc/flight-control.html)

## Jetson 与 PX4 的 USB MAVLink

笔记本连接 Jetson 的 USB-C 数据接口进行 SSH 调试。NxtPX4 V2 的 USB-C 接口经数据线接 Jetson 的 USB-A 主机口。Jetson 端通过 `/dev/serial/by-id/` 选择名称含 NxtPX4 的 CDC ACM 串口，同一接口也可能显示为 `/dev/ttyACM0`。现有 `dialout` 权限可直接访问。

已用板上的 pymavlink 验证 PX4 心跳、固件读回和参数读写。应用端通过这条 USB 接口交换 MAVLink 消息。项目统一使用 PCB 丝印 CH5–CH8、QGC Motor 1–4 和 DJI M1–M4 的对应顺序。微空 PX4 1.14.3 上，QGC 的逻辑 MAIN 编号与丝印有对应关系。实际接线、已写入的 `PWM_MAIN_FUNC5–8` 参数及逐路复测方法见 [硬件文档](HARDWARE.md#nxtpx4-v2-与-m100-的输出映射)。

### 笔记本直连时的 USB 识别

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

从项目根目录执行 `bash config/nxtpx4-v2-no-sd/build.sh` 可重建。镜像从 PX4 的 `build/hkust_nxt-dual_nosd/hkust_nxt-dual_nosd.px4` 获取。原厂 PX4 1.14.3 的整片 Flash 和独立参数备份保存在 [EX2 实验目录](../Experiment/EX2/README.md)。升级后核对并恢复了六项被新版本默认值替换的电机位置参数，第一次冷启动读回的 69 项 DJI 项目配置与基线一致。

刷写由 PX4 引导程序校验 CRC。在仅连接 USB 的条件下，断电 10 秒后冷启动两次，引导程序至 PX4 USB 枚举均约 6 秒。QGC 两次均收到 PX4 心跳，第二次由同一个进程自动重连。验收期间电调全程断开，未实测新固件的电调响应。此前原厂固件也有的 MTD 初始化报错仍会出现。

### 恢复 M100 PWM 配置

[QGC 参数基线](../config/nxtpx4-v2-m100-pwm.params) 适用于本项目实测的 NxtPX4 V2 和微空 PX4 1.14.3，包含电机几何、MAIN 功能及 400 Hz PWM 设置。导入前确认机架是 Generic Quadcopter X（`SYS_AUTOSTART=4001`）、`SYS_HITL=0`，并保持电调断开。

在 QGC 的 **车辆配置 → 参数 → 工具 → 从文件加载** 选择该文件，确认参数差异后应用。重启飞控，读回 [四路输出映射](HARDWARE.md#nxtpx4-v2-与-m100-的输出映射) 并逐路复测。更换固件或飞控时，先核对逻辑 MAIN 与物理针脚的映射。[QGC 参数操作说明](https://docs.qgroundcontrol.com/master/en/qgc-user-guide/setup_view/parameters.html)

## EX1 姿态同步与硬件在环

[EX1 实验说明](../Experiment/EX1/README.md) 记录笔记本、Jetson、飞控和雷达的台架分工、脚本入口及日志。实物姿态阶段将飞控四元数同步到 Gazebo，同时验证 Jetson 接收飞控遥测和 MID-360 点云。虚拟飞行阶段由真实飞控处理 Gazebo 的虚拟传感器并返回电机控制量。MID-360 实物点云作为并行通信验证，尚未加入虚拟飞行的状态估计或避障。

实机沿用 USB MAVLink 遥测和 Offboard 接口。实际飞行应基于真实传感器的有效位置估计，使用 PX4 输出到实物电调，并验证 Offboard 链路中断时的失效保护。[PX4 1.14 Offboard 文档](https://docs.px4.io/v1.14/en/flight_modes/offboard)

EX1 的虚拟传感器、Gazebo 电机桥接和自动测试航线只供台架使用。


## EX2 实物电机与雷达数据

[EX2 实验记录](../Experiment/EX2/README.md) 包含受限 PWM 测试固件、启动脚本及输出日志。Jetson 经 USB 控制真实飞控完成 Gazebo 起降。MID-360 经 Jetson 以太网并行收发，点云约 10 Hz，雷达 IMU 约 173 Hz。正式运行等待雷达数据恢复再开始电机测试。
