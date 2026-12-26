# KAMOME 任务手册

## 标准任务

三份脚本都先升至 0.8 m 并保持 3 s。视觉任务再升至搜索高度，稳定保持 2 s 后开始搜索。实飞记录与现行脚本的差异见[回归基线](BASELINE.md)。

| 脚本 | 正常流程 | 未找到目标时 |
|---|---|---|
| [hover.kmgr](hover.kmgr) | 保持结束后原地降落并等待上锁 | 无搜索阶段 |
| [landmark.kmgr](landmark.kmgr) | 在 1.45 m 搜索 T 形地标，对齐后降落 | 60 s 超时。只有已确认全区可落地、当前位置稳定且下方净空有效时才就地降落，否则等待接管 |
| [qr-then-landmark.kmgr](qr-then-landmark.kmgr) | 在 1.0 m 找二维码并降落。上锁至少 2 s 且复飞许可有效后，自动起飞至同一搜索高度找 T | 任一段用尽 120 s 预算就尝试返回整轮最初起飞点降落，结束任务。返航遇阻等待接管 |

## 复用基础能力

编写新任务时先查[实飞能力与脚本入口](BASELINE.md#已通过实飞验收的基础能力)。同一动作的缺陷修复、重载和新增参数按[全局变更规则](../docs/ARCHITECTURE.md#基础能力的全局变更规则)统一提供。原脚本可继续使用默认参数，只有需要改变行为的调用才需显式传值。

## 脚本格式

使用 UTF-8 编码，文件扩展名为 `.kmgr`，大小为 1–4096 字节。调用以分号结束，单位紧跟数字，最多两位小数。允许空行、`//` 行注释和 `/* … */` 块注释。解释器只接受[已实现的调用](../docs/API.kmsgh)，暂不支持[视觉接口设计](../docs/VISION-API.md)中的变量、分支和第二次显式起飞。

最短任务按以下顺序执行。在首次 `hold` 与 `land` 之间最多插入 24 条航段指令，其中追加的 `hold` 合计不超过 60 s。

```c
lidar_init();
takeoff(0.8m);
hold(3s);
land();
wait_for_lock();
```

编写航段时，先明确坐标的原点和触发距离的作用范围。

- `move_to(0m, 1m, 1.0m);` 指向起飞点右侧 1 m，偏航不改变坐标轴。本段遇阻门限为 1.0 m，下一段省略第三个参数时恢复 0.8 m。提前结束本段不会平移后续航点。[低凳制动未通过](../Experiment/preEX/EX5/README.md)。
- `altitude_to` 保持水平目标并改变高度。`orbit_front` 从起点开始，须为最后一个航段，不能与平移混用。[实机绕行暂停](../Experiment/preEX/EX6/README.md)。
- 视觉任务沿用上表所链接的脚本顺序。`flat_site` 表示已核实全区可落地，省略时不允许超时就地降落。`qr_then_landmark` 的两个参数分别为第一落点相对二维码中心沿初始前、右轴的偏移。默认落在二维码中心，需核对承重与净空。

## 开发机验证

从仓库根目录执行。前两步只检查语法和纯软件模型。第三步需要[项目联锁版 PX4 SITL 和 Gazebo](../docs/REBUILD.md)，使用实例 4、虚拟遥控和模拟位置。

```bash
./kamome check missions/hover.kmgr
./ptaskmgr --model missions/hover.kmgr
./ptaskmgr --sitl missions/hover.kmgr
```

**不要省略模式参数。** 不带 `--model`、`--sitl` 或 `--lio-sitl` 时，`ptaskmgr` 会进入[实物电机台架](#ptaskmgr-硬件在环)。完整回归命令见[基线检查](BASELINE.md#回归)。

## 发布和撤销

先对齐两端的 Taskmgr 和视觉模块版本。发布只传脚本，不会安装程序、固件或模型。开发机在仓库根目录执行下列命令，确认服务空闲且配置符合本次试验后再发布。

```bash
./kamome status
./kamome taskmgr missions/hover.kmgr
./kamome watch
```

两端分别校验语法。Jetson 通过私有套接字接收脚本，原子替换 `~/.local/state/kamome/current.kmgr`，开发机再核对 SHA-256。发布成功会启动预检。查看 `mission_saved` 判断脚本是否保存，查看 `run` 和 `detail` 判断本轮是否运行及正在等待什么。首次解锁及 SD 交接按[现场流程](../docs/SAFETY.md#上电与交接)执行。

| 事件 | 普通脚本 | QR-T |
|---|---|---|
| 服务启动且无失败标记，或正常完成 | 已保存的脚本自动重新预检，等待新的 SA、SD 操作 | 保留脚本，等待重新发布 |
| 主动停止 | 本次停止，脚本仍在。可用 `./kamome prepare` 重新预检，服务重启也可能重新加载 | 需要重新发布 |
| 故障退出 | 失败标记跨重启保留。排查后按下文复位，或用 `./kamome prepare` 重新检查 | 排查后重新发布，`prepare` 不启动此任务 |

换任务前确认落地上锁并隔离动力。如仍有进程，核对本轮 32 位 `run`，将它赋给 `RUN_ID` 后执行 `bash taskmgr/ctl stop "$RUN_ID"`。确认无活动任务，保存需要的旧脚本，再用 `./kamome clear` 撤销后续加载。该命令同时清除失败标记，不能替代故障排查。

## 机载测试配置

先用 `./kamome status` 查 `profile`。默认 `bench` 使用真实传感器和飞控，SD 交接后最多发送 10 s 零速度目标，不发送爬升位置或降落指令。**零速度仍可能产生推力。** 拆桨、固定机架并物理隔离电调动力后再测试。

- **交接中断**　对照 `BENCH` 日志的 CH5（SA）、CH8（SD）和解锁心跳，按[交接时序](../docs/SAFETY.md#上电与交接)检查预发送与恢复窗口。台架上 SD 回低可提前结束。若在 Offboard 确认前回低且地面联锁有效，程序取消交接，继续记录至上锁和开关复位。
- **电机停转**　检查四路 PWM 跨越 1001、1125、1150、1200 µs 的时刻和超过 200 ms 的接收间隔。PWM 是输出指令，转速及采样间波形需另测。
- **终端提示**　`./kamome watch` 显示本轮状态和最近一次起降的开机后时刻，就绪时尝试响铃。历史事件和 `mode=6` 不能证明已开始爬升。Ctrl+C 只退出监看，通信中断时不要交接。

### 切换配置

`flight` 会请求实际爬升。确认上锁、动力隔离、服务空闲后，在 Jetson 的 `~/.config/systemd/user/taskmgr.service.d/profile.conf` 中把 `[Service]` 下的 `KAMOME_MISSION_PROFILE` 设为 `flight` 或 `bench`，保留 `Environment=` 前缀。执行以下命令后，在开发机重新查询 `profile`。设置跨重启保留。

```bash
systemctl --user daemon-reload
systemctl --user restart taskmgr
```

### 任务失败后的遥控恢复

先按[故障恢复条件](../docs/SAFETY.md#故障后如何恢复)确认落地上锁、人工档和开关位置。完成两次 SA 低→高→低，每次拨高都可能使电机转动。第二次回低后，服务收到新的上锁心跳才清除 `failed`。遥控中断、模式不符或安全开关离位会清零计数。按[发布和撤销](#发布和撤销)表核对恢复后的状态。

## ptaskmgr 硬件在环

`./ptaskmgr 文件.kmgr` 需要 [EX2 专用固件与台架](../Experiment/EX2/README.md#连接与保护)，会产生真实 PWM。先拆桨、固定机架、隔离动力、撤销机载任务并释放串口。`--unpowered` 仅用于物理断开电调动力的预演。`-y` 仅跳过拆桨文字确认，带电测试仍须核对本轮 `waiting_for_power` 和四路 1000 µs，独立确认供电。

脚本检查台架时间预算。Gazebo 提供姿态和加速度，简化场景生成雷达、ToF 与下视图像，不能用于视觉或避障验收。
