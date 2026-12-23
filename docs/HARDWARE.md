# KAMOME 硬件连接与验证

[项目首页](../README.md) · [打印件](../3D/README.md) · [安全与联锁](SAFETY.md)

## 机载装配

**MID-360 已接线，整机点云与 IMU 数据已验证。** Jetson 与 NxtPX4 V2 已通过 USB 双向通信检查。该装配已完成 [自动起降验收](../logs/261210/README.md)。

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


## Livox MID-360 与 Jetson Orin Nano

- 接线方案为 MID-360 通过网线直连 Jetson 的有线以太网口。Jetson 的 USB-C 数据口仍用于笔记本 SSH 调试。
- Jetson 的雷达网口使用独立的静态 IPv4 网络配置。主机地址与雷达地址处于同一子网，雷达网口不提供默认路由。实际地址保存在板上的 NetworkManager 连接和本地驱动配置中。
- 2026-11-29 台架检查确认以太网链路为 100 Mb/s 全双工。激活雷达网口配置后，Jetson 可访问雷达，同时 USB SSH 连接可用。

### MID-360 与机体轴向

2026-12-19 雷达驱动外参全零，机体静止，机头前放书和移走后各取 22 帧。雷达坐标中以 x = −73 mm 为中心，沿 x 取 ±11 mm，限制 |y|、|z| 均小于 150 mm，近点从 21,923 降为 0。x < −0.30 m 且 |y| < −x 的远点从 0 恢复至 47,229。雷达静止 IMU 加速度均值约 (0.023, 0.001, 0.997) g。确认机头约沿雷达 −X，向上约为 +Z。

| 机体方向 | 雷达坐标 |
|---|---|
| 前 / 后 | −X / +X |
| 左 / 右 | −Y / +Y |
| 上 / 下 | +Z / −Z |

仅作名义轴向换算。雷达向量 (x, y, z) 转为 ROS 机体 FLU 是 (−x, −y, z)，转为 PX4 机体 FRD 是 (−x, y, −z)。书面法向与负 X 的水平偏差约 0.7°，包含放书误差，不能作为精确安装偏航。驱动仍输出原始坐标，未应用任何旋转。后续测量杆臂及安装角，避免同时在驱动和 TF 中重复补偿。

## Yahboom K230 下视视觉模块

2026-12-23 双高度初测。对比[原封面](../logs/261223/k230/aligned-raw.jpg)与[垫高 40 mm](../logs/261223/k230/raised-40mm.jpg)的原始帧。5 帧封面大区域 ECC 仿射配准放大约 1.505 倍，按 H=40s/(s−1) 得原书面距离约 119 mm。中央色块宽度约 738→1095 px，估算约 123 mm。仅作约 120 mm 的台架估计。假设相机固定、书面水平且垫高准确，离地距离还需加原书面距地高度。未写入飞控或定位参数。

2026-12-23 [单页横线](../logs/261223/k230/ruled-7mm.jpg)复测。实测本子约 149×190 mm，弃用 185 mm 假设。5 帧旋转 180° 后，取 x=720…1200 中央 10 条线拟合，消除约 3.07° 纸面转角，7 mm 对应 61.82 px，即沿横线法向约 0.1132 mm/px。仅适用于当前纸面中心。单平面不能独立确定焦距和高度，同页垫高复测见下。

2026-12-23 [同页垫高 40 mm](../logs/261223/k230/ruled-7mm-up40.jpg)。舍弃手持移动时段，稳定后 5 帧中央 x=720…1200、y=200…880 拟合并校正横线方向，平均行距 88.52 px。近似平行平面、方形像素模型下，原纸面距离约 132.6 mm，垫高后约 92.6 mm，等效 fy 约 1171 px。纸面弯曲、倾斜及实际垫高误差未校验，仅用于台架估算，未写入控制参数。

2026-12-23 操作者尺测离地约 13 cm。[纸页旋转 90°](../logs/261223/k230/ruled-vertical.jpg) 放回基准面，5 帧在机头朝上图像 y=300…780、步长 40 px 的条带内拟合中央 10 条线。水平 7 mm 对应 61.50 px，约 0.1138 mm/px。沿用 132.6 mm 平面距离，估算 fx≈1165 px、fy≈1171 px。中央 9 格标称 63 mm，y=220、540、860 处分别约 64.4、63.2、62.3 mm。属于同纸面一致性检查，纸张弯曲、畸变与安装倾角未分离，主点、机体偏移及独立地标定位待测。

2026-12-23 [手绘方框基准](../logs/261223/k230/square40.jpg)。机头朝上图像在四边附近拟合线条中心，5 帧对角线交点均值 (988.7,306.2) px。按 132.6 mm 高度和几何中心估算前 26.4 mm、右 3.3 mm。边线平均逆时针约 0.65°，模 90°。假定边长 40 mm 反推纸面距离 131.6 mm。未校正畸变或安装偏移。

2026-12-23 [标称右移 30 mm 后](../logs/261223/k230/square40-right.jpg)，5 帧中心均值 (1222.0, 307.4) px。沿用基准高度及焦距，右偏由 3.32 增至 29.88 mm，前偏由 26.42 变为 26.28 mm。右移 26.56 mm，比标称少 3.44 mm。方框边线平均顺时针变化约 1.84°。实际位移未经独立测量，未据此修改参数。

2026-12-23 [标称后移 35 mm 后](../logs/261223/k230/square40-back.jpg)，5 帧中心均值 (1206.5, 617.5) px，右 28.11 mm、后 8.83 mm。相对上次右移后的基准，后移 35.11 mm、左移 1.77 mm、逆时针变化约 0.30°。单次纵向差值 0.11 mm 不代表绝对定位精度。

2026-12-23 [标称左移 30 mm 后](../logs/261223/k230/square40-left.jpg)，5 帧中心均值 (955.46, 611.28) px，左 0.46 mm、后 8.13 mm。相对后移结束位置左移 28.57 mm、前移 0.70 mm，逆时针变化 0.29°。横向两次均小于标称，实际位移与成像误差尚未分离，保留原参数。

#### 双框偏移初测

2026-12-23 每次独立对准机体中心，按双框中心距 100 mm、纸面距离 132.6 mm、机头朝上计算。每组 5 帧先平均，再对 5 组等权统计。设 B 相对图像中心的前、右距离为 F、R，方框顺时针角为 θ，等效偏移为 (100 cos θ − F, 100 sin θ − R) mm。[逐帧记录](../logs/261223/k230/dual-offsets.log) 中 offset 两列为前、右，按组顺序排列。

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

仅用于当前高度的只读台架核对。对准误差、镜头倾角和安装平移未分离。需独立确定机体中心投影并在不同高度验证。未写入控制参数。


- 2026-12-13 通过笔记本 USB 读到 `1209:abd1`，设备描述符为 `Kendryte CanMV`，与 CanMV K230 的调试接口一致。USB 标识由 CanMV 平台共用，Yahboom 载板和带屏版本仍需按实物丝印确认。[CanMV USB 识别说明](https://www.kendryte.com/k230_canmv/en/main/userguide/how_to_use_ide.html)
- 同日将 K230 的 USB-C 直接接 Jetson 的 USB-A。Jetson 可通过 `cdc_acm` 读写该设备，CanMV 握手返回 `CanMV K230 YAHBOOM - 1G`。GC2093 工作在 1920×1080、60 FPS 采集模式，USB 彩色图像交付约 30 FPS。现已安装于中板，整机视场待核对。[GC2093 传感器模式](https://www.kendryte.com/k230_canmv/en/main/api/mpp/k230_canmv_sensor_module_api_manual.html)
- Yahboom 该系列配 GC2093 两百万像素相机、K230 和 1 GB RAM。厂商给出的 AI 例程工作电流约为无屏版 0.6 A、带屏版 0.8 A，供电为 5 V。机载安装后的供电余量、视野和抗振表现待测。[Yahboom 产品资料](https://github.com/YahboomTechnology/K230-Vision-Module) · [供电说明](https://www.yahboom.net/study/K230/15198/)
- 下视识别结果可走板上的 PH2.0 四针 UART。台架方案为 K230 从 Type-C 单独取 5 V，USB 转 TTL 插 Jetson USB-A，K230 的 TXD（IO9）接转接器 RXD，两端 GND 共地。仅收识别结果时，转接器 TXD 留空，K230 的 5 V 和转接器 VCC 也留空。若需要双向通信，核对两端逻辑电平后再将转接器 TXD 接 K230 的 RXD（IO10）。按板上丝印核对针脚，接线待实测。[厂商接线图](https://www.yahboom.net/study/K230/15099/#2-experimental-wiring) · [串口线束规格](https://www.yahboom.net/study/K230/14981/)

## DJI M100 原厂电调输入接口

- M100 中文用户手册《安装机臂》在 PDF 第 10 页说明三根电机线连接对应电调，并单列 LED 接口。《规格参数》在 PDF 第 62 页列出 DJI 3510 电机、DJI E SERIES 620D 电调和 N1 飞控。手册未给出外部飞控接入 620D 的信号端子定义、逻辑电平或 PWM 参数。三根电机线属于电调输出侧。
- PX4 的历史案例展示了 M100 机架搭配 Pixhawk 1 使用 PWM 的接线方案，可作为核对原厂线束的资料。本机 NxtPX4 V2 驱动原厂 620D 已通过空载台架与单轮自动起降验收。物理接线见下方输出映射。[PX4 Matrice 100 改装记录](https://docs.px4.io/v1.12/en/frames_multicopter/matrice100#pwm-connections)
- 实物俯视照可见 M1–M4 四个电调组件和机臂侧的红黄黑细线。结合手册图示，细线走向与机臂 LED 线束一致，不能据线色认作 PWM 输入。后续近照确认所拍原厂电调铭牌为 DJI E SERIES 620D，标注 6S、20 A、26 V。铭牌下方红黑黄标记对应三相电机端子。另一端可见带四位插头的细线束，已定位为需与原 N1 接口进一步对照的线束。照片未标出线端插头的针号，也未确认逻辑电平及 NxtPX4 V2 直连兼容性。
- 已找到 M100 中心板电调四针座的带标注图。按中心板白色丝印圆点所在的一端向另一端数，依次是 PWM、GND、RS-485 B、RS-485 A。此方向以板上白点为基准，线端插头须按原有插合方向或断电逐针通断映射，不能套用线色。卡内基梅隆大学的实物线束记录独立标出第 1 针为 PWM、第 2 针为 GND。该图未确认通信对的物理层。两份资料不提供对本机实物的 PWM 电平测量。[带标注的中心板图](https://hz-rm-bbs-web-prod.oss-cn-hangzhou.aliyuncs.com/attachment/pre/v1/201710/26/114059jmmzhsm64l24dadu.png) · [CMU 电机线束图](https://mrsdprojects.ri.cmu.edu/2025teamb/wp-content/uploads/sites/84/2025/05/Wiring-Diagram-718x1024.jpg)

- 第 3、4 针分别为 RS-485 B/A，组成一组电调差分通信线。DJI 手册展示原厂 N1 Assistant 可识别各电调并读取固件版本。结合中心板标注，推断差分对用于原厂电调通信与维护，620D 的报文和遥测字段暂未找到公开规格。CMU 记录的 PWM 转接只引出 PWM 与 GND。项目做 PWM 台架验证时，第 3、4 针保持悬空并分别绝缘，不接 PX4 的 TTL UART、CAN 或供电。[DJI M100 手册](https://download.dji-innovations.com/downloads/dev/Matrice/en/M100_User_Manual_v1.4_en.pdf) · [CMU 转接线束图](https://mrsdprojects.ri.cmu.edu/2025teamb/wp-content/uploads/sites/84/2025/05/Wiring-Diagram-718x1024.jpg)

## DJI M100 对外接口

- 保留 N1 时，机载计算机经 M100 的 OSDK UART 使用 DJI Open Protocol 与 N1 通信。DJI 文档标明电平为 3.3 V TTL，并有 M100 六针插头图和 Linux 主机的 USB 转 TTL 接线图。[DJI OSDK 硬件接线指南](https://developer.dji.com/onboard-sdk/documentation/development-workflow/hardware-setup.html)
- 中心架的 GPS CAN、CAN1 与 UART 扩展口由 DJI 按外设用途说明。本机供电分配见上方装配记录。OSDK 的针脚图只用于其注明的 UART 接口，620D 四位细线插头的定义仍需独立确认。[DJI M100 支持页](https://www.dji.com/matrice100)

## 更换 N1 时的机臂天线

- M100 中文用户手册《安装机臂》将机臂上的电机三相线、LED 线和天线线分别列出。四根机臂天线线接在 N1 背面的天线端口，服务于原厂无线链路，与 620D 的 PWM 输入及电机动力连接无关。手册图给出的 N1 天线接口排列为 M2、M4、M3、M1，按图中视角读取。
- NxtPX4 V2 替代 N1 的方案中，原厂天线可以留在机臂上并固定线端，以便恢复原厂配置。原厂遥控、Lightbridge 图传和 N1 的 OSDK 链路随 N1 移除而停用。替换方案需单独验收遥控接收机、飞控供电与电调信号。保留 N1 做原厂基线测试时，按原编号恢复天线连接。[DJI M100 支持页](https://www.dji.com/support/product/matrice100) · [PX4 M100 改装案例](https://docs.px4.io/v1.12/en/frames_multicopter/matrice100)

- 本机保留 M100 中心板配电及原厂动力，已通过四路电机映射检查。外部 PWM 电平待实测。原厂智能电池资料仅供参考，当前使用普通 6S LiPo。[PX4 M100 改装案例](https://docs.px4.io/v1.12/en/frames_multicopter/matrice100)

- 改装边界。M100 中心板可作为保留原厂 620D 和 DJI 3510 动力组件时的配电与线束转接候选，NxtPX4 V2 负责电调控制。PX4/CMU 案例支持更换原厂飞控的可行性。本项目仍需验证中心板到 620D 的接口映射、外部飞控 PWM 电平，以及拆除 N1 后原厂智能电池的供电与遥测表现。新飞控需有独立合规的供电和遥控接收链路。[PX4 M100 改装案例](https://docs.px4.io/v1.12/en/frames_multicopter/matrice100) · [CMU 电机线束资料](https://mrsdprojects.ri.cmu.edu/2025teamb/documents/drawings-schematics-and-datasheets/)

- 拆换时先关机、取下电池及螺旋桨，记录 N1 线束两端的位置与编号。若需打开中心架，参考 M100 手册印刷第 5–6 页；天线端口及约束扎带见印刷第 8 页。从已确认的接头外壳断开天线和其他线束，按实物辨认 N1 的安装固定点再整件取出。手册未标明 N1 模块安装螺丝和天线接头型号，遇到遮挡或阻力时需先检查底面与接头细节。本记录仅为拆换准备，尚未执行实物拆换。

## 6S 动力电池及电压检测

当前动力电池规格为 LiPo 6S、5400 mAh、60C，按普通 4.20 V/cell LiPo 配置，满电总压 25.2 V。飞控 ADC 测得的是组端总压。电池均衡端可作为单节电压核对手段。台架验证用可调稳压源供电，电调动力断开。当前电流输入在断开动力后曾显示约 17 A，暂将电流换算系数置零，避免将未校准读数用于库仑计量。零值仅代表当前未使用该电流通道。电压分压比仍沿用原校验值，待复核多点误差。[PX4 电池估算手册](https://docs.px4.io/v1.17/en/config/battery)

## PWM 电平与原厂电池供电核对

- 微空的 NxtPX4 V2 手册将 M1–M4 映射为 STM32H743 的 TIM1_CH1–4。微空引用的 Nxt-Dual 开源板文件显示，这四条网络直接连到 ESC 插座，MCU 的 VDD 为 Core_3V3，据此判断参考设计的 PWM 高电平约为 3.3 V。[微空手册](https://micoair.com/en/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual#pwm-outputs) · [开源 PCB 文件](https://github.com/Peize-Liu/Nxt-FC-Hardware/blob/NxtDual/NxtFC-DUAL/NxtPX4.kicad_pcb)
- PX4 的 M100 改装使用 Pixhawk 1 的 MAIN 输出控制 M100 原厂动力。Pixhawk 1 的 FMUv2 参考原理图 PDF 第 11 页显示，MAIN 输出缓冲器 U902 的两侧电源均接 IO 3.3 V。该案例支持 3.3 V PWM 可用的判断。620D 厂商输入门限未找到，本项目已验证实物电调可响应当前 PWM 配置，PWM 高电平峰值仍待测量。[PX4 M100 改装](https://docs.px4.io/v1.12/en/frames_multicopter/matrice100#autopilot-outputs) · [Pixhawk 1 参考原理图](https://raw.githubusercontent.com/PX4/Hardware/master/FMUv2/PX4FMUv2.4.5.pdf#page=11)
- DJI 手册第 23–24 页分别说明电池通信与电池本体按钮开关。CMU 的 M100/Pixhawk 4 改装记录把原厂 DJI 电池作为供电来源，并报告原厂电池电量无法由 Pixhawk 4 正确直接读取，采用电源模块解决监测问题。项目需实测拆除 N1 后原厂主电池口的持续输出，再单独验证 PX4 电压、电流监测与低电量保护。原厂电池原生遥测是否可用尚未验证。[CMU 电源设计](https://mrsdprojects.ri.cmu.edu/2025teamb/documents/pcb-design/) · [CMU 电池监测实测](https://mrsdprojects.ri.cmu.edu/2025teamb/wp-content/uploads/sites/84/2025/04/TeamB_yuejung_ILR03.pdf)

## NxtPX4 V2 与 M100 的输出映射

微空 PX4 1.14.3 的原机 Flash 表明逻辑 MAIN 5–8 依次对应 PB10、PB11、PB0、PB1。用户在 QGroundControl 按 Motor 1–4 逐路测试，万用表实测依次为丝印 CH6、CH8、CH5、CH7。结合测试时 MAIN 5–8 的功能依次为 Motor 4、Motor 2、Motor 1、Motor 3，确认本板从 GND 数过去的逻辑顺序是 MAIN 8、7、5、6，与公开 PCB 一致。微空的勘误图给出 7、8、6、5，项目早期参数曾按该图设置。[微空勘误图](https://micoair.com/api/media/file/docs/2026/11/qq-2026-11-16-18-26-46-15cc470d16.webp) · [NxtDual PCB](https://github.com/Peize-Liu/Nxt-FC-Hardware/blob/NxtDual/NxtFC-DUAL/NxtPX4.kicad_pcb) · [PX4 PR #26667](https://github.com/PX4/PX4-Autopilot/pull/26667/files)

项目统一使用 DJI M100 机臂编号。飞控 PCB 丝印 CH5–CH8 依次接 DJI M1–M4，飞控的 Motor 1–4 与 DJI M1–M4 同号。按机头向前，从右前开始逆时针数为 1、2、3、4。QGroundControl 的 MAIN 仍按本板实测的逻辑输出号识别。

| PCB 丝印 | DJI 机臂 | 实测逻辑输出 | QGC Function | 已写入的参数 |
|---|---|---|---|---|
| CH5 | M1，右前，逆时针 | MAIN 8 | Motor 1 | PWM_MAIN_FUNC8 = 101 |
| CH6 | M2，左前，顺时针 | MAIN 7 | Motor 2 | PWM_MAIN_FUNC7 = 102 |
| CH7 | M3，左后，逆时针 | MAIN 5 | Motor 3 | PWM_MAIN_FUNC5 = 103 |
| CH8 | M4，右后，顺时针 | MAIN 6 | Motor 4 | PWM_MAIN_FUNC6 = 104 |

2026-11-30 配对交换了 PX4 Motor 2 和 Motor 3 的几何记录与输出功能。相对于先前的 PX4 默认编号，重启后的 909 项参数只变动了四项几何参数和两项输出功能。按物理针脚比对，各电机位置、推力轴和旋向系数均一致。Generic Quadcopter X 和 400 Hz PWM 保持原配置。保持电调断开时，用户用万用表复测通过。QGC Motor 1、2、3、4 的滑块依次作用于 PCB 丝印 CH5、CH6、CH7、CH8。对应信号线对 GND 的直流档读数在滑块顶部约 2.52 V、底部约 1.32 V。该读数用于确认通道响应。PWM 高电平峰值仍待实测。升级到含板级编号修正的固件后，需逐针复核映射。[PX4 执行器几何](https://docs.px4.io/v1.14/en/config/actuators#motor-geometry) · [PX4 M100 改装案例](https://docs.px4.io/v1.12/en/frames_multicopter/matrice100#autopilot-outputs)

已通过的配置固化在 [QGC 参数基线](../config/nxtpx4-v2-m100-pwm.params)。适用版本和导入步骤见 [软件文档](SOFTWARE.md#恢复-m100-pwm-配置)。

没有示波器时，可以在电调断开且飞控由 USB 供电的情况下，用万用表直流电压档筛查映射。黑表笔接 PWM 插座 GND，红表笔接单根信号线，逐个改变 QGroundControl 电机测试滑块，记录哪个针脚的读数随同一滑块重复变化。支持占空比测量的表可以直接观察占空比变化。频率档可辅助确认约 400 Hz。直流读数用于辨认通道，PWM 高电平和波形仍需用合适的仪器实测。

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

### SE 急停输入核对

2026-12-18 拆桨并断开电调动力，QGC 记录到 SE（CH9）松开约 999 µs、按下约 2000 µs。一次长按的飞控时间戳从 902612 ms 到 907365 ms。对应 `RC9_MIN/TRIM/MAX=1000/1500/2000`、`RC9_REV=1`。更换遥控模型、调整通道反向或重新校准后须在无动力状态重新核对极性。SE 是遥控链路上的软件急停，不能代替电调动力断电开关。详见 [SE 急停和恢复条件](SOFTWARE.md#px4-地面解锁联锁与-se-急停)。

2026-12-18 拆桨带电台架中，飞控曾持续解锁约 139 秒，MAIN 5–8 的遥测稳定在 1102/1102/1100/1100 µs，现场报告电机不转。该次没有触发未起飞自动上锁。重新解锁后，CH9 高位首帧至四路回到 1000 µs 的采样间隔为 2.025 秒。松开后仍锁定，第一次 SA 上升沿无输出变化，第二次解除锁定。之后在上锁状态断遥控，RC 帧间隔约 15 秒，进入 Offboard 后重连恢复 Altitude，全程保持四路 1000 µs。遥测不代表引脚实测波形或电机转速，后续单路起转结果见文末，操作者另确认运行时锁死。

## NxtPX4 V2 的 SWD 调试接口

公开 PCB 的背面 J11 Debug 为六针接口。1 脚是 GND，5 脚 `SCLK` 接 STM32 的 PA14（SWCLK），6 脚 `SWDIO` 接 PA13。2 脚接板上 5 V，3、4 脚分别接 UART8 TX、RX。飞控通过自己的 USB 供电时，J11 的 2 脚留空。[公开 PCB](https://github.com/Peize-Liu/Nxt-FC-Hardware/blob/NxtDual/NxtFC-DUAL/NxtPX4.kicad_pcb) · [微空飞控手册](https://micoair.com/zh/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual)

## ExpressLRS 接收机接线方案

项目无需 GPS，确定使用 NxtPX4 V2 的 `SelGPS1 / Uart1` 六针口连接 Novalink ELRS 接收机。按实物照片的方向，飞控插座从上往下是 `SDA`、`SCL`、`Rx`、`Tx`、`5V`、`G`。`SDA` 与 `SCL` 分别留空并绝缘。飞控 `Rx` 接接收机 `TX`，飞控 `Tx` 接接收机 `RX`，`5V` 和 `GND` 分别对应相接。使用 JST SH 1.0 mm 六针线，按飞控丝印核对端子方向。Jetson 继续通过 USB 连接飞控。

上电前接好接收机天线，保持电调动力断开。公开 PCB 上，GPS1（J3）的 2 脚接 `System_5V`，USB VBUS 经 D5 向 `System_4V5` 供电，`System_5V` 则经 D7 同向接入 `System_4V5`。按该电路，单接 USB 不会给 J3 的外设 5 V 反向供电。2026-12-14 用户观察到 USB 供电时接收机不亮灯，改用飞控正常电源后接收机亮灯，焊盘电压尚未用万用表实测。PX4 参数见[软件文档](SOFTWARE.md#elrs-接收机与手动接管)。[微空飞控接口说明](https://micoair.com/en/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual#interfaces-and-power) · [公开 PCB](https://github.com/Peize-Liu/Nxt-FC-Hardware/blob/NxtDual/NxtFC-DUAL/NxtPX4.kicad_pcb)

## 下视 ToF 测距模块

台架使用 GPS1/J3 的外部 I²C（I²C4）直连飞控。用现有六针 JST SH 1.0 mm 线束做分支，ELRS 保留 UART1 和原供电，ToF 的 SDA、SCL 分别接飞控同名脚，两者共地。模块原理图显示接口侧 SDA/SCL 各经 10 kΩ 上拉到 VIN，芯片侧上拉到板载稳压后的 VDD，中间由 MOSFET 转换。用户确认手册标注 VIN 支持 3.3–5 V，实测 VIN 对 GND 为 5 V 时 SDA、SCL 对 GND 约为 4.47 V。微空手册标明 GPS1 的 SCL/SDA 对应 PD12/PD13，ST 数据表将这两个 MCU 引脚列为 FT_fh（耐 5 V I/O，适用条件见数据表）。此前按 3.3 V 信号上限判断过于保守。已在现有 5 V 直连台架验证冷启动后手动加载 VL53L1X 驱动可以出数，尚未验证所有供电时序和长期运行。直连方案拟用独立稳压 3.3 V 接模块 VIN，保持共地，GPS1 的 5 V 继续供 ELRS。U1 型号未标注，先用限流电源单独上电，检查 VDD 是否满足实际芯片规格及 SDA/SCL 空闲电平，再接飞控。若另接其他 I²C 设备，应按整条总线上各设备的耐压选择上拉电压或电平转换。原理图中 XSHUT 和 GPIO1 均上拉到 VDD，可留空。模块垂直朝下，避免起落架、机架和相机进入视场。台架使用飞控正常外部供电，电调动力断开。[微空飞控手册](https://micoair.com/zh/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual)

## EX1 台架连接

飞控仅通过 USB 数据线由 Jetson 供电和通信。实验已确认断开飞控与电调之间的信号线，电调和电机断电。MID-360 通过独立供电和以太网连接 Jetson，笔记本经 Jetson 的 USB 网络访问飞控与雷达。实物动力的后续测试见上方空载通电记录。参见 [EX1 实验记录](../Experiment/EX1/README.md)。


## EX2 无桨实物电机 HIL

2026-12-04 在机架固定、螺旋桨已移除的台架上，飞控通过 USB 接 Jetson。电调和 MID-360 共用电源，先由飞控输出四路 1000 µs，再给共用电源上电。现场确认 PX4 通过丝印 CH5–CH8 驱动的四个实物电机均转动，并在仿真落地上锁后全部停下。飞控读回四路峰值均为 1255 µs。见 [EX2 实验记录](../Experiment/EX2/README.md)。

## 2026-12-18 拆桨起转测试

固定机架，飞控保持上锁，每次单路测试约 1.5 秒。现场目视判断转动，每次结束四路遥测均回到 1000 µs。M3 首次 1125 µs 未看清，采用复测结果。

| 电机 | 未起转 | 本轮最低持续起转 |
|---|---|---|
| M1 右前、M2 左前 | 1120 µs 抖动 | 1125 µs |
| M3 左后、M4 右后 | 1110 µs 不动 | 1115 µs |

此前解锁怠速 1100–1102 µs 低于四路实测起转区间。四路各自在 1125 µs 均有成功记录，未验证反复冷启动或带载可靠性。未改动参数。

### 1150 µs 重复起转与配置更新

2026-12-18 四台电机分别从静止测试 3 次，每次约 1.5 秒。现场确认 12 次均顺利起转并停稳，遥测每次峰值 1150 µs，结束四路均为 1000 µs。断开电调动力后将 PWM_MAIN_MIN5 至 PWM_MAIN_MIN8 从 1100 改为 1150 µs，同步项目参数文件。重启读回 922 项，仅上述四项变化，上锁输出 1000 µs，最大值 1900 µs。最小值影响整个解锁输出范围。后续拆桨验收已确认四机同时怠速转动，完整起降见[实飞日志](../logs/261210/README.md)。最大输出及带载电流仍待量测。原始日志及参数快照存于本机 TRASH/idle1150-20261218/。

## EX5 雷达安装与近地观测（2026-12-22）

现场反馈 MID-360 水平居中，落地时光心离地约 0.30 m。光心相对机体中心的垂直偏移未量。以重力方向约束的静止地面拟合只能估计光心到地面距离。ToF 安装位置不同，不能直接互换。急停当次抽样日志中前移末段缺少近场点，需拆桨验证低矮物体和正下方可见范围。

2026-12-22 候选版部署后，PX4 只读采样显示 landed=1、armed=False。独立 LIO 模式下用雷达 IMU 均值估计重力方向，订阅 60 帧原始点云，地面标定成功 0 帧。相对光心下方 0.30 ± 0.05 m 高度带在水平半径 0.8 m 内每帧均为 0 点。按名义高度检查 60 帧均报下方地面覆盖不足。此为静态观测，未发布航线，未验证飞行保护。原始检查输出在本机 logs/261222/EX5-stool/ground-check.log。

2026-12-22 操作者确认急停后已完成机体检查和清场，实测雷达光心与 ToF 测距面高度差 10 cm。任务状态 ToF 为 16 cm。远处地面向机体正下方外推的高度中位数为 29.6 cm，与上述两项之和相差 3.6 cm。需在同一平地核对两个测距基准各自的离地高度、ToF 静态偏差及地面平整度，不能以拟合结果倒推并修改安装差。

2026-12-22 遥控器重新开机后已恢复 RC_CHANNELS，部署前确认落地上锁，油门、SA、SD 为 1004、999、999。新版只读验证中 ToF 在约 16 cm，雷达候选地面集中于机头前方，不能据此确定 ToF 绝对误差或修改安装差。待拆桨在可见平整地面更多的场地复核，保持雷达和机体相对安装角不变。
