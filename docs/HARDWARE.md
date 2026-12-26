# KAMOME 硬件连接与验证

[项目首页](../README.md) · [打印件](../3D/README.md) · [安全与联锁](SAFETY.md)

本机保留 DJI M100 的中心配电板、620D 电调和 3510 电机，由 NxtPX4 V2 控制。Jetson 通过 USB 与飞控和下视相机通信，通过以太网接收雷达数据。整机已完成[基础起降](../logs/261210/README.md)和[视觉任务实飞](../logs/261225/vision-flight/README.md)。

按装配顺序可先核对[供电](#机载供电与数据连接)和[电机映射](#nxtpx4-v2-与-m100-的输出映射)，再接[遥控](#expresslrs-接收机接线方案)、[测距](#下视-tof-测距模块)、[雷达](#livox-mid-360-与-jetson-orin-nano)与[相机](#yahboom-k230-下视视觉模块)。拆装前取下电池和桨叶，台架接线检查时保持电调动力隔离。

## 机载装配

| 位置 | 装配方式 |
|---|---|
| 上方 | 雷达转接板固定 MID-360，支柱留出 Jetson 散热和接线空间 |
| 顶板 | 自制打印件沿用中板布局。Jetson 由托板凹槽和扩展架固定，NxtPX4 V2 通过四个六角铜柱下挂。VL53L1X 复用其中两个孔位向下安装 |
| 中板 | 原厂扩展架基座承载电池。云台相机固定板与 L 型转接件固定下视 K230 |
| 底板 | 原厂中心配电板连接四组 DJI 620D 与 3510 |

## 机载供电与数据连接

```mermaid
flowchart LR
    B["6S LiPo"] -->|XT60| P["底板配电"]
    P --> E["620D × 4 → 3510 × 4"]
    P -->|XT30| U["Buck 19 V"]
    U --> J["Jetson Orin Nano"]
    P -->|XT30 · VBAT/G| F["NxtPX4 V2"]
    F -->|5 V 外设电源| S["ELRS / ToF"]
    F -->|PWM 与信号地| E
    J <-->|USB| F
    J <-->|USB| K["K230"]
    P -->|XT30| L["MID-360"]
    L -->|以太网| J
    D["调试机"] <-->|USB 或 Wi-Fi| J
```

- 底板只有 XT60 和 XT30 两种电源接口。电池通过 XT60 给整机供电，Jetson 降压模块、飞控 VBAT 和雷达均从 XT30 分支取电。各支路载流能力待核实。接电前核对实物标识、极性、线径、保护和稳压输出。整机峰值及温升待测。
- Jetson USB-A 分别连接飞控和相机的 USB-C，承担数据和供电。飞控 VUSB、VBAT 采用 OR-ing 供电，VBAT 同时用于测压。本机仅接 USB 时不能依靠飞控外设 5 V 供电。ELRS 走 UART1，测距走 I²C4，具体电平见下文。
- 原厂电调使用 2.54 mm 四位线束，MX 表示对应电机的 PWM 输入。核对端子方向和共地后再连接，详见下方映射。雷达一分多线束的供电端和网口均已接入。

## 6S 动力电池及电压检测

当前动力电池规格为 LiPo 6S、5400 mAh、60C，按普通 4.20 V/cell LiPo 配置，满电总压 25.2 V。飞控 ADC 测得的是组端总压。电池均衡端可作为单节电压核对手段。台架验证用可调稳压源供电，电调动力断开。当前电流输入在断开动力后曾显示约 17 A，暂将电流换算系数置零，避免将未校准读数用于库仑计量。零值仅代表当前未使用该电流通道。电压分压比仍沿用原校验值，待复核多点误差。[PX4 电池估算手册](https://docs.px4.io/v1.17/en/config/battery)

## DJI M100 原厂电调输入接口

机臂上的三根粗线是电调到电机的三相输出，红黄黑细线可能属于 LED。接飞控时找中心板上的四位电调插座，按白色丝印圆点标识的端点起数。线端插头要按原插合方向或断电通断测量确认，不凭线色判断。

| 从白点起数 | 标注 | 本机处理 |
|---|---|---|
| 1 | PWM | 接对应电机的飞控 PWM 输出 |
| 2 | GND | 与飞控 PWM GND 共地，电机动力回流走原电源线 |
| 3、4 | RS-485 B、A | 分别绝缘悬空，不接 TTL UART、CAN 或电源 |

[中心板标注图](https://hz-rm-bbs-web-prod.oss-cn-hangzhou.aliyuncs.com/attachment/pre/v1/201710/26/114059jmmzhsm64l24dadu.png)给出四针顺序，[CMU 线束图](https://mrsdprojects.ri.cmu.edu/2025teamb/wp-content/uploads/sites/84/2025/05/Wiring-Diagram-718x1024.jpg)独立标出前两针。后两针可能用于原厂维护通信，报文与遥测字段没有在本机验证。

实物铭牌为 DJI E SERIES 620D，标注 6S、20 A、26 V。[DJI M100 手册](https://download.dji-innovations.com/downloads/dev/Matrice/en/M100_User_Manual_v1.4_en.pdf)说明动力组件和 LED 接口，没有给出 620D 的外接 PWM 电平门限。下方记录区分已测通道响应和仍需示波器核实的波形。

## NxtPX4 V2 与 M100 的输出映射

项目统一使用 DJI M100 机臂编号。飞控 PCB 丝印 CH5–CH8 依次接 DJI M1–M4，飞控的 Motor 1–4 与 DJI M1–M4 同号。按机头向前，从右前开始逆时针数为 1、2、3、4。QGroundControl 的 MAIN 仍按本板实测的逻辑输出号识别。

| PCB 丝印 | DJI 机臂 | 实测逻辑输出 | QGC Function | 已写入的参数 |
|---|---|---|---|---|
| CH5 | M1，右前，逆时针 | MAIN 8 | Motor 1 | PWM_MAIN_FUNC8 = 101 |
| CH6 | M2，左前，顺时针 | MAIN 7 | Motor 2 | PWM_MAIN_FUNC7 = 102 |
| CH7 | M3，左后，逆时针 | MAIN 5 | Motor 3 | PWM_MAIN_FUNC5 = 103 |
| CH8 | M4，右后，顺时针 | MAIN 6 | Motor 4 | PWM_MAIN_FUNC6 = 104 |

已通过的配置固化在 [QGC 参数基线](../config/nxtpx4-v2-m100-pwm.params)。适用版本和导入步骤见 [软件文档](SOFTWARE.md#恢复-m100-pwm-配置)。

没有示波器时，可以在电调断开且飞控由 USB 供电的情况下，用万用表直流电压档筛查映射。黑表笔接 PWM 插座 GND，红表笔接单根信号线，逐个改变 QGroundControl 电机测试滑块，记录哪个针脚的读数随同一滑块重复变化。支持占空比测量的表可以直接观察占空比变化。频率档可辅助确认约 400 Hz。直流读数用于辨认通道，PWM 高电平和波形仍需用合适的仪器实测。

### 为什么按实测编号接线

微空 PX4 1.14.3 的原机 Flash 表明逻辑 MAIN 5–8 依次对应 PB10、PB11、PB0、PB1。用户在 QGroundControl 按 Motor 1–4 逐路测试，万用表实测依次为丝印 CH6、CH8、CH5、CH7。结合测试时 MAIN 5–8 的功能依次为 Motor 4、Motor 2、Motor 1、Motor 3，确认本板从 GND 数过去的逻辑顺序是 MAIN 8、7、5、6，与公开 PCB 一致。微空的勘误图给出 7、8、6、5，项目早期参数曾按该图设置。[微空勘误图](https://micoair.com/api/media/file/docs/2026/11/qq-2026-11-16-18-26-46-15cc470d16.webp) · [NxtDual PCB](https://github.com/Peize-Liu/Nxt-FC-Hardware/blob/NxtDual/NxtFC-DUAL/NxtPX4.kicad_pcb) · [PX4 PR #26667](https://github.com/PX4/PX4-Autopilot/pull/26667/files)

2026-11-30 配对交换了 PX4 Motor 2 和 Motor 3 的几何记录与输出功能。相对于先前的 PX4 默认编号，重启后的 909 项参数只变动了四项几何参数和两项输出功能。按物理针脚比对，各电机位置、推力轴和旋向系数均一致。Generic Quadcopter X 和 400 Hz PWM 保持原配置。保持电调断开时，用户用万用表复测通过。QGC Motor 1、2、3、4 的滑块依次作用于 PCB 丝印 CH5、CH6、CH7、CH8。对应信号线对 GND 的直流档读数在滑块顶部约 2.52 V、底部约 1.32 V。该读数用于确认通道响应。PWM 高电平峰值仍待实测。升级到含板级编号修正的固件后，需逐针复核映射。[PX4 执行器几何](https://docs.px4.io/v1.14/en/config/actuators#motor-geometry) · [PX4 M100 改装案例](https://docs.px4.io/v1.12/en/frames_multicopter/matrice100#autopilot-outputs)

### 空载通电实测

2026-12-04 使用 22.8 V 直流稳压源供电，通过 QGC 确认原厂 620D 可驱动 DJI 3510 电机，四路电机映射正确。从机架上方俯视，M1（右前）和 M3（左后）逆时针，M2（左前）和 M4（右后）顺时针，实测与 QGC 示意图一致。以下为稳压源输出侧读数。

| 测试状态 | 电流 |
|---|---:|
| 四个电机均停止 | 0.123 A |
| 单电机测试滑块满档，空载 | 0.543 A |
| 四电机测试滑块满档，空载 | 1.819 A |

稳压源额定最大输出 10 A。这组数据记录本次空载台架工况，带桨负载和整机峰值电流仍待测量。

无 microSD 的 PX4 1.17.0 版本沿用 `hkust_nxt-dual` 的 PWM 定时器和 GPIO 顺序。第一次断电重启后，已读回 MAIN 5→103、6→104、7→102、8→101 及 DJI 电机位置、转向配置，保持 CH5–CH8 对应 DJI M1–M4 的接线标准。

随后排查用户报告的无卡固件电机不转。QGC 中四个电机的 552 条 `ACTUATOR_TEST` 请求均获飞控接受，MAIN 5–8 的 `SERVO_OUTPUT_RAW` 遥测从停转的 1000 µs 随测试变化，四路均在日志中达到 1900 µs。现场确认飞控引出的 PWM GND 没有与 620D 电调动力负极共地。接线时应让飞控 PWM GND 和电调 PWM 输入共用地参考，电机动力回流走原有电源线。2026-12-13 用户确认共地修正后电机测试通过。

### 逐路起转门限

固定机架，飞控保持上锁，每次单路测试约 1.5 秒。现场目视判断转动，每次结束四路遥测均回到 1000 µs。M3 首次 1125 µs 未看清，采用复测结果。

| 电机 | 未起转 | 本轮最低持续起转 |
|---|---|---|
| M1 右前、M2 左前 | 1120 µs 抖动 | 1125 µs |
| M3 左后、M4 右后 | 1110 µs 不动 | 1115 µs |

此前解锁怠速 1100–1102 µs 低于四路实测起转区间。四路各自在 1125 µs 均有成功记录，未验证反复冷启动或带载可靠性。这一轮只测门限，参数更新依据见下一节的复测记录。

### 1150 µs 重复起转与配置更新

2026-12-18 四台电机分别从静止测试 3 次，每次约 1.5 秒。现场确认 12 次均顺利起转并停稳，遥测每次峰值 1150 µs，结束四路均为 1000 µs。断开电调动力后将 PWM_MAIN_MIN5 至 PWM_MAIN_MIN8 从 1100 改为 1150 µs，同步项目参数文件。重启读回 922 项，仅上述四项变化，上锁输出 1000 µs，最大值 1900 µs。最小值影响整个解锁输出范围。后续拆桨验收已确认四机同时怠速转动，完整起降见[实飞日志](../logs/261210/README.md)。最大输出及带载电流仍待量测。原始日志及参数快照存于本机 `TRASH/idle1150-20261218/`。

## ExpressLRS 接收机接线方案

项目无需 GPS，确定使用 NxtPX4 V2 的 `SelGPS1 / Uart1` 六针口连接 Novalink ELRS 接收机。按当时实物照片的方向，飞控插座从上往下是 `SDA`、`SCL`、`Rx`、`Tx`、`5V`、`G`。单接 ELRS 时将 `SDA` 与 `SCL` 分别留空并绝缘。整机使用这两针连接下视测距模块。飞控 `Rx` 接接收机 `TX`，飞控 `Tx` 接接收机 `RX`，`5V` 和 `GND` 分别对应相接。使用 JST SH 1.0 mm 六针线，按飞控丝印核对端子方向。Jetson 继续通过 USB 连接飞控。

上电前接好接收机天线，保持电调动力断开。公开 PCB 上，GPS1（J3）的 2 脚接 `System_5V`，USB VBUS 经 D5 向 `System_4V5` 供电，`System_5V` 则经 D7 同向接入 `System_4V5`。按该电路，单接 USB 不会给 J3 的外设 5 V 反向供电。2026-12-14 用户观察到 USB 供电时接收机不亮灯，改用飞控正常电源后接收机亮灯，焊盘电压尚未用万用表实测。PX4 参数见[软件文档](SOFTWARE.md#elrs-接收机与手动接管)。[微空飞控接口说明](https://micoair.com/en/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual#interfaces-and-power) · [公开 PCB](https://github.com/Peize-Liu/Nxt-FC-Hardware/blob/NxtDual/NxtFC-DUAL/NxtPX4.kicad_pcb)

### SE 急停输入核对

2026-12-18 拆桨并断开电调动力，QGC 记录到 SE（CH9）松开约 999 µs、按下约 2000 µs。一次长按的飞控时间戳从 902612 ms 到 907365 ms。对应 `RC9_MIN/TRIM/MAX=1000/1500/2000`、`RC9_REV=1`。更换遥控模型、调整通道反向或重新校准后须在无动力状态重新核对极性。SE 是遥控链路上的软件急停，不能代替电调动力断电开关。详见 [SE 急停和恢复条件](SOFTWARE.md#px4-地面解锁联锁与-se-急停)。

2026-12-18 拆桨带电台架中，飞控曾持续解锁约 139 秒，MAIN 5–8 的遥测稳定在 1102/1102/1100/1100 µs，现场报告电机不转。该次没有触发未起飞自动上锁。重新解锁后，CH9 高位首帧至四路回到 1000 µs 的采样间隔为 2.025 秒。松开后仍锁定，第一次 SA 上升沿无输出变化，第二次解除锁定。之后在上锁状态断遥控，RC 帧间隔约 15 秒，进入 Offboard 后重连恢复 Altitude，全程保持四路 1000 µs。遥测不代表引脚实测波形或电机转速，单路起转结果见[逐路测试](#逐路起转门限)，操作者另确认运行时锁死。

## 下视 ToF 测距模块

VL53L1X 通过 GPS1/J3 的 I²C4 接飞控。JST SH 1.0 mm 六针线分支后，ELRS 继续使用 UART1 和原供电，测距模块的 SDA、SCL 接飞控同名脚，两者共地。XSHUT 和 GPIO1 已上拉到 VDD，可以留空。模块垂直朝下，避开起落架、机架和相机的遮挡。

**已测接法。** 模块接口侧 SDA/SCL 各经 10 kΩ 上拉到 VIN，芯片侧上拉到板载稳压后的 VDD，中间由 MOSFET 转换。手册标注 VIN 3.3–5 V。台架 VIN 为 5 V 时，两根信号线空闲约 4.47 V。飞控正常外部供电、电调断电时，直连已验证冷启动手动加载和[重启自动出数](SOFTWARE.md#下视测距接入)。长期运行和不同上电顺序仍待测。

**电平复核。** [微空手册](https://micoair.com/zh/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual)将 SCL/SDA 对应到 PD12/PD13，ST 数据表把两脚列为 FT_fh，耐压取决于工作条件。独立 3.3 V 给模块 VIN 供电是候选方案，GPS1 的 5 V 仍供 ELRS。因 U1 型号未标明，先以限流电源单独检查 VDD 和总线空闲电平，再决定接法。增加其他 I²C 设备时按整条总线各器件的耐压选择上拉电压或电平转换。

## Livox MID-360 与 Jetson Orin Nano

- 接线方案为 MID-360 通过网线直连 Jetson 的有线以太网口。Jetson 的 USB-C 数据口仍用于笔记本 SSH 调试。
- Jetson 的雷达网口使用独立的静态 IPv4 网络配置。主机地址与雷达地址处于同一子网，雷达网口不提供默认路由。实际地址保存在板上的 NetworkManager 连接和本地驱动配置中。
- 2026-11-29 台架检查确认以太网链路为 100 Mb/s 全双工。激活雷达网口配置后，Jetson 可访问雷达，同时 USB SSH 连接可用。

### MID-360 与机体轴向

2026 年 12 月 19 日，在驱动外参全零、机架静止的条件下，分别采集机头前放书和移走书后的点云，各 22 帧。雷达坐标中以 x = −73 mm 为中心，沿 x 取 ±11 mm，限制 |y|、|z| 均小于 150 mm，近点从 21,923 降为 0。x < −0.30 m 且 |y| < −x 的远点从 0 恢复至 47,229。雷达静止 IMU 加速度均值约 (0.023, 0.001, 0.997) g。确认机头约沿雷达 −X，向上约为 +Z。

| 机体方向 | 雷达坐标 |
|---|---|
| 前 / 后 | −X / +X |
| 左 / 右 | −Y / +Y |
| 上 / 下 | +Z / −Z |

仅作名义轴向换算。雷达向量 (x, y, z) 转为 ROS 机体 FLU 是 (−x, −y, z)，转为 PX4 机体 FRD 是 (−x, y, −z)。书面法向与负 X 的水平偏差约 0.7°，包含放书误差，不能作为精确安装偏航。驱动仍输出原始坐标，未应用任何旋转。后续测量杆臂及安装角，避免同时在驱动和 TF 中重复补偿。

## EX5 雷达安装与近地观测

2026 年 12 月 22 日现场反馈 MID-360 水平居中，落地时光心离地约 0.30 m。光心相对机体中心的垂直偏移未量。以重力方向约束的静止地面拟合只能估计光心到地面距离。ToF 安装位置不同，不能直接互换。急停当次抽样日志中前移末段缺少近场点，需拆桨验证低矮物体和正下方可见范围。

候选版部署后，PX4 只读采样显示 landed=1、armed=False。独立 LIO 模式下用雷达 IMU 均值估计重力方向，订阅 60 帧原始点云，地面标定成功 0 帧。相对光心下方 0.30 ± 0.05 m 高度带在水平半径 0.8 m 内每帧均为 0 点。按名义高度检查 60 帧均报下方地面覆盖不足。此为静态观测，未发布航线，未验证飞行保护。原始检查输出在本机 `logs/261222/EX5-stool/ground-check.log`。

随后操作者确认急停后已完成机体检查和清场，实测雷达光心与 ToF 测距面高度差 10 cm。任务状态 ToF 为 16 cm。远处地面向机体正下方外推的高度中位数为 29.6 cm，与上述两项之和相差 3.6 cm。需在同一平地核对两个测距基准各自的离地高度、ToF 静态偏差及地面平整度，不能以拟合结果倒推并修改安装差。

遥控器重新开机后已恢复 RC_CHANNELS，部署前确认落地上锁，油门、SA、SD 为 1004、999、999。新版只读验证中 ToF 在约 16 cm，雷达候选地面集中于机头前方，不能据此确定 ToF 绝对误差或修改安装差。待拆桨在可见平整地面更多的场地复核，保持雷达和机体相对安装角不变。

## Yahboom K230 下视视觉模块

中板 L 型支架固定下视相机，Jetson 通过 USB 取原始图像。识别前将画面旋转 180°，使画面上方对应机头。[取流与方向换算](SOFTWARE.md#k230-下视-usb-图像)

- 2026-12-13 通过笔记本 USB 读到 `1209:abd1`，设备描述符为 `Kendryte CanMV`，与 CanMV K230 的调试接口一致。USB 标识由 CanMV 平台共用，Yahboom 载板和带屏版本仍需按实物丝印确认。[CanMV USB 识别说明](https://www.kendryte.com/k230_canmv/en/main/userguide/how_to_use_ide.html)
- 同日将 K230 的 USB-C 直接接 Jetson 的 USB-A。Jetson 可通过 `cdc_acm` 读写该设备，CanMV 握手返回 `CanMV K230 YAHBOOM - 1G`。GC2093 工作在 1920×1080、60 FPS 采集模式，USB 彩色图像交付约 30 FPS。现已安装于中板，整机视场待核对。[GC2093 传感器模式](https://www.kendryte.com/k230_canmv/en/main/api/mpp/k230_canmv_sensor_module_api_manual.html)
- Yahboom 该系列配 GC2093 两百万像素相机、K230 和 1 GB RAM。厂商给出的 AI 例程工作电流约为无屏版 0.6 A、带屏版 0.8 A，供电为 5 V。机载安装后的供电余量、视野和抗振表现待测。[Yahboom 产品资料](https://github.com/YahboomTechnology/K230-Vision-Module) · [供电说明](https://www.yahboom.net/study/K230/15198/)
- 下视识别结果可走板上的 PH2.0 四针 UART。台架方案为 K230 从 Type-C 单独取 5 V，USB 转 TTL 插 Jetson USB-A，K230 的 TXD（IO9）接转接器 RXD，两端 GND 共地。仅收识别结果时，转接器 TXD 留空，K230 的 5 V 和转接器 VCC 也留空。若需要双向通信，核对两端逻辑电平后再将转接器 TXD 接 K230 的 RXD（IO10）。按板上丝印核对针脚，接线待实测。[厂商接线图](https://www.yahboom.net/study/K230/15099/#2-experimental-wiring) · [串口线束规格](https://www.yahboom.net/study/K230/14981/)

### 从纸面估算像素比例

2026 年 12 月 23 日，先固定相机，再分别拍摄封面和横线纸。各位置取 5 帧，比较同一平面垫高 40 mm 前后的尺寸。若放大倍数为 s，原平面到镜头的估计距离为 `40s/(s−1)` mm。镜头到纸面和镜头到地面的距离相差纸面离地高度。

| 测量 | 观测与推算 |
|---|---|
| [封面](../logs/261223/k230/aligned-raw.jpg)与[垫高后](../logs/261223/k230/raised-40mm.jpg) | 大区域 ECC 仿射配准放大约 1.505 倍，估算距离 119 mm。中央色块宽度由 738 增至 1095 px，估算 123 mm |
| [7 mm 横线](../logs/261223/k230/ruled-7mm.jpg) | 练习本实测约 149 × 190 mm。取 x=720…1200 的中央 10 条线，消除约 3.07° 转角，行距 61.82 px，约 0.1132 mm/px |
| [同页垫高](../logs/261223/k230/ruled-7mm-up40.jpg) | 稳定后取同一横向范围、y=200…880，行距 88.52 px。原纸面约 132.6 mm，垫高后 92.6 mm，估算 fy≈1171 px |
| [纸页旋转 90°](../logs/261223/k230/ruled-vertical.jpg) | 放回基准面，在 y=300…780 每 40 px 取条带，水平 7 mm 对应 61.50 px，约 0.1138 mm/px。按 132.6 mm 估算 fx≈1165 px |

操作者尺测约 13 cm。中央 9 格标称 63 mm，在 y=220、540、860 处分别估为 64.4、63.2、62.3 mm。纸面弯曲、镜头畸变与倾斜尚未分离，这些结果只能作为当前安装下的近似值。

### 用方框检查位移

在机头朝上的图像中拟合手绘 40 mm 方框的四条边，以对角线交点作为中心。每行均取 5 帧平均，位移与上一行比较。基准边线约逆时针 0.65°，角度有 90° 歧义。按边长反推距离约 131.6 mm。

| 摆放顺序 | 图像中心点 (u, v) / px | 相对画面中心的估算位置 | 与上次相比 |
|---|---|---|---|
| [基准](../logs/261223/k230/square40.jpg) | (988.7, 306.2) | 前 26.42 mm、右 3.32 mm | 初始位置 |
| [标称右移 30 mm](../logs/261223/k230/square40-right.jpg) | (1222.0, 307.4) | 前 26.28 mm、右 29.88 mm | 右移 26.56 mm，顺时针 1.84° |
| [标称后移 35 mm](../logs/261223/k230/square40-back.jpg) | (1206.5, 617.5) | 后 8.83 mm、右 28.11 mm | 后移 35.11 mm、左移 1.77 mm，逆时针 0.30° |
| [标称左移 30 mm](../logs/261223/k230/square40-left.jpg) | (955.46, 611.28) | 后 8.13 mm、左 0.46 mm | 左移 28.57 mm、前移 0.70 mm，逆时针 0.29° |

两次横向估算都小于标称位移。由于实际移动量未经独立量测，暂时无法区分摆放误差与成像误差。

### 双框偏移初测

为估算相机相对机体的偏移，每次重新对准机体中心，按双框中心距 100 mm、纸面距离 132.6 mm、机头朝上计算。每组 5 帧先平均，再对 5 组等权统计。设 B 相对图像中心的前、右距离为 F、R，方框顺时针角为 θ，等效偏移为 (100 cos θ − F, 100 sin θ − R) mm。[逐帧记录](../logs/261223/k230/dual-offsets.log) 中 offset 两列为前、右，按组顺序排列。

| 原始帧 | 前向 mm | 右向 mm |
|---|---:|---:|
| [第 1 组](../logs/261223/k230/dual01.jpg) | 70.55 | −1.90 |
| [第 2 组](../logs/261223/k230/dual02.jpg) | 75.94 | 1.46 |
| [第 3 组](../logs/261223/k230/dual03.jpg) | 82.24 | 9.42 |
| [第 4 组](../logs/261223/k230/dual04.jpg) | 94.69 | 7.07 |
| [第 5 组](../logs/261223/k230/dual05.jpg) | 80.35 | −4.18 |
| 均值 | 80.76 | 2.37 |
| 样本标准差 | 9.00 | 5.78 |
| 偏离均值最大绝对值 | 13.93 | 7.04 |

台架测量没有分离对准误差、镜头倾角和安装平移。[T 形识别器](../Experiment/landmark/search/marker.py)和[二维码识别器](../Experiment/landmark/search/qr_marker.py)采用四舍五入后的前 80.8 mm、右 2.4 mm 作为图像投影初值，并在半分辨率下按 `584 / (h + 0.1326)` 估算每米像素数，h 为任务相对高度（米）。这些近似值仍需用独立的机体中心投影和不同高度的实测结果校验。

## NxtPX4 V2 的 SWD 调试接口

公开 PCB 的背面 J11 Debug 为六针接口。1 脚是 GND，5 脚 `SCLK` 接 STM32 的 PA14（SWCLK），6 脚 `SWDIO` 接 PA13。2 脚接板上 5 V，3、4 脚分别接 UART8 TX、RX。飞控通过自己的 USB 供电时，J11 的 2 脚留空。[公开 PCB](https://github.com/Peize-Liu/Nxt-FC-Hardware/blob/NxtDual/NxtFC-DUAL/NxtPX4.kicad_pcb) · [微空飞控手册](https://micoair.com/zh/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual)

## EX1 台架连接

飞控仅通过 USB 数据线由 Jetson 供电和通信。实验已确认断开飞控与电调之间的信号线，电调和电机断电。MID-360 通过独立供电和以太网连接 Jetson，笔记本经 Jetson 的 USB 网络访问飞控与雷达。实物动力的后续测试见上方空载通电记录。参见 [EX1 实验记录](../Experiment/EX1/README.md)。


## EX2 无桨实物电机 HIL

2026-12-04 在机架固定、螺旋桨已移除的台架上，飞控通过 USB 接 Jetson。电调和 MID-360 共用电源，先由飞控输出四路 1000 µs，再给共用电源上电。现场确认 PX4 通过丝印 CH5–CH8 驱动的四个实物电机均转动，并在仿真落地上锁后全部停下。飞控读回四路峰值均为 1255 µs。见 [EX2 实验记录](../Experiment/EX2/README.md)。

## 原厂 N1 与智能电池资料

以下资料用于辨认旧线束和恢复原厂配置。当前整机使用 NxtPX4 V2、独立 ELRS 接收机及普通 6S LiPo。

### DJI M100 对外接口

- 保留 N1 时，机载计算机经 M100 的 OSDK UART 使用 DJI Open Protocol 与 N1 通信。DJI 文档标明电平为 3.3 V TTL，并有 M100 六针插头图和 Linux 主机的 USB 转 TTL 接线图。[DJI OSDK 硬件接线指南](https://developer.dji.com/onboard-sdk/documentation/development-workflow/hardware-setup.html)
- 中心架的 GPS CAN、CAN1 与 UART 扩展口由 DJI 按外设用途说明。本机供电分配见上方装配记录。OSDK 的针脚图只用于其注明的 UART 接口，620D 另按[电调引脚表](#dji-m100-原厂电调输入接口)核对。[DJI M100 支持页](https://www.dji.com/matrice100)

### 更换 N1 时的机臂天线

- M100 中文用户手册《安装机臂》将机臂上的电机三相线、LED 线和天线线分别列出。四根机臂天线线接在 N1 背面的天线端口，服务于原厂无线链路，与 620D 的 PWM 输入及电机动力连接无关。手册图给出的 N1 天线接口排列为 M2、M4、M3、M1，按图中视角读取。
- NxtPX4 V2 替代 N1 的方案中，原厂天线可以留在机臂上并固定线端，以便恢复原厂配置。原厂遥控、Lightbridge 图传和 N1 的 OSDK 链路随 N1 移除而停用。替换方案需单独验收遥控接收机、飞控供电与电调信号。保留 N1 做原厂基线测试时，按原编号恢复天线连接。[DJI M100 支持页](https://www.dji.com/support/product/matrice100) · [PX4 M100 改装案例](https://docs.px4.io/v1.12/en/frames_multicopter/matrice100)

- 拆换时先关机、取下电池及螺旋桨，记录 N1 线束两端的位置与编号。若需打开中心架，参考 M100 手册印刷第 5–6 页。天线端口及约束扎带见印刷第 8 页。从已确认的接头外壳断开天线和其他线束，按实物辨认 N1 的安装固定点再整件取出。手册未标明 N1 模块安装螺丝和天线接头型号，遇到遮挡或阻力时需先检查底面与接头细节。[CMU 线束资料](https://mrsdprojects.ri.cmu.edu/2025teamb/documents/drawings-schematics-and-datasheets/)

### PWM 电平与原厂电池供电核对

- 微空的 NxtPX4 V2 手册将 M1–M4 映射为 STM32H743 的 TIM1_CH1–4。微空引用的 Nxt-Dual 开源板文件显示，这四条网络直接连到 ESC 插座，MCU 的 VDD 为 Core_3V3，据此判断参考设计的 PWM 高电平约为 3.3 V。[微空手册](https://micoair.com/en/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual#pwm-outputs) · [开源 PCB 文件](https://github.com/Peize-Liu/Nxt-FC-Hardware/blob/NxtDual/NxtFC-DUAL/NxtPX4.kicad_pcb)
- PX4 的 M100 改装使用 Pixhawk 1 的 MAIN 输出控制 M100 原厂动力。Pixhawk 1 的 FMUv2 参考原理图 PDF 第 11 页显示，MAIN 输出缓冲器 U902 的两侧电源均接 IO 3.3 V。该案例支持 3.3 V PWM 可用的判断。620D 厂商输入门限未找到，本项目已验证实物电调可响应当前 PWM 配置，PWM 高电平峰值仍待测量。[PX4 M100 改装](https://docs.px4.io/v1.12/en/frames_multicopter/matrice100#autopilot-outputs) · [Pixhawk 1 参考原理图](https://raw.githubusercontent.com/PX4/Hardware/master/FMUv2/PX4FMUv2.4.5.pdf#page=11)
- DJI 手册第 23–24 页分别说明电池通信与电池本体按钮开关。CMU 的 M100/Pixhawk 4 改装记录把原厂 DJI 电池作为供电来源，并报告原厂电池电量无法由 Pixhawk 4 正确直接读取，采用电源模块解决监测问题。若恢复原厂电池方案，需实测移除 N1 后主电池口的持续输出，再单独验证 PX4 电压、电流监测与低电量保护。原厂电池原生遥测是否可用尚未验证。[CMU 电源设计](https://mrsdprojects.ri.cmu.edu/2025teamb/documents/pcb-design/) · [CMU 电池监测实测](https://mrsdprojects.ri.cmu.edu/2025teamb/wp-content/uploads/sites/84/2025/04/TeamB_yuejung_ILR03.pdf)
