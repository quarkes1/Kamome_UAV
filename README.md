# KAMOME

KAMOME 是一个面向自主飞行、机器人感知和智能体交互的软硬件实验平台。它起步于大学生电子设计竞赛备赛，希望让实验者用同一套任务接口完成从采集点云到识别地标、持续观察和自主降落的实验。

**Taskmgr 是唯一的上层任务调度中心。** 人和 Agent 通过它使用平台能力。机载 Jetson 负责调度与计算，PX4 独立执行实时控制、遥控联锁和失联保护。

## 已实现

DJI M100 已完成 [0.8 m 自动起飞、定高 3 秒、降落和上锁](logs/261210/README.md)。Jetson 上电启动 Taskmgr，加载已发布任务。遥控器通过 SA 解锁、SD 交接。当前任务使用 FAST-LIO2 相对高度。PX4 提供本地设定点坐标和短时垂速，ToF 仅供遥测对照。后续开发保留[飞行基线](missions/BASELINE.md)。

| 已验收功能 | 日常调用 | 实飞证据 |
|---|---|---|
| 自动起飞、原地定高、降落上锁 | `./kamome taskmgr missions/hover.kmgr` | [基础起降记录](logs/261210/README.md) |
| T 形地标主动搜索、锁定与重捕 | `./kamome taskmgr missions/landmark.kmgr` | [T 形单段实飞](logs/261224/search/success-e450/README.md) |
| 视觉锁定后直接降落、停桨后自动复飞 | `./kamome taskmgr missions/qr-then-landmark.kmgr` | [二维码与 T 形地标两段实飞](logs/261225/vision-flight/README.md) |
| 搜寻超时自动返航降落 | 同一两段任务，搜索预算耗尽时执行 | [返航实飞](logs/261225/vision-flight/README.md#2026-12-25-视觉起降与超时返航实飞验收) |

地标任务直接使用已验收的脚本和设置。默认在 4 × 5 × 3 m 隔离网场近中心起飞，机头沿长边，采用 3.4 × 2.4 m 水平搜索边界和 0.8 m 水平净空门限。搜索到降落的逻辑见[地标任务说明](Experiment/landmark/search/README.md#轨迹和识别)。

## 操作

1. 上电后保持油门最低、SA 至 SD 低位、SE 松开。确认飞行区安全，并核对 `profile=flight` 和当前任务。
2. 等到「等待 SA 人工解锁」，拨高 SA。保持 SA 高位，等到「现在可拨高 SD」再拨高 SD。
3. 观察起飞、定高和降落。QR-T 首段上锁后保持原 SA、SD 许可等待自动复飞，第二段落地上锁后将开关拨回低位。单段任务在本段落地上锁后拨回。
4. 若显示 `failed`，先排查故障。退出自动档，保持油门最低、SB/SC/SD 低位、SE 松开。确认落地上锁后，SA 做两次完整的低→高→低。两次拨高都可能使电机转动。等待任务重新显示「等待 SA 人工解锁」。

`bench` 仅用于零速度台架测试。模式切换和安全约束见[机载配置](missions/README.md#机载测试配置)与[联锁说明](docs/SAFETY.md)。

## 调试机命令

先按[复建手册](docs/REBUILD.md)配置环境。SSH 优先同网 Wi-Fi，其次 USB，再用 Tailscale。

| 命令（在项目根目录执行） | 用途 |
|---|---|
| `./kamome watch` | 跟踪任务状态、SD 就绪提示和最近一轮起降时刻。时刻按 Jetson 开机后秒数显示 |
| `./kamome watch -lidar` | 在浏览器查看 Jetson 正在运行的 LIO 地图、三维位置与航迹 |
| `./kamome replay Experiment/preEX/EX6/evidence/chair.klog` | 离线回放 [EX6](Experiment/preEX/EX6/README.md) 仿真，可缩放、旋转和拖动进度 |
| `./kamome status` | 查看模式、任务编号、错误和最近事件 |
| `./kamome health` | 查看设备状态。任务运行时复用任务遥测 |
| `./kamome check missions/hover.kmgr` | 校验任务脚本 |
| `./ptaskmgr --model missions/hover.kmgr` | 运行纯软件起降模型 |
| `./kamome taskmgr missions/hover.kmgr` | 在服务空闲时发布任务 |
| `ssh kamome-jetson` | 登录 Jetson |

查看带实际时间戳的任务日志：

```bash
ssh kamome-jetson 'sudo -n journalctl -b _SYSTEMD_USER_UNIT=taskmgr.service -o short-iso-precise -f'
```

## 项目导航

- [任务命令](docs/API.kmsgh) · [视觉能力与模型复用](docs/VISION-API.md) · [平台设计](docs/ARCHITECTURE.md) · [Taskmgr](taskmgr/README.md) · [软件与固件](docs/SOFTWARE.md)
- [装配、供电与接口](docs/HARDWARE.md) · [打印件与 CAD](3D/README.md) · [安全与联锁](docs/SAFETY.md)
- [环境复建](docs/REBUILD.md) · [实验索引](Experiment/README.md) · [进度与待办](PROC.md) · [Agent 协作规范](AGENT.md)
