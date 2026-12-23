# EX6 · 原地变高与点云回放

## 当前单项实验 · 2026-12-22

仅发布 [height.kmgr](height.kmgr)。EX5 避障研究与 EX6 绕行暂停。保持起飞点水平目标及初始航向，依次在相对高度 0.8、1.6、0.8 m 各稳定保持 3 s，随后请求 PX4 原地降落并等待上锁。两段变高目标以 0.12 m/s 变化。没有平移或绕行命令。

[height.patch](height.patch) 叠加在原冻结版本上。仅含变高和保持的航线使用 PX4 垂速及相对高度，按 FAST-LIO2 相对升高限速修正慢漂，修正速度上限 0.08 m/s。ToF 独立检查地面基线和高度。PX4 与 ToF、PX4 与 LIO 的高度差上限均为 0.35 m，LIO 与 ToF 上限 0.25 m。变高段有 0.8 m 的垂直回波检查。顶置雷达有盲区，事先清场、确认上下净空并随时准备人工接管。该任务不提供 EX5 全向球形保护。

[Gazebo 记录](evidence/height.log) 的三个保持区间真值分别为 0.728–0.766、1.570–1.611、0.804–0.846 m。最大水平偏移 0.81 cm，落点误差 1.00 cm，已模拟落地上锁。验收限值为保持高度偏差 8 cm、水平偏移和落点误差 15 cm。仿真用 Gazebo 位置模拟外部里程计及测距，不能验证真实雷达的延迟、漂移或盲区。此前仿真曾出现遥控数据间断，现将 Gazebo 传输限制为本机回环。只用 PX4 高度时低位约 0.68 m，变高跟踪超差中止，保留了原有保护阈值。

从仓库根目录运行，先验证再部署。安装前确认上锁、任务空闲且已清除旧任务，记录安装返回的回退目录。安装与发布分开执行。

```bash
source .venv-px4/bin/activate
ex=Experiment/preEX/EX6
"$ex/ex6.sh" check
python3 "$ex/verify_height.py"
"$ex/ex6.sh" sim-height
```

板端安装用 `"$ex/ex6.sh" install`。核实板端状态后，单次发布用 `"$ex/ex6.sh" height`。仅在状态显示「等待 SA 人工解锁」时按[人工交接](../../../README.md#操作)操作。任务结束、重启或故障恢复后均需重新发布。正常结束以「落地上锁已确认」为准。留存对应的 height、voltage、maps 和任务日志，用 `./kamome replay 文件路径` 回放点云。

## 暂停的组合实验

2026-12-21，开发机 Gazebo x500 和 PX4 SITL 已完成四种场景。Jetson、FAST-LIO2 和实物雷达待验。[任务脚本](chair.kmgr) · [候选命令](API.kmsgh) · [离线交互回放](replay.html) · [回放样例](evidence/chair.klog) · [验收程序](verify.py)

## 本机结果

| 场景 | Gazebo 真值与控制事件 | 落地偏差 |
|---|---|---|
| [正常](evidence/normal.log) | 0.8 m 保持 3 s，1.6 m 保持 3 s，高位实际 1.560–1.606 m。回到低位后绕行 1.9996 圈，实际高度 0.794–0.845 m，最大半径偏差 5.2 cm | 1.58 cm |
| [绕行受阻](evidence/blocked.log) | 沿切向测得 0.799 m，取消绕行并沿已飞圆弧返回 | 1.27 cm |
| [上方受阻](evidence/ceiling.log) | 距上方 0.791 m 时取消后续任务，从 1.129 m 附近降落 | 0.33 cm |
| [下方受阻](evidence/below.log) | 下降至 1.340 m 时下方距离 0.790 m，停止下降。障碍消失并连续畅通 1 s 后降落 | 0.86 cm |

四轮均检测到落地和自动上锁。测试中曾有一轮启动时 PX4 离开人工定高模式，解锁前中止，仿真入口已增加拨动模拟 SA 前的模式复查。验收用 Gazebo 真值，起降点偏差小于 15 cm，高位和绕行高度偏差不超过 8 cm，正常绕行圈数误差小于 0.025 圈，相对 1 m 半径偏差小于 16 cm。

## 模型与边界

- 8 m × 8 m 房间中，距起点正前方 1 m 放置宽 0.42 m 的平面椅背。按 Gazebo 姿态和位置生成水平射线与多层点云，测距和外部位置来自模拟真值。额外障碍由立柱、上方和下方的模拟回波产生。没有物体碰撞、真实遮挡、振动和传感器时延模型。
- 从机头前方 0.75–1.20 m、左右各 0.35 m、高差 0.42 m 内的回波估算前方表面的中点。检测依赖正前方只有一个目标，不进行椅子语义识别。1.5 s 内未找到目标则取消绕行。以起点至该中点的距离为半径，从右侧起弧，机头保持初始方向。绕行任务从原点开始，不能与平移指令混用。
- 垂直检测取半径 0.48 m 内第三近的有效点，排除 0.10 m 近场及估计地面附近回波。仅作用于 altitude_to 航段。传感器没有回波的盲区不具备保护能力。下降遇阻时原地保持，继续监视下方。上升遇阻则停止上升并降落。测试任务变高时始终位于起点上方。
- 绕行以 0.22 m/s 推进，遇阻逆向沿当前圈已飞过的圆弧返回，避免穿过中心目标。返程再次遇阻则悬停等待净空或人工接管，绕行总超时 165 s。水平跟踪偏差限制 0.65 m，包含绕行的任务距起点上限 2.8 m，其余沿用 EX5。实机须为桨盘与制动留余量，提前核对[安全边界](../../../docs/SAFETY.md)。

## 在开发机复验

从仓库根目录执行。依赖[复建环境](../../../docs/REBUILD.md)、联锁版 PX4 SITL 和 Gazebo。冻结脚本从 Git 提交 `afc32227a8497b0cce3ffa599b663af9a6fe8a78` 和本目录 runtime.patch 恢复完整运行代码，含 EX5 所需能力。启动时先校验 [SHA256SUMS](SHA256SUMS)，不会修改工作区版本。

```bash
ex=Experiment/preEX/EX6
"$ex/ex6.sh" check
python3 "$ex/verify.py"
./ptaskmgr --model "$ex/chair.kmgr"
./kamome replay "$ex/evidence/chair.klog"
"$ex/ex6.sh" sim
```

最后一条按顺序复跑四种场景并校验，输出目录为 temp/EX6.*。单轮可用 `EX6_SCENE=normal KAMOME_KLOG="$PWD/temp/ex6-$(date +%s).klog" ./ptaskmgr --sitl "$ex/chair.kmgr"`。其余场景名为 blocked、ceiling 和 below。回放样例取自正常场景，保留全部 445 帧位置及时间，每帧点云轮换抽取四分之一。trace 各列为时间、段号、前向位置、右向位置、真值高度、相对航向角和 PX4 估计高度。

## 组合实验的 Jetson 步骤（暂停）

1. 先核对 EX5 实机结果、机臂安装、雷达坐标轴、垂直视场、平地 ToF、低电量保护和手动接管。实物椅背的尺寸、距离、点密度及四周净空须现场确认。机顶雷达存在垂直盲区，不能用实机主动撞向障碍来验证保护。
2. 复用 EX4 的 flight 配置、ROS 工作区和机载时钟修正，无飞控固件及参数变更。确认已落地、上锁、SA/SD 低位。用 `./kamome status` 核对状态。若旧任务正等待 SA，核对 run 编号并用 `bash taskmgr/ctl stop "$RUN_ID"` 停止，保存原任务后用 `./kamome clear` 撤销。安装要求 flight、idle、无已保存任务。
3. 执行 `ex=Experiment/preEX/EX6` 和 `"$ex/ex6.sh" install`，记录输出的备份目录。脚本备份原 Taskmgr、替换代码并重启服务。先发布 `"$ex/ex6.sh" hover`，确认基础起降，再按第 2 步恢复空闲，发布 `"$ex/ex6.sh" chair`。核对摘要并按[人工交接流程](../../../README.md#操作)操作。
4. `./kamome watch` 查看任务，另开终端执行 `./kamome watch -lidar`。从 Jetson 的 `~/.local/state/kamome/maps/` 取回对应 .klog，配合视频、Taskmgr journal 和独立测量验收。现场若只看点云，在空闲时用 `bash taskmgr/ctl start lio` 启动定位，结束后用对应 run 编号停止。
5. 回退先按第 2 步清空任务，设置 BACKUP 为安装打印的相对目录，然后运行 `"$ex/ex6.sh" rollback "$BACKUP"`。回退操作仍待实机复核。
