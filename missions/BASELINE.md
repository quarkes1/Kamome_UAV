# Kamome 自动起降开发基线

2026-12-20，DJI M100 使用提交 `afc3222` 中的 `missions/hover.kmgr` 完成 0.8 m 目标起飞、连续定高 3.02 秒、主动降落和落地上锁。[验收日志](../logs/261210/README.md)

| 能力 | 实现入口 |
|---|---|
| 发布与开机加载 | `kamome taskmgr`、`taskmgr/taskmgr.service` 和 `service.Manager` |
| 雷达检查与水平定位 | `flight.run`、`ev.ExternalVision`，FAST-LIO2 向 PX4 送水平里程计 |
| 遥控交接 | `kmgr.Trigger`。人工 SA 解锁，零速度预发送满 2 秒，新的 SD 低→高交接 |
| 起飞与定高 | `kmgr.Vertical`。PX4 相对高度和垂速主控，ToF 辅助核对 |
| 降落与上锁 | `flight.run` 请求 PX4 降落，收到落地和上锁反馈后正常结束 |
| 故障复位 | `recover.Recovery`。退出自动档，两次 SA 低→高→低，确认上锁后恢复待命 |
| 运行记录 | Taskmgr 日志、逐帧高度 CSV、电压与 PWM CSV |

2026-12-24 的现行地标实飞基线见 [landmark.kmgr](landmark.kmgr) 和[实飞证据](../logs/261224/search/success-e450/README.md)。上表记录的是 2026-12-20 基线使用的高度输入与当时的实现。

保留上述入口、开机加载、每轮遥控联锁、故障暂停和日志。新增任务能力须回归基线。软件默认 `bench`，实飞机载配置为 `flight`。既有 PX4 联锁固件、参数与传感器配置见[软件说明](../docs/SOFTWARE.md)。

历史实飞摘要对应提交 `afc3222`。当前[悬停任务](hover.kmgr)已改为函数调用语法。旧语法无法在新版 Taskmgr 上运行，保留原摘要用于核对历史版本。以下首条命令校验该提交，其余命令回归当前工作区。

```bash
while read -r sum file; do
    git show "afc3222:$file" | sha256sum -c <(printf '%s  -\n' "$sum") || exit 1
done < missions/baseline.sha256
python3 -m py_compile taskmgr/{flight,kmgr,service,recover}.py
.venv-px4/bin/python -m unittest discover -s tests
./ptaskmgr --model missions/hover.kmgr
```

本次基线通过带桨任务闭环。独立高度和落点测量、重复飞行、飞行失联保护和新版 Gazebo 闭环仍待验收。
