# 硬件连接与验证

## Livox MID-360 与 Jetson Orin Nano

- MID-360 通过网线直连 Jetson 的有线以太网口。Jetson 的 USB-C 数据口仍用于笔记本 SSH 调试。
- Jetson 的雷达网口使用独立的静态 IPv4 网络配置。主机地址与雷达地址处于同一子网，雷达网口不提供默认路由。实际地址保存在板上的 NetworkManager 连接和本地驱动配置中。
- 2026-11-29 台架检查确认以太网链路为 100 Mb/s 全双工。激活雷达网口配置后，Jetson 可访问雷达，同时 USB SSH 连接可用。

## Yahboom K230 下视视觉模块候选

- 2026-12-13 通过笔记本 USB 读到 `1209:abd1`，设备描述符为 `Kendryte CanMV`，与 CanMV K230 的调试接口一致。USB 标识由 CanMV 平台共用，Yahboom 载板和带屏版本仍需按实物丝印确认。[CanMV USB 识别说明](https://www.kendryte.com/k230_canmv/en/main/userguide/how_to_use_ide.html)
- 同日将 K230 的 USB-C 直接接 Jetson 的 USB-A。Jetson 可通过 `cdc_acm` 读写该设备，CanMV 握手返回 `CanMV K230 YAHBOOM - 1G`。GC2093 工作在 1920×1080、60 FPS 采集模式，USB 彩色图像交付约 30 FPS。下视安装位置待按实物核对。[GC2093 传感器模式](https://www.kendryte.com/k230_canmv/en/main/api/mpp/k230_canmv_sensor_module_api_manual.html)
- Yahboom 该系列配 GC2093 两百万像素相机、K230 和 1 GB RAM。厂商给出的 AI 例程工作电流约为无屏版 0.6 A、带屏版 0.8 A，供电为 5 V。机载安装后的供电余量、视野和抗振表现待测。[Yahboom 产品资料](https://github.com/YahboomTechnology/K230-Vision-Module) · [供电说明](https://www.yahboom.net/study/K230/15198/)
- 下视识别结果可走板上的 PH2.0 四针 UART。台架方案为 K230 从 Type-C 单独取 5 V，USB 转 TTL 插 Jetson USB-A，K230 的 TXD（IO9）接转接器 RXD，两端 GND 共地。仅收识别结果时，转接器 TXD 留空，K230 的 5 V 和转接器 VCC 也留空。若需要双向通信，核对两端逻辑电平后再将转接器 TXD 接 K230 的 RXD（IO10）。按板上丝印核对针脚，接线待实测。[厂商接线图](https://www.yahboom.net/study/K230/15099/#2-experimental-wiring) · [串口线束规格](https://www.yahboom.net/study/K230/14981/)

## DJI M100 原厂电调输入接口

- M100 中文用户手册《安装机臂》在 PDF 第 10 页说明三根电机线连接对应电调，并单列 LED 接口。《规格参数》在 PDF 第 62 页列出 DJI 3510 电机、DJI E SERIES 620D 电调和 N1 飞控。手册未给出外部飞控接入 620D 的信号端子定义、逻辑电平或 PWM 参数。三根电机线属于电调输出侧。
- PX4 的历史案例展示了 M100 机架搭配 Pixhawk 1 使用 PWM 的接线方案，可作为核对原厂线束的资料。本机 NxtPX4 V2 控制原厂 620D 的功能已通过空载通电台架验证，实测结果见下方输出映射。[PX4 Matrice 100 改装记录](https://docs.px4.io/v1.12/en/frames_multicopter/matrice100#pwm-connections)
- 实物俯视照可见 M1–M4 四个电调组件和机臂侧的红黄黑细线。结合手册图示，细线走向与机臂 LED 线束一致，不能据线色认作 PWM 输入。后续近照确认所拍原厂电调铭牌为 DJI E SERIES 620D，标注 6S、20 A、26 V。铭牌下方红黑黄标记对应三相电机端子。另一端可见带四位插头的细线束，已定位为需与原 N1 接口进一步对照的线束。照片未标出线端插头的针号，也未确认逻辑电平及 NxtPX4 V2 直连兼容性。
- 已找到 M100 中心板电调四针座的带标注图。按中心板白色丝印圆点所在的一端向另一端数，依次是 PWM、GND、RS-485 B、RS-485 A。此方向以板上白点为基准，线端插头须按原有插合方向或断电逐针通断映射，不能套用线色。卡内基梅隆大学的实物线束记录独立标出第 1 针为 PWM、第 2 针为 GND。该图未确认通信对的物理层。两份资料不提供对本机实物的 PWM 电平测量。[带标注的中心板图](https://hz-rm-bbs-web-prod.oss-cn-hangzhou.aliyuncs.com/attachment/pre/v1/201710/26/114059jmmzhsm64l24dadu.png) · [CMU 电机线束图](https://mrsdprojects.ri.cmu.edu/2025teamb/wp-content/uploads/sites/84/2025/05/Wiring-Diagram-718x1024.jpg)

- 第 3、4 针分别为 RS-485 B/A，组成一组电调差分通信线。DJI 手册展示原厂 N1 Assistant 可识别各电调并读取固件版本。结合中心板标注，推断差分对用于原厂电调通信与维护，620D 的报文和遥测字段暂未找到公开规格。CMU 记录的 PWM 转接只引出 PWM 与 GND。项目做 PWM 台架验证时，第 3、4 针保持悬空并分别绝缘，不接 PX4 的 TTL UART、CAN 或供电。[DJI M100 手册](https://download.dji-innovations.com/downloads/dev/Matrice/en/M100_User_Manual_v1.4_en.pdf) · [CMU 转接线束图](https://mrsdprojects.ri.cmu.edu/2025teamb/wp-content/uploads/sites/84/2025/05/Wiring-Diagram-718x1024.jpg)

## DJI M100 对外接口

- 保留 N1 时，机载计算机经 M100 的 OSDK UART 使用 DJI Open Protocol 与 N1 通信。DJI 文档标明电平为 3.3 V TTL，并有 M100 六针插头图和 Linux 主机的 USB 转 TTL 接线图。[DJI OSDK 硬件接线指南](https://developer.dji.com/onboard-sdk/documentation/development-workflow/hardware-setup.html)
- 中心架的 GPS CAN、CAN1 与 UART 扩展口由 DJI 按外设用途说明。XT30 和 XT60 是供电口。OSDK 的针脚图只用于其注明的 UART 接口，620D 四位细线插头的定义仍需独立确认。[DJI M100 支持页](https://www.dji.com/matrice100)

## 更换 N1 时的机臂天线

- M100 中文用户手册《安装机臂》将机臂上的电机三相线、LED 线和天线线分别列出。四根机臂天线线接在 N1 背面的天线端口，服务于原厂无线链路，与 620D 的 PWM 输入及电机动力连接无关。手册图给出的 N1 天线接口排列为 M2、M4、M3、M1，按图中视角读取。
- NxtPX4 V2 替代 N1 的方案中，原厂天线可以留在机臂上并固定线端，以便恢复原厂配置。原厂遥控、Lightbridge 图传和 N1 的 OSDK 链路随 N1 移除而停用。替换方案需单独验收遥控接收机、飞控供电与电调信号。保留 N1 做原厂基线测试时，按原编号恢复天线连接。[DJI M100 支持页](https://www.dji.com/support/product/matrice100) · [PX4 M100 改装案例](https://docs.px4.io/v1.12/en/frames_multicopter/matrice100)

- 改装边界。M100 中心板可作为保留原厂 620D 和 DJI 3510 动力组件时的配电与线束转接候选，NxtPX4 V2 负责电调控制。PX4/CMU 案例支持更换原厂飞控的可行性。本项目仍需验证中心板到 620D 的接口映射、外部飞控 PWM 电平，以及拆除 N1 后原厂智能电池的供电与遥测表现。新飞控需有独立合规的供电和遥控接收链路。[PX4 M100 改装案例](https://docs.px4.io/v1.12/en/frames_multicopter/matrice100) · [CMU 电机线束资料](https://mrsdprojects.ri.cmu.edu/2025teamb/documents/drawings-schematics-and-datasheets/)

- 拆换时先关机、取下电池及螺旋桨，记录 N1 线束两端的位置与编号。若需打开中心架，参考 M100 手册印刷第 5–6 页；天线端口及约束扎带见印刷第 8 页。从已确认的接头外壳断开天线和其他线束，按实物辨认 N1 的安装固定点再整件取出。手册未标明 N1 模块安装螺丝和天线接头型号，遇到遮挡或阻力时需先检查底面与接头细节。本记录仅为拆换准备，尚未执行实物拆换。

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

## NxtPX4 V2 的 SWD 调试接口

公开 PCB 的背面 J11 Debug 为六针接口。1 脚是 GND，5 脚 `SCLK` 接 STM32 的 PA14（SWCLK），6 脚 `SWDIO` 接 PA13。2 脚接板上 5 V，3、4 脚分别接 UART8 TX、RX。飞控通过自己的 USB 供电时，J11 的 2 脚留空。[公开 PCB](https://github.com/Peize-Liu/Nxt-FC-Hardware/blob/NxtDual/NxtFC-DUAL/NxtPX4.kicad_pcb) · [微空飞控手册](https://micoair.com/zh/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual)

## EX1 台架连接

飞控仅通过 USB 数据线由 Jetson 供电和通信。实验已确认断开飞控与电调之间的信号线，电调和电机断电。MID-360 通过独立供电和以太网连接 Jetson，笔记本经 Jetson 的 USB 网络访问飞控与雷达。实物动力的后续测试见上方空载通电记录。参见 [EX1 实验记录](../Experiment/EX1/README.md)。


## EX2 无桨实物电机 HIL

2026-12-04 在机架固定、螺旋桨已移除的台架上，飞控通过 USB 接 Jetson。电调和 MID-360 共用电源，先由飞控输出四路 1000 µs，再给共用电源上电。现场确认 PX4 通过丝印 CH5–CH8 驱动的四个实物电机均转动，并在仿真落地上锁后全部停下。飞控读回四路峰值均为 1255 µs。见 [EX2 实验记录](../Experiment/EX2/README.md)。
