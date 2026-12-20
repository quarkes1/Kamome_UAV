# KAMOME 进度

[项目首页](README.md) · [验收边界](docs/SAFETY.md) · [当前待办](#doing)

# DONE

## 整机与台架

- **2026-12-20 实机自动起降通过。** PX4 高度和垂速主控，ToF 辅助。自动起飞、连续定高 3.02 秒、主动降落、落地上锁。定高时 PX4 相对高度 0.742–0.791 m，ToF 0.738–0.827 m。最低电压样本 21.758 V。见[验收日志](logs/261210/README.md)和[开发基线](missions/BASELINE.md)。
- 同日验证开机加载、SA/SD 地面交接及失败后的双次 SA 恢复。调试故障按阶段归档。新版已部署为 `flight`。软件默认仍为 `bench`。

- 2026-12-19 PX4 重启后 VL53L1X 自动出数，Jetson 重启后 RTC 保时、USB 自动校时和 Taskmgr 待命通过。已验证 CLI、Web、串口占用跳过和雷达采集启停，点云约 10 Hz、IMU 约 200 Hz。机头遮挡对照确认[雷达轴向](docs/HARDWARE.md#mid-360-与机体轴向)。样本与参数备份在 Jetson 本地 TRASH/health-20261219/。
- 2026-12-19 Jetson 整机收数通过。MID-360 点云约 10 Hz、IMU 200 Hz，K230 1080p 约 30 FPS，PX4 姿态、气压、16 路 RC 与电压有更新。临时启动 VL53L1X 后收到 35 条距离消息，随后停止驱动与雷达任务。

- 2026-12-18 平台架构、装配与复建文档审阅通过。确认底板 XT60 总输入、XT30 分支。

- 2026-12-18 确认平台化设计，Taskmgr 为唯一上层任务调度中心。完成机体分层装配，MID-360 已固定、未接线。开发机经 USB 网络查询 Taskmgr 待命，Jetson 连续读取飞控心跳并核对四路最小值，飞控上锁。
- 2026-12-18 完成拆桨单电机测试，M1、M2 最低观察起转为 1125 µs，M3、M4 为 1115 µs，详见 docs/HARDWARE.md。

- 2026-12-18 1150 µs 拆桨单路起转 12/12 通过，已更新 MAIN 5–8 最小值，飞控重启后核对 922 项，仅四项预期变化。

- 操作者另确认已手动检查上锁与运行时锁死。最初怠速不转记录见 `TRASH/throttle-review-20261218/`，起转测试见 `TRASH/motor-start-20261218/` 和 `TRASH/idle1150-20261218/`。

## 固件、服务与历史试验

- 2026-12-18 拆桨、电调接电，实机 SE 高约 2.025 秒后四路回到 1000 µs，锁定位 1。第一次 SA 仍锁定，第二次恢复输出。上锁后遥控断开约 15 秒，进入 Offboard，重连恢复 Altitude，全程不解锁。仅确认输出遥测，未确认电机旋转中制停。见 `TRASH/bench-rc-20261218/`。

- 2026-12-18 [地面联锁与空中迫降](docs/SOFTWARE.md#px4-地面解锁联锁与-se-急停) 已刷入 1013，校验通过，922 项中仅 NAV_RCL_ACT 从 2 改为 3。地面版本实测无 RC 帧时 Offboard 上锁，SD 切换 Altitude/Offboard 全程四路 1000 µs。最终版本重启 Altitude、上锁、四路 1000 µs。Gazebo 人工断外部指令仍可控，人工断遥控、Offboard 单断遥控、断控制流、断控制流和定位四种迫降均在确认落地 2.016 秒后锁定，并通过双次 SA 恢复。连续仿真曾出现估高偏差，改为独立试验。日志见 `TRASH/link-20261218/`。

- 2026-12-18 更新人工与自动落地逻辑并刷写，CRC 校验通过，922 项参数完全一致，重启为 Altitude、上锁，四路 1000 µs。Gazebo 人工档确认落地 4.480 秒后由 SA 上锁，正常 AUTO.LAND、断指令、同时断指令和定位分别于确认落地后 2.012、2.008、2.008 秒自动上锁。SE 急停回归通过。前版人工落地自动上锁记录已由此版本取代。实机未解锁，飞行待验收。见 `TRASH/landing-20261218/`。

- 2026-12-18 已将 [手动档地面保持与 SE 急停](docs/SOFTWARE.md#px4-地面解锁联锁与-se-急停) 刷入 1013 飞控，CRC 通过，921 项原参数逐字节一致，仅新增 COM_SE_LATCHED=0。重启为 Altitude、上锁、MAIN 5–8 均 1000 µs。Gazebo 验证未起飞 14 秒仍解锁、SE 短按无效、地面及空中长按触发 lockdown、SA 单次不足、SB 中断重计、两次恢复、落地后 2.008 秒上锁。备份和日志见 `TRASH/se-interlock-20261218/`。

- 2026-12-18 [Taskmgr 首版](docs/SOFTWARE.md#taskmgr) 已在 Jetson 部署，启用 systemd 用户服务和 linger。重启后约 14.4 秒进入待命，未续跑自检。USB 启动、Wi-Fi 查询与停止同一任务通过，Web 接口启停、重复启动拒绝、旧任务编号拒绝通过。未接雷达时驱动启动后 15 秒超时，进程组清理通过。板端时钟仍在 1970 年，日志使用开机后秒数。

- 2026-12-17 部署 LiPo 6S 5400 mAh 60C 保护固件，USB 刷写 CRC 通过，重启读回 6S、5400 mAh、22.2 V 持续 2 s 告警、21.6 V 持续 1 s 报临界并选择 Land。台架保持上锁，以稳压源依次验证约 22.06 V 低压告警和约 21.3 V 临界状态。Gazebo 触发低压告警、Land，触地后自动上锁。用户确认 RadioMaster 电压和稳压源一致。恢复供电设定后，飞控读回 23.37 V 且电池状态正常。本机已验证 MAVLink BATTERY_STATUS，Jetson 尚未接入复测。断开电调动力时曾有约 17 A 假读数，暂禁用电流换算，电流和容量估计待标定。日志见 `TRASH/lipo6s-protection-20261217/`。

- 2026-12-17 人工档已刷写并设为 Altitude，CH3 的 −70 至 +70 保持高度，超出区间后满杆目标为 0.5 m/s。Gazebo 在两边界的 4 秒样本内高度波动均为 0.017 m，满杆升降约为 0.49/0.51 m/s，落地后上锁。实机通过 USB 刷写校验、复位读回和 SD 低位 Altitude/上锁检查。气压高度为参考，ToF 不融合；Offboard 和失联 Land 参数未改。实际飞行尚未验收。日志见 `TRASH/manual-altitude-20261217/`。

- 2026-12-17 完成地面解锁联锁固件和 Gazebo 验证。开机 SA 已高、SB/SC 不许可、外部 MAVLink Arm 均未解锁；符合条件重新拨 SA 后解锁，地面 SA 降低或 SB/SC 拨高均上锁，空中解除许可未导致停桨。已编译 NxtPX4 V2 无卡版。用户授权后通过板号 1013 的 USB 引导程序刷写并校验成功，原 916 项参数保持一致，新增 `COM_RC_GND_ILK=1` 已保存和读回。实机 USB、16 路 ELRS、自稳及上锁状态已复查，未带动力试车。刷写日志和参数快照见 `TRASH/rc-ground-interlock-20261217/flash/`。x500 在约 4.9 m 处注入 Offboard 断连。只丢指令时进入 Land 并自动上锁；同时停止外部定位时先 Land，随后水平定位判无效后切到 Descend，仍触地并自动上锁。两次均保留仿真姿态及气压高度，实际 Jetson 和实机降落待验收。日志和 ULog 时序见 `TRASH/rc-ground-interlock-20261217/`。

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

## 接入排查记录

- 2026-12-17 飞控直连时姿态和高度有效，水平位置无效。见 `TRASH/jetson-flight-controller-review-20261217/`。
- 2026-12-17 VL53L1X 在 I²C4 手动加载后可读，约 0.5 m 偶发跳至 1.2 m。原始 MAVLink 中也存在高值，驱动轮换 15 个 ROI。见 `TRASH/tof-elrs-20261217/`。
- 2026-12-14 GPS1/UART1 的 Novalink ELRS 已验证 CRSF 16 通道、四轴校准和参数读回。见 `TRASH/elrs-gps1-20261214/`。
- 2026-12-12 USB 枚举故障排查后恢复无卡运行，原厂 909 项参数与备份一致。历史记录见 `TRASH/nxtpx4-usb-20261212/`。旧版进度和设计草稿留在本机 `TRASH/kamome-docs-20261218/`。

# DOING

- 用独立测量复核实际离地高度、落点误差和重复起降表现。
- 补测新控制器的 PX4/Gazebo 闭环。纯模型通过，最近一次 Gazebo 在 Offboard 交接阶段上锁。
- 核对带载电压、电流和供电压降。空中保护继续保留。

- 复核完全断电后的 RTC 保时、无开发机时的网络同步、Jetson 长时间 USB 通信及雷达精确外参。
- 断开电调动力，独立记录已解锁地面失联、急停跨重启锁定。空中迫降仅有仿真记录。实机控制前完成独立日志、水平定位、人工接管和失效验证。
- 核对整机供电、主回路载流与温升、实际 PWM 波形、带载电流和电压遥测。原厂电池方案仅作历史参考。
- 用覆盖视场的大靶板排查 ToF 跳值，验证电平、冷启动和供电时序。复核 K230 视场、标定与 AprilTag 输出。
- EX1 横移定高还需调校。EX3 待验证已知位移，EX4 待验证动态融合、接管和在环可视化。见[实验索引](Experiment/README.md)。

## 任务联调历史

- 2026-12-19 EX3 静态 155 帧，约 10.23 Hz，最大水平偏移 1.82 cm。EX4 仿真和双断流降落通过。实机仅将 EKF2_EV_CTRL 从 0 改为 1，重启后核对 922 项，静止融合有效。机架无法安全移动，已知位移待验。
- 2026-12-20 完全断电后 Jetson 时间回到 1970 年，已从开发机校时。动力隔离时首次固定高度交接出现 PX4 误报起飞、Offboard 失联、落地锁定。保留锁定。改用零速度预发送，禁止台架发送位置和降落命令。
- 2026-12-20 零速度交接在 Gazebo 连续 4 秒保持落地。调整高度权重后 0.8 m 示例保持 3 秒，峰值 0.771 m，水平最大偏移 0.021 m，落地上锁。另一次切断 LIO 与控制目标，进入保护并落地上锁。
- 2026-12-20 飞控与 Jetson 实机，拆桨、动力隔离。锁定后第一次 SA 保持上锁，第二次解锁。SD 切入 Offboard，落地状态持续为 1，ToF 16 cm。回人工后确认上锁，COM_SE_LATCHED=0。已发布 0.8 m / 3 s 示例。该轮仅测地面交接。
- 2026-12-20 首次发布后重启 Jetson，约 27.5 秒进入等待 SA。47.4 秒记录一次里程计间隔或跳变，停止放行，52.9 秒重新等待 SA。追加逐项诊断，独立采样 151 帧、10 Hz、最大间隔 108 ms，约 15 秒最大水平偏移 3.53 cm。85 秒限时台架检查记录 99 次等待 SA，未复现故障。限时结束时 ROS 重复 shutdown 报错，已改为 try_shutdown。
- 2026-12-20 第二次 Jetson 重启后第 23.6 秒等待 SA。第 156.85 秒首次 NTP 同步与雷达时间倒退同时出现，接收间隔 1.055 s，传感器间隔 0.102 s，位移 0.024 m。已部署独立时钟覆盖层，测试 2000 个时间戳及板端里程计转发。Taskmgr 实测点云 10 Hz、IMU 200 Hz、LIO 10 Hz，15 秒最大间隔 109 ms。未人为跳变实机时间。
- 同一实机雷达、人横穿、机架静止 90 秒各 900 帧。原始/过滤算法最大水平偏移 7.10/6.29 cm，终点偏移 4.90/4.98 cm。过滤版保留为实验。移动遮挡仿真有高度差超限、未离地超时各一次，后续一次完整降落锁定和一次断流迫降通过。该阶段仅完成仿真。
- 2026-12-20 Jetson 热点配置已持久保存，仅指定热点自动连接。双端 Tailscale 1.106.6 已授权，Jetson 系统服务和开发机用户服务启用。停用 USB 网络后经香港 DERP 验证 OpenSSH、同一启动标识、Taskmgr 状态与健康查询。恢复 USB，飞控已上锁。见[跨网 SSH](setup/remote/README.md)。
- 2026-12-20 Tailscale 安装包与签名索引归档到本机 TRASH/kmgr-20261220/ts，定位对照和故障日志暂留 temp/kmgr 供后续复核。
- 2026-12-20 Taskmgr 改为发布、服务启动和正常完成确认上锁后自动准备，保留每轮 SA、SD 联锁。主动停止及故障退出保持暂停。当轮使用 bench，重启后确认零速度模式和上锁输出。
- 2026-12-20 用户确认拆桨、动力物理隔离和开关复位后，Jetson 用户服务持久配置由 bench 切换至 flight。核对 --mission、0.8 m / 3 s 脚本、上锁及等待 SA。该轮仅核查静态待命。
- 2026-12-20 调试机 SSH 别名及 Taskmgr CLI 改为同网 Wi-Fi 优先，其次 USB、Tailscale。USB 保持接入时已从 SSH_CONNECTION 核实 Wi-Fi 直连，强制 USB 和 LAN 均通过，未重启机载服务。
