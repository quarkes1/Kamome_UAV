# EX1 飞控姿态与硬件在环台架实验

[实验索引](../README.md) · [安全与联锁](../../docs/SAFETY.md) · [环境复建](../../docs/REBUILD.md)

本页记录 2026-11-30 的专用台架试验。当前整机运行 [Kamome 自动起降基线](../../missions/BASELINE.md)。复现前，确认飞控上锁、断开电调动力和信号线，按安全说明停止占用飞控或雷达的 Taskmgr 任务，再核对雷达供电和网络。

笔记本运行 Gazebo Harmonic 和 QGroundControl，通过 USB 网络连接 Jetson。飞控通过 USB 接 Jetson，MID-360 通过以太网接 Jetson。实验期间断开飞控与电调之间的全部信号线，保持电调和电机断电。

## 实物姿态同步

在笔记本项目根目录运行：

```bash
./Experiment/EX1/scripts/start_ex1.sh attitude
```

手持飞控板缓慢转动。QGroundControl 接收飞控 MAVLink 遥测，Gazebo 中的 x500 以首帧为参考显示相对姿态，位置固定。Jetson 同时记录实物飞控和 MID-360 的消息。终端按 Ctrl+C 结束。

2026-11-30 台架记录中，飞控相对初始姿态的最大转角约 126.5°，Gazebo 确认应用了 2062 次姿态更新请求中的 1949 次。成功更新后读取的模型姿态与目标姿态吻合。Jetson 收到超过 5400 条飞控姿态四元数，MID-360 点云约 10 Hz，样本每帧约 2 万点。该阶段验证实物姿态和通信，不测量飞控板的空间位置。

## 闭环虚拟飞行

原厂 PX4 1.14.3 缺少 `pwm_out_sim`。测试固件针对 `hkust_nxt-dual` 启用该模块。刷写前通过 DFU 完整读回片内 Flash 两次并核对 SHA-256，同时通过 USB MAVLink 保存参数。恢复时按实物备份写回应用和参数扇区，保留原引导扇区。参考 [PX4 HITL 文档](https://docs.px4.io/main/en/simulation/hitl) 和 [NxtPX4v2 手册](https://micoair.com/en/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual)。

```bash
./Experiment/EX1/scripts/build_hitl_firmware.sh
# 在具备已核对的原机备份、已刷入相应测试固件后运行
./Experiment/EX1/scripts/start_ex1.sh hitl --usb-only-confirmed --mission --seconds 115
```

Gazebo 生成虚拟 IMU、气压、磁场和 GNSS 数据，真实飞控运行估计器与控制器，返回四路虚拟电机输出给 Gazebo。进入 HITL 时，脚本按飞控的电机几何将输出分配到 x500 的对应位置，兼容 PX4 默认编号和项目采用的 DJI 编号。Jetson 经 USB 给飞控发送起降和位置指令。本实验独立采集雷达数据。现行实飞的水平定位见 [EX4](../EX4/README.md)。实验退出时还原测试固件的临时 HITL 参数，恢复原机固件和参数另用 `scripts/restore_original.sh`。该恢复脚本对应本次原机备份，要求同一块飞控进入 DFU 模式。

2026-11-30 的完整运行记录位于 本地 `logs/20261130-185829-hitl/jetson-mission.log`。Jetson 发出起飞、解锁、切换 Offboard、悬停、向北 2 m、向东 1.5 m、返回及降落指令。Gazebo 轨迹显示最大离地约 2.67 m，落点距起点约 0.11 m。飞控确认落地后自动上锁。横移段一度下降至约 0.22 m 后回升，该轮完成虚拟闭环与通信验证。EX1 虚拟横移高度控制仍待调校。

实验结束后已恢复原厂 PX4 1.14.3。整片 Flash 的读回 SHA-256 与原始镜像一致，重启后通过 USB 读回的 909 项参数与实验前逐项一致，`SYS_HITL=0`。见 本地 `logs/20261130-firmware/restore.log`。该快照保留 EX1 实验前的参数。运行恢复脚本后，后续装机需按 [现行 PWM 配置](../../docs/HARDWARE.md#nxtpx4-v2-与-m100-的输出映射) 重新核对输出功能。

## 实验数据

`logs/` 下每次运行以本地时间及阶段命名。保存姿态、Gazebo 位姿、虚拟执行器输出、Jetson 串口与雷达日志和虚拟飞行指令记录。固件校验、完整参数快照和恢复记录位于 `logs/20261130-firmware/`，原始 Flash 镜像位于 `firmware/`。原始 Flash 和 EX1 日志保留在实验机或备份中。克隆仓库后需另行恢复这些数据。
