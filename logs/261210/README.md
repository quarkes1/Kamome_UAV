# 2026 年 12 月 20 日自动起降验收

M100 以 0.8 m 为目标自动起飞，连续定高 3.02 s，随后由 PX4 降落并自动上锁。该版采用 PX4 高度和垂速定高，ToF 辅助校验。当前任务使用 FAST-LIO2 相对高度，版本差异见[飞行基线](../../missions/BASELINE.md)。

目录沿用项目编号 `261210`，实际试验日期为 12 月 20 日。下表均为北京时间。本目录保存任务和遥测片段，完整原始日志留在本地。在此目录运行 `sha256sum -c SHA256SUMS` 可复核归档文件。

## 自动起降的四个时刻

[01 自动起飞、定高、降落、上锁](success/01-auto-flight/taskmgr.log)

| 事件 | 时间 |
|---|---|
| 进入起飞阶段 | 15:53:43.331 |
| 进入定高 | 15:53:51.004 |
| 主动降落已进入飞控执行 | 15:53:54.080 |
| 确认落地上锁 | 15:53:59.497 |

[逐帧高度](success/01-auto-flight/height.csv)确认连续定高 3.02 秒。定高时 PX4 相对高度为 0.742–0.791 m，ToF 为 0.738–0.827 m。[电压和 PWM](success/01-auto-flight/voltage.csv)记录自动任务最低电压 21.758 V。实际离地高度和落点偏差未做独立量测。

另一次[拆桨台架交接](success/02-bench-handoff/taskmgr.log)只验证模式与输出。进入 Offboard 后飞控持续报告落地，四台电机保持怠速，复位后四路回到 1000 µs。

## 成功前排除了哪些问题

| 记录 | 结果 |
|---|---|
| [01 SD 提前](failed/01-offboard-too-early/taskmgr.log) | 预发送仅 0.77 秒，提前等待超时后地面上锁 |
| [02 定位静止位误判](failed/02-ekf-rest-flag/taskmgr.log) | 起飞时收到 flags=431。旧逻辑将静止位判为定位失效，退出任务 |
| [03 触发电压门槛](failed/03-voltage-cutoff/taskmgr.log) | 旧阈值 22.2 V。爬升时收到 22.134 V，任务退出。[电压数据](failed/03-voltage-cutoff/voltage.csv) |
| [04 定高计时重置](failed/04-hold-timer-reset/taskmgr.log) | 旧判据 6 次重置，其中 4 次为融合垂速越界、2 次为 ToF 高度越界。[高度](failed/04-hold-timer-reset/height.csv) · [电压](failed/04-hold-timer-reset/voltage.csv) |
| [05 初始化时提前解锁](failed/05-armed-before-ready/taskmgr.log) | 两次 SA 已清除失败。定位初始化时提前解锁，任务一直等待上锁和开关低位 |

## 复核这批日志时应注意什么

- 两次 SA 复位后保持开关低位，等「等待 SA 人工解锁」。再解锁，等「现在可拨高 SD」后切自动。2 秒从 Taskmgr 确认解锁并发送零速度开始计算。
- PX4 v1.17 的静止位可以与有效水平辅助同时出现。定位有效性采用辅助和位置、速度有效位。
- ToF 曾单帧从 101 cm 跳到 81 cm，同段 PX4 高度变化约 1.5 cm。当日定高采用 PX4 高度和垂速，ToF 用于地面基线与高度交叉检查。
- 核对电压时同时看任务阶段和 PWM。CSV 电流值未经校准。飞行中使用任务进程的日志，避免另开程序占用飞控 USB 串口。
- 成功须有定高计时、主动降落和落地上锁三项记录。仅离地或看到飞机落地，无法确认任务正常完成。

操作见[项目首页](../../README.md)，基线见[飞行基线](../../missions/BASELINE.md)。
