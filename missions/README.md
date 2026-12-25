# KAMOME 任务脚本

[示例](hover.kmgr) · [命令清单](../docs/API.kmsgh) · [编写规范](../docs/ARCHITECTURE.md#任务命令规范) · [安全与联锁](../docs/SAFETY.md)

## 新版任务脚本规范

使用 UTF-8 编码的 `.kmgr` 文件，最多 4096 字节。基础任务按下列顺序执行。首次保持与降落之间可插入 [EX5 候选航段](../Experiment/preEX/EX5/API.kmsgh)，见[四向平移](../Experiment/preEX/EX5/cross.kmgr)和[偏航绕行](../Experiment/preEX/EX5/square.kmgr)。每次调用以分号结束，支持空行、`//` 行注释和 `/* … */` 块注释。数值须带单位，最多两位小数。脚本不能执行任意代码、循环、直接控制电机或强制解锁。

```c
lidar_init();
takeoff(0.8m);
hold(3s);
land();
wait_for_lock();
```

EX5 的 `move_to(0m, 1m, 1.0m);` 将右移航段的避障触发距离设为 1.0 m。省略第三个参数时，每段独立使用默认值 0.8 m。触发距离从雷达测量，需另留制动余量。

[EX6](../Experiment/preEX/EX6/README.md) 增加 `altitude_to(1.6m, 0.8m);` 和 `orbit_front(2, 0.8m);`，第二个参数均为可选触发距离。绕行从起点开始，必须是最后一个航段，不能与 move_to 混用。见[候选签名](../Experiment/preEX/EX6/API.kmsgh)和[示例](../Experiment/preEX/EX6/chair.kmgr)。

[landmark.kmgr](landmark.kmgr) 使用传统 T 形地标适配器，在 1.45 m 搜索。已确认全区可落地时，`flat_site` 允许超时就地降落。[qr-then-landmark.kmgr](qr-then-landmark.kmgr) 在 1.0 m 执行二维码搜索、直接降落、自动复飞和 T 形降落。各段累计搜索、对齐和重捕达到 120 s 时，保高返回整轮最初起飞点降落。两类任务的 K230 新帧均进入起飞预检。锁定后使用场地坐标对齐，连续新帧只作修正，失标不会自行中断。到位且净空满足要求后直接交 PX4。详细参数见[接口与复用边界](../docs/VISION-API.md)。

现有 `landmark_search(...)` 和 `qr_then_landmark(...)` 是随对应脚本保留的兼容入口。可组合的已实现基础指令见 [API.kmsgh](../docs/API.kmsgh)。待实现的视觉基础指令签名也在 API 文档单独列出。搜索结果、对齐、返航以及多次起飞的组合示例见[视觉任务设计](../docs/VISION-API.md)。

Taskmgr 只执行采用上述函数调用语法的 `.kmgr` 文件。旧式逐行命令和 `#` 注释会导致校验失败。

| 指令 | 行为 |
|---|---|
| lidar_init() | 获取周围点云和 IMU，检查数据连续性。机顶雷达无需看见地面 |
| takeoff | 相对起飞点高度，0.4–1.5 m。目标按 0.35 m/s 递增 |
| hold | FAST-LIO2 相对高度误差小于 8 cm，且 PX4 垂速绝对值小于 0.14 m/s，稳定 0.5 s 后连续保持 1–60 s。偏离时重新计时 |
| land | 请求 PX4 自动降落 |
| wait_for_lock() | 等待落地和自动上锁反馈，超时报告失败，实机不发送强制上锁 |

当前任务以 FAST-LIO2 相对起飞高度为准，PX4 垂速用于起飞与定高的短时判据。利用限速 0.08 m/s 的坐标偏差估计把设定点换算回 PX4 本地坐标。两路高度差保留在日志中，航段的 LIO 高度跟踪偏差超过 0.25 m 时退出。

参数范围是解释器限制，现场另核对净空。ToF 仅记录和显示，缺测或跳变不改变任务判定。IMU 用于加速度和姿态相关检查，FAST-LIO2 向 PX4 提供水平外部定位。见 [EX4](../Experiment/EX4/README.md) 和 [当前高度输入](../docs/SOFTWARE.md#后续实验的高度输入)。

## 先在开发机验证

从项目根目录执行。纯软件模式不访问 USB，不需要拆桨确认。Gazebo 需要已构建本项目联锁版 PX4 SITL 和运行环境，使用隔离实例 4、虚拟遥控器和仿真位置。

```bash
./kamome check missions/hover.kmgr
./ptaskmgr --model missions/hover.kmgr
./ptaskmgr --sitl missions/hover.kmgr
.venv-px4/bin/python -m unittest discover -s tests
```

## 已验收入口

| 目标 | 标准脚本 | 实机验收范围 |
|---|---|---|
| 自动起降与原地保持 | [hover.kmgr](hover.kmgr) | 0.8 m 自动起飞、定高、PX4 降落与上锁 |
| T 形地标搜索和定点降落 | [landmark.kmgr](landmark.kmgr) | 网场搜索、锁定及定点降落。旧实飞曾采用 0.8 m 高度复核 |
| 二维码与 T 两段起降 | [qr-then-landmark.kmgr](qr-then-landmark.kmgr) | 1.0 m 搜寻、锁定坐标对齐、直接降落、自动复飞与最终上锁 |
| 超时返航降落 | [qr-then-landmark.kmgr](qr-then-landmark.kmgr) | 120 s 超时返回首次起飞点并落地上锁 |

日常调用直接选用标准脚本。定位和降落门限、搜索路径及计时由任务实现提供。地标脚本中的 `flat_site` 代表整个搜索区已经现场确认可就地降落。[验收记录](../logs/261224/search/success-e450/README.md)

## 发布和撤销

开发机配置好 SSH，Jetson 须先更新到支持函数调用语法的同版本 Taskmgr 并重启服务。板端已保存的旧语法任务不会启动。确认服务空闲后，用 `./kamome taskmgr missions/hover.kmgr` 重新发布悬停任务。发布命令为 `./kamome taskmgr 文件.kmgr`。开发机和板端分别检查语法及参数。仅待命时接受，通过私有套接字原子替换板端 `~/.local/state/kamome/current.kmgr`，客户端核对 SHA-256。发布成功立即启动检查，尚未授权起飞。使用 `./kamome status` 查看 mission_saved，待命时用 `./kamome clear` 撤销后续启动任务。示例文件本身不会激活任务。

普通已发布任务在无失败标记的开机启动和正常完成确认上锁后自动加载。QR-T 是单次运行，每轮须明确重新发布。每轮都要重新观察到上锁、开关低位和有效地面基线。主动停止或故障退出后保持暂停。故障退出可用下文的双次 SA 恢复，或在排查后通过 `./kamome prepare` 手动恢复。无人值守时不自动解锁。需要有效遥控、上锁地面、人工 Altitude 档、SA/SB/SC/SD 低位、SE 松开、低油门、稳定的 LIO 地面高度、有效水平与垂直定位及正常电压。先在有效条件下观察到 SA 低位，再通过人工 SA 解锁；持续发送零速度目标至少两秒后才接受 SD 低→高，等待 PX4 确认 Offboard。开机已高、信号重连和旧开关位置不触发。SD 回人工或失联时停止发送，飞控按自身联锁处置。失效、重启和停止任务均不保证实物立即停转。

## 机载测试配置

`./kamome status` 中 `profile=bench` 为默认零速度台架配置，使用真实传感器和真实飞控。任务已加载时 `task` 为 `mission`，检查 detail 确认是否等待 SA。SD 交接后最多发送 10 秒零速度，SD 拨低提前结束，等待上锁复位。禁止爬升位置目标和降落命令。电机会实际响应飞控，零速度并非零推力。四路 PWM 仅表示命令，不能证明转速。

在 bench 中，若地面联锁有效且 SD 在 Offboard 确认前回低，程序取消交接，停止发送目标并继续记录遥测，直至确认上锁和开关复位。此处理仅适用于台架。

调试机运行 `./kamome watch` 可只读刷新当前状态，也会显示最近一轮起飞、首次定高、降落和上锁的开机后时刻。收到就绪状态时显示可拨高 SD，并发送一次终端响铃信号。声音取决于终端设置。Ctrl+C 退出不会停止任务。以当前阶段为准，历史事件及 mode=6 均不能证明爬升已开始。通信中断时不要触发。

排查交接停转时，核对 `BENCH` 日志中的 CH5（SA）和 CH8（SD）。SA 须保持高位，等待 Taskmgr 显示「允许 SD 低→高」后，SD 才能单独从低变高。2 秒从 Taskmgr 确认已解锁并开始预发送时计起。预发送开始后若 SD 提前拨高，任务不会启动。地面条件持续有效时，Taskmgr 最多维持 4 秒零速度，等待 SD 回低和人工档确认。恢复后重新预发送满 2 秒，须再次看到允许提示并重新拨高 SD。超时或联锁失效即停止发送，需上锁复位。尚未收到解锁心跳时没有此恢复窗口。若 CH5 变低，地面飞控会重新上锁。日志按接收时间记录遥控档位、心跳状态、四路 PWM 跨越 1001、1125、1150、1200 µs 的变化及超过 200 ms 的 PWM 接收间隔。采样之间的波形仍需独立测量。

机载配置跨重启保留。`profile=flight` 才会执行真实爬升，须在动力隔离下单独配置并验收。在飞控上锁且电调动力隔离时，通过 SSH 登录 Jetson。将 `~/.config/systemd/user/taskmgr.service.d/profile.conf` 中 `[Service]` 下的 `Environment=KAMOME_MISSION_PROFILE=bench` 改为 `Environment=KAMOME_MISSION_PROFILE=flight`。切回台架时改为 `bench`。在 Jetson 执行 `systemctl --user daemon-reload` 和 `systemctl --user restart taskmgr`。回到调试机用 `./kamome status` 核对 `profile`。

### 任务失败后的遥控恢复

先退出自动模式，保持 SD、SB、SC 低位、SE 松开、油门最低，并等飞控落地上锁。故障排查完毕后，将 SA 完整执行两次低→高→低。每次拨高都可能解锁和转动电机。任务在第二次回低且飞控心跳确认上锁后清除 `failed` 并恢复待命。后续启动仍须按正常 SA、SD 流程操作。遥控信号不连续、模式不符或安全开关离位会清除计数。服务重启保留失败暂停。

## ptaskmgr 硬件在环

默认 `./ptaskmgr 文件.kmgr` 使用 [EX2 专用固件](../Experiment/EX2/README.md)和真实 PWM，电机可能转动。必须拆除全部桨叶、固定机架并确保可独立断电。日常飞行固件不能直接运行此测试。先撤销板端开机任务，确认服务待命，关闭健康面板及其他串口客户端。保留当前固件、完整参数和恢复路径，勿用历史原厂镜像覆盖当前工作配置。

`--unpowered` 仅用于物理断开电调动力的 EX2 预演，仍会产生真实 PWM 信号。`-y` 仅略过拆桨文字确认。带电模式仍需现场核实本轮 waiting_for_power 和四路 1000 µs 后独立确认，保留 EX2 上限 1300 µs、25 秒保护和陀螺仪超时。脚本另检查台架时间预算。HIL 的姿态与加速度来自 Gazebo，模拟雷达、ToF 与下视图像由仿真位姿和简化场景生成，不读物理相机、测距或 Livox。简化模型不能用于视觉算法或避障验收。
