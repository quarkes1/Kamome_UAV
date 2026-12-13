# DONE

- 本机 PX4 SITL、Gazebo 和 QGroundControl 已完成基准起降仿真。
- 2026-11-26 完成 Orin Nano 板上软件环境搭建。Jetson Linux 39.2.2，CUDA 13.2 已通过 GPU 编译运行测试，OpenCV 4.8 和 TensorRT 11.4 可在项目环境中导入。已校正板上系统时间并写入 RTC。
- 在 Orin 的 `~/uav/.venv` 安装 `pymavlink 2.4.50`，可使用系统的 `pyserial 3.5`。将 `nvidia` 加入 `dialout`，已验证新会话可读写 `/dev/ttyTHS1` 和 `/dev/ttyTHS2`，MAVLink 2 `HEARTBEAT` 软件回环通过。
- 在 Orin 安装 ROS 2 Jazzy、colcon、Ninja 和 PCL 开发依赖。Livox SDK2 `v1.3.1` 与 Livox ROS Driver 2 `1.2.6` 已在 ARM64 上编译和安装。SDK 构建通过 `-include cstdint` 适配当前 GCC。驱动工作区为 `~/uav/ros_ws`，已验证 ROS 2 本地发布订阅、Livox `CustomMsg` 加载、驱动动态库依赖和 MID-360 启动文件解析。2026-11-29 通过 USB SSH 完成 MID-360 雷达台架联调。Jetson 雷达网口使用可自动激活的独立静态配置，实测收到约 10 Hz 的点云和约 200 Hz 的 IMU 数据。硬件和驱动部署记录见 `docs/`。本机已增加 `JetsonPreview.sh`，已验证实物 `CustomMsg` 到达 WebViewer 数据接口，以及测试 `PointCloud2` 的订阅。预览已改为纯黑底，只显示点云和细灰坐标轴。默认传输每帧全部有限坐标点，实物验证单帧 20064 点完整到达预览接口。
- 2026-11-30 验证 Jetson 与 NxtPX4 V2 的 USB MAVLink。PX4 1.14.3 保留四旋翼 X 机架和 400 Hz PWM，按微空勘误图设置逻辑电机功能，重启后读回一致。后经用户用万用表逐路确认，本板的 PCB 丝印 CH5–CH8 依次对应 MAIN 8、7、5、6。已按丝印 CH5–CH8 → DJI M1–M4 的统一接线写入四项电机功能。重启后比对 909 项参数，仅四项功能发生变化。随后同步飞控与 QGC 的 Motor 1–4 为 DJI M1–M4。第二次重启读回确认只有六项参数变动，每根物理输出对应的几何与旋向保持一致。用户用万用表复测确认 CH5–CH8 与 Motor 1–4 一一对应，滑块顶部约 2.52 V、底部约 1.32 V。已固化为 `config/nxtpx4-v2-m100-pwm.params`，两次变更记录分别归档至 `TRASH/px4-usb-20261130/pwm-standard/` 和 `TRASH/px4-usb-20261130/dji-motor-order/`。 2026-12-12 原厂 PX4 1.14.3 通过三次无 microSD、无 ST-LINK 的 USB 冷启动，每次约 5 秒出现运行态，QGC 收到三次心跳。第三次确认 QGC 不重开即可自动重连。日志归档于 `TRASH/nxtpx4-usb-20261212/cold-boot-retest/`。 随后刷入 PX4 1.17.0 无卡版。已确认 RAM dataman、USB MAVLink、69 项 DJI 配置断电后保持，以及两次无 ST-LINK 冷启动和 QGC 自动重连。可复现构建和镜像见 `config/nxtpx4-v2-no-sd/`，验收日志见 `TRASH/nxtpx4-usb-20261212/no-sd-firmware/`。
- 2026-11-30 完成 EX1 台架姿态同步和闭环虚拟飞行。实物姿态最大相对转角约 126.5°，Jetson 并行收到飞控 USB 遥测和约 10 Hz 的 MID-360 点云。Jetson 通过真实飞控完成 Gazebo x500 的起飞、航线跟踪、返回、降落和自动上锁。最大离地约 2.67 m，落点距起点约 0.11 m。已恢复原厂 PX4 1.14.3，完整 Flash 校验和 909 项参数读回比对均通过。DFU 临时文件分别归档至本机 `TRASH/ex1-20261130/temp/` 和 Jetson `TRASH/ex1-live/dfu/`。脚本和日志见 `Experiment/EX1/`。
- 在 Orin 进入项目环境时执行 `source ~/uav/ros_ws/install/setup.bash` 和 `source ~/uav/.venv/bin/activate`。
- 项目维护。AGENT.md 已补充主机与 Orin 分工、软件和实物验收以及清理规则。2026-11-26 将已结束阶段的 `team-environment/`、`scripts/`、`logs/`、空置的 `data/` 和 `project/`，以及旧版 Livox Viewer2、诊断输出和 Xtensa 下载包归档到 `TRASH/project-cleanup-20261126/`。AGENT.md 记录了直接使用 PX4 工程启动仿真的方式。本机与 Orin 的 `temp/` 已清空，`TRASH/` 和 `temp/` 均列入 Git 忽略规则。已复核团队资料、原始 ULog 校验值及 Orin 环境加载。

- 2026-12-04 完成 NxtPX4 V2、620D 电调和 DJI 3510 电机的空载通电台架验证。使用 22.8 V 直流稳压源供电，QGC 实测电机响应正常，四路映射正确。从机架上方俯视，M1、M3 逆时针，M2、M4 顺时针，与 QGC 示意图一致。稳压源输出电流在四电机均停止时为 0.123 A、单电机测试滑块满档时为 0.543 A、四电机测试滑块满档时为 1.819 A。稳压源额定最大输出为 10 A。电流读数仅适用于本次空载工况。 2026-12-13，用户确认无卡固件下的电机不转由飞控 PWM GND 与电调动力负极未共地引起，接地修正后电机测试通过。诊断日志见 `TRASH/nxtpx4-usb-20261212/motor-ground/`。

- 2026-12-04 完成 EX2 无桨实物电机 HIL。笔记本经 USB 连接 Jetson，PX4 控制 Gazebo 虚拟起降，最高离地 2.24 m。四个实物电机均转动并在上锁后停止，四路 PWM 遥测峰值为 1255 µs。MID-360 点云和 IMU 分别约 9.99 Hz 和 173.33 Hz。已恢复原厂 PX4 1.14.3，整片 Flash 和 909 项参数校验一致。脚本及日志见 `Experiment/EX2/`。本机构建临时文件归档至 `TRASH/ex2-20261204/temp/`，Jetson DFU 临时文件归档至 `TRASH/ex2-live/dfu/`。

- 2026-12-13 完成 Yahboom K230 下视图像链路。USB 直连 Jetson，OpenCV 接收本地 MJPEG，电脑通过 USB SSH 转发预览。首版 640×480 出现偏色和错行，改用 GC2093 到虚拟显示的视频层和板端 JPEG 编码后，实拍颜色与画面结构恢复正常。板端以 1920×1080、60 FPS 采集，Jetson 实收约 30 FPS。部署见 `config/k230-camera/`，日志见 `TRASH/k230-usb-20261213/`。

- 环境复建入口为 `setup/bootstrap.sh`，含开发机与 Jetson 两种安装模式。已固定源码版本、整理队内本地配置、保留实验构建与启动入口。见 [环境复建手册](docs/REBUILD.md)。

# DOING
- K230 机架下视安装、相机标定和 AprilTag 识别输出待验证。
- 2026-12-12 排查 NxtPX4 V2 直连笔记本时仅短暂枚举、QGC 无连接的问题。STM32 DFU 读回的整片 Flash 逐字节匹配 EX2 的原厂备份。从应用入口退出 DFU 后未枚举运行态。更换数据线并绕过扩展坞直连另一 USB 口后，仍只出现约五秒的引导程序。板上无 microSD 卡。现场观察到两个蓝灯以及红、绿灯亮，未记录闪烁节奏。待在 Jetson 上交叉验证运行态 USB，或从 TELEM1（57600 波特）读取 MAVLink 心跳。诊断日志归档于 `TRASH/nxtpx4-usb-20261212/`。 ST-LINK V2 可枚举，报告约 3.22 V，正常状态与 ROM DFU 状态都无法读取 SWD 芯片 ID。DFU 只读核对 RDP 为 `0xAA`，启动地址为 `0x08000000` 和 `0x1FF00000`。待核对 J11 排线的实际针脚导通。SWD 尝试记录见 `TRASH/nxtpx4-usb-20261212/swd/`。 CH340 因 BRLTTY 误占用而掉串口，临时停止该服务并重新绑定后恢复。J11（UART8）监听未收到数据。原厂备份表明 MAVLink 配在 TELEM1（UART2，57600 波特），等待核实 UART2 接线后复测。TTL 日志见 `TRASH/nxtpx4-usb-20261212/ttl/`。 已按用户选择重刷原厂 PX4 1.14.3 应用区。首次超时后完成写入，整片 Flash 与刷写前及原厂备份逐字节一致。退出 DFU 和断电 10 秒后接回原 USB 接口均仅短暂出现引导程序，运行态 USB 未恢复。日志见 `TRASH/nxtpx4-usb-20261212/reflash-original/`。 重接 ST-LINK 后在 ROM DFU 建立 SWD，复位后确认原厂应用已进入。反汇编和多次采样定位在 SDMMC1 命令等待循环，STA 保持 `0x00002000`，卡槽无法插入 microSD。重新插紧 Debug 排线并经 SWD 复位后，无卡状态已恢复 USB 和 MAVLink，原厂 1.14.3 及 909 项参数读回与基线一致。板上日志仍报缺卡与 dataman 启动失败。已通过三次普通冷启动复验。此前 SDMMC 长等待的底层成因和卡槽仍待查。当前台架已改用跳过此路径的无卡固件。日志见 `TRASH/nxtpx4-usb-20261212/swd/retry/`。

- 板上软件环境已完成自动验证，待用户验收。
- M100 电调近照已确认 DJI E SERIES 620D。已找到中心板侧四针参考定义，已查证约 3.3 V PWM 的原理图依据和原厂电池供电案例，待实测线端映射、PWM 电平与拆除 N1 后的供电和电量监测，兼容性见 `docs/HARDWARE.md`。
- EX1 的闭环虚拟飞行已验证。横移时的定高性能仍待调校。MID-360 已验证与飞控并行采集，点云接入导航闭环和实际在环话题的 WebViewer 预览仍待验证。
