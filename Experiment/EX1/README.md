# EX1 · 姿态同步与虚拟飞行

[实验索引](../README.md) · [安全与联锁](../../docs/SAFETY.md) · [环境复建](../../docs/REBUILD.md)

2026 年 11 月 30 日的试验分两步。先转动真实飞控，检查虚拟机体是否同步转动。再让真实飞控闭环控制 Gazebo 中的 x500，验证起飞、横移、返航和降落。两步都保持实物电机断电。横移时虚拟机体曾降至约 0.22 m，高度保持仍需调校。

## 台架准备

笔记本运行 Gazebo Harmonic 和 QGroundControl，通过 USB 网络连接 Jetson。飞控通过 USB 接 Jetson，MID-360 经以太网接 Jetson。确认飞控上锁，断开电调动力和全部电调信号线，释放 Taskmgr 占用的串口与雷达，再核对雷达供电和网络。当前装机使用[现行飞行基线](../../missions/BASELINE.md)，旧恢复脚本只适用于同一块板和配套备份。

## 实物姿态同步

在笔记本仓库根目录启动姿态同步。

```bash
./Experiment/EX1/scripts/start_ex1.sh attitude
```

手持飞控板缓慢转动。QGroundControl 接收飞控 MAVLink 遥测，Gazebo 中的 x500 以首帧为参考显示相对姿态，位置固定。Jetson 同时记录实物飞控和 MID-360 的消息。终端按 Ctrl+C 结束。

台架记录显示，飞控相对初始姿态的最大转角约 126.5°，Gazebo 确认应用了 2062 次姿态更新请求中的 1949 次。成功更新后读取的模型姿态与目标姿态吻合。Jetson 收到超过 5400 条飞控姿态四元数，MID-360 点云约 10 Hz，样本每帧约 2 万点。该阶段验证实物姿态和通信，不测量飞控板的空间位置。

## 闭环虚拟飞行

原厂 PX4 1.14.3 缺少 `pwm_out_sim`。测试固件针对 `hkust_nxt-dual` 启用该模块。刷写前通过 DFU 完整读回片内 Flash 两次并核对 SHA-256，同时通过 USB MAVLink 保存参数。恢复时按实物备份写回应用和参数扇区，保留原引导扇区。参考 [PX4 HITL 文档](https://docs.px4.io/main/en/simulation/hitl) 和 [NxtPX4v2 手册](https://micoair.com/en/docs/flight-controller/nxtpx4/nxtpx4v2-flight-controller-manual)。

```bash
./Experiment/EX1/scripts/build_hitl_firmware.sh
# 在具备已核对的原机备份、已刷入相应测试固件后运行
./Experiment/EX1/scripts/start_ex1.sh hitl --usb-only-confirmed --mission --seconds 115
```

Gazebo 生成虚拟 IMU、气压、磁场和 GNSS 数据，真实飞控运行估计器与控制器，返回四路虚拟电机输出给 Gazebo。进入 HITL 时，脚本按飞控的电机几何将输出分配到 x500 的对应位置，兼容 PX4 默认编号和项目采用的 DJI 编号。Jetson 经 USB 给飞控发送起降和位置指令。本实验独立采集雷达数据。现行实飞的水平定位见 [EX4](../EX4/README.md)。

实验退出时还原测试固件的临时 HITL 参数，恢复原机固件和参数另用 `scripts/restore_original.sh`。该恢复脚本对应本次原机备份，要求同一块飞控进入 DFU 模式。

完整记录位于实验机的 `logs/20261130-185829-hitl/jetson-mission.log`。Jetson 发出起飞、解锁、切换 Offboard、悬停、向北 2 m、向东 1.5 m、返回及降落指令。Gazebo 轨迹显示最大离地约 2.67 m，落点距起点约 0.11 m。飞控确认落地后自动上锁。横移时先下降再回升。

### 恢复与核验

实验结束后已恢复原厂 PX4 1.14.3。整片 Flash 的读回 SHA-256 与原始镜像一致，重启后通过 USB 读回的 909 项参数与实验前逐项一致，`SYS_HITL=0`。见本地 `logs/20261130-firmware/restore.log`。该快照保留 EX1 实验前的参数。运行恢复脚本后，后续装机需按 [现行 PWM 配置](../../docs/HARDWARE.md#nxtpx4-v2-与-m100-的输出映射) 重新核对输出功能。

姿态、位姿、虚拟执行器和 Jetson 通信记录按时间和阶段保存在本实验的 `logs/` 下。参数快照在 `logs/20261130-firmware/`，Flash 镜像在 `firmware/`。这些原始数据须从实验机或备份取回。
