# KAMOME

KAMOME 是从大学生电子设计竞赛备赛中发展起来的自主飞行实验平台。它在 DJI M100 上用 MID-360 估计位置，用 K230 下视相机寻找地标。Jetson 上的 Taskmgr 统一调度任务，PX4 负责实时飞控、遥控联锁和失联保护。

[项目进度与待办](PROC.md) · [实飞基线](missions/BASELINE.md) · [安全与联锁](docs/SAFETY.md) · [实验索引](Experiment/README.md)

[已通过实飞验收的基础能力](missions/BASELINE.md#已通过实飞验收的基础能力)可直接用于后续任务。新旧任务共用同一套基础 API，缺陷修复和参数扩展按[全局变更规则](docs/ARCHITECTURE.md#基础能力的全局变更规则)统一维护。

## 从哪里开始

[任务手册](missions/README.md)列出了原地起降、单段 T 形搜索、二维码接续 T 形地标（QR-T）三份标准脚本，以及各自的超时处理和重启行为。查某个版本实际飞过哪些场景，见[飞行基线](missions/BASELINE.md)。复现实验时，请使用[实验索引](Experiment/README.md)中对应的版本与证据。

按[环境复建手册](docs/REBUILD.md)准备依赖。在仓库根目录先校验脚本并运行纯软件模型，这两条命令都不访问实物。

```bash
./kamome check missions/hover.kmgr
./ptaskmgr --model missions/hover.kmgr
```

**保留 `--model`。** 直接运行 `./ptaskmgr 文件.kmgr` 会进入 [EX2 实物电机台架流程](missions/README.md#ptaskmgr-硬件在环)。

## 操作

实机先按[现场速查](docs/SAFETY.md#现场速查)核对联锁，再按[任务手册](missions/README.md#发布和撤销)发布。默认 `bench` 仅发送零速度目标，电机仍可能转动。切换到 `flight` 后，按[上电与交接](docs/SAFETY.md#上电与交接)确认本轮 SA 和 SD 提示。

**QR-T 第一次落地上锁后仍会自动复飞。** 确认整轮结束、落地上锁并切断动力后才可接近。出现故障时，先区分[飞控锁定与任务失败](docs/SAFETY.md#故障后如何恢复)。

## 调试机命令

| 命令 | 用途 |
|---|---|
| `./kamome status`、`./kamome health` | 分别查看调度状态和设备数据。飞行任务运行时复用任务遥测 |
| `./kamome watch` | 跟踪当前阶段、交接提示和最近一轮起降时刻，时间从 Jetson 开机起算 |
| `./kamome watch -lidar` | 查看正在运行的 LIO 地图、位置与航迹 |
| `./kamome replay Experiment/preEX/EX6/evidence/chair.klog` | 在浏览器回放 EX6 仿真点云 |
| `ssh kamome-jetson` | 通过[已配置的 SSH 别名](setup/remote/README.md)登录，依次尝试同网 Wi-Fi、USB 和 Tailscale |

## 深入阅读

- **编写任务**　[命令签名](docs/API.kmsgh) · [视觉指令设计](docs/VISION-API.md) · [平台架构](docs/ARCHITECTURE.md)
- **部署与排查**　[Taskmgr](taskmgr/README.md) · [软件与固件](docs/SOFTWARE.md) · [Jetson 校时](setup/time-sync/README.md)
- **装配与维护**　[接线与供电](docs/HARDWARE.md) · [打印件](3D/README.md) · [工程沿革](docs/HISTORY.md) · [协作规范](AGENT.md)
