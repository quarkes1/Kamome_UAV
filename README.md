# KAMOME

KAMOME 是一个面向自主飞行、机器人感知和智能体交互的软硬件实验平台。它起步于大学生电子设计竞赛备赛，希望让实验者用同一套任务接口完成从采集点云到识别地标、持续观察和自主降落的实验。

**Taskmgr 是唯一的上层任务调度中心。** 人和 Agent 通过它使用平台能力。机载 Jetson 负责调度与计算，PX4 独立执行实时控制、遥控联锁和失联保护。

## 现在可以做什么

| 目标 | 入口 | 当前边界 |
|---|---|---|
| 在电脑上验证飞控与仿真环境 | [从零复建](docs/REBUILD.md) | 无需连接实机即可运行 Gazebo x500 |
| 检查机载服务、运行系统自检 | [Taskmgr 快速开始](taskmgr/README.md) | 开机加载已发布任务，无任务时待命 |
| 连接 Jetson | [SSH 连接与选路](setup/remote/README.md) | 已配置的调试机优先同网 Wi-Fi，再尝试 USB、Tailscale |
| 编写、仿真与发布任务 | [.kmgr 使用说明](missions/README.md) | 支持定高任务，实机自动飞行须人工 SA、SD 触发 |
| 复现实物姿态同步、无桨硬件在环 | [实验索引](Experiment/README.md) | 两种实验的动力隔离条件不同 |
| 检查雷达、相机与测距数据 | [软件与设备接口](docs/SOFTWARE.md) | MID-360 和 K230 已整机收数，ToF 已验证自动启动 |

当前载体为 DJI M100，搭载 Jetson Orin Nano、NxtPX4 V2、MID-360、K230 和下视 ToF。整机 USB MAVLink 双向通信已验证。[任务脚本](missions/README.md)已接入 FAST-LIO2 与 PX4 仿真，尚未完成实飞验收。自主导航和 MCP 接口仍在规划中。

## 快速开始

新设备先按[复建手册](docs/REBUILD.md)选择开发机或 Jetson。保留部署目录名 `~/uav`，方便复用现有脚本。

```bash
git clone https://github.com/quarkes1/Kamome_UAV.git ~/uav
cd ~/uav
```

若已配置 Jetson SSH 和 Taskmgr，在开发机执行 `bash taskmgr/ctl status`。返回 `idle` 表示服务待命。若为 `running`，先核对 `profile`、`task` 和 `detail`。当前实机已配置 `flight`，重新上电后仍具备真实爬升能力。飞控、传感器和导航能力需要分别验收。接通实机动力前先读[安全与联锁](docs/SAFETY.md)。

## 项目导航

- [平台设计](docs/ARCHITECTURE.md) · [Taskmgr](taskmgr/README.md) · [软件与固件](docs/SOFTWARE.md)
- [装配、供电与接口](docs/HARDWARE.md) · [打印件与 CAD](3D/README.md) · [安全与联锁](docs/SAFETY.md)
- [环境复建](docs/REBUILD.md) · [实验索引](Experiment/README.md) · [进度与待办](PROC.md) · [Agent 协作规范](AGENT.md)
