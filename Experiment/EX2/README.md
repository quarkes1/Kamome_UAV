# EX2 · 无桨电机硬件在环

[实验索引](../README.md) · [安全与联锁](../../docs/SAFETY.md) · [环境复建](../../docs/REBUILD.md)

[EX1](../EX1/README.md)只驱动虚拟机体。EX2 让同一块飞控同时输出受限 PWM，检查四个无桨电机能否随虚拟起降转动和停止。2026 年 12 月 4 日现场确认四路响应，真实机架始终固定。现行任务解释器在 EX2 固件上的回归仍待验收。

## 连接与保护

本实验必须使用 EX2 专用固件。先确认飞控上锁、动力隔离，并释放 Taskmgr 占用的串口和雷达。

笔记本经 USB 网络连接 Jetson，Gazebo 在笔记本运行。Jetson 通过 USB 连接飞控，通过以太网收取 MID-360 实物点云和 IMU。Gazebo 向真实飞控提供虚拟传感器数据，真实飞控计算电机控制，再分别返回 Gazebo 虚拟执行器，并经板上 PWM 驱动四个无桨电机。雷达独立验收数据收发。

实物 PWM 仅用板上丝印 CH5–CH8，对应 DJI M1–M4。测试固件须由启动脚本显式启动实体 PWM。飞控在解锁前保持 1000 µs，动力测试脉宽最高 1300 µs。解锁后仿真陀螺仪超过 300 ms 无更新或动力测试超过 25 s，实体输出锁定在 1000 µs，直到重新启动该驱动。测试全过程保持螺旋桨移除，并由现场操作人员掌握动力源断电开关。参考 [PX4 HITL](https://docs.px4.io/main/en/simulation/hitl)。

## 运行入口

在开发机仓库根目录执行 `./Experiment/EX2/scripts/build_firmware.sh`。备份原机固件与参数，核对板号和恢复路径，刷入 EX2 固件后，分两轮操作。验收使用后台 Gazebo。早期 QGC 初始化下载期间 USB 遥测曾中断，因此通电测试禁用 QGC。

1. **断电预演。** 保持电调动力断开，执行 `./Experiment/EX2/scripts/start_ex2.sh unpowered --no-gui --no-qgc`，检查飞控遥测和 PWM 驱动，等待该轮结束。
2. **通电测试。** 仍从动力断开开始，执行 `./Experiment/EX2/scripts/start_ex2.sh powered --no-gui --no-qgc`。确认本轮 Jetson 日志出现 `waiting_for_power` 且四路均为 1000 µs 后，再由现场人员接通试验电源。
3. **确认本轮供电。** 电调和雷达可以共用试验电源。看到雷达出数后，在 Jetson 的 `~/uav/temp/` 创建本轮专用的 `ex2-power-<运行目录时间戳>.ready`。Jetson 收到确认后才发送虚拟起飞指令。
4. **核对结束状态。** 现场观察四个电机起转和停止，对照日志中的落地、上锁及四路回到 1000 µs。确认后断开动力。

通过任务脚本进入 EX2 的方法见[硬件在环说明](../../missions/README.md#ptaskmgr-硬件在环)。

## 2026-12-04 结果

断电预演完成虚拟起降和实物通道 PWM 遥测验证。正式通电运行中，Gazebo 起飞后最高离地 2.24 m，随后落地并自动上锁。飞控四路实体 PWM 遥测峰值均为 1255 µs，上锁后回到 1000 µs。现场确认四个实物电机均转动并停下，机架保持在原位。

该轮雷达和电调共用试验电源。雷达上电后，重启此前绑定失败的驱动进程，再确认点云和 IMU 到达才开始电机测试。正式测试的采样中位数约为点云 9.99 Hz、IMU 173.33 Hz。驱动日志记录了雷达确认普通工作模式与 IMU 使能。后续启动脚本在共享电源场景先等待雷达网口可达，再启动驱动。

本地 `logs/20261204-123242-powered/` 中，`jetson-mission.log` 记录飞控和 PWM，`trajectory.csv` 记录 Gazebo 轨迹，`jetson-livox-confirmed.log` 记录雷达数据与工作模式。

## 日志与恢复

预检、原机参数和固件校验位于 `logs/preflight/`，Flash 镜像位于 `firmware/`。实验后断开动力电源，将飞控切回 DFU，运行 `./Experiment/EX2/scripts/restore_original.sh` 恢复并核对该试验的原机固件。原始日志与 Flash 保留在实验机或备份中。

当日已恢复原厂 PX4 1.14.3。整片 Flash 读回校验一致，重启后 909 项参数逐项一致，`SYS_HITL=0`，DJI 电机编号和四路 PWM 基线已保留。见本地 `logs/preflight/restore.log`。
