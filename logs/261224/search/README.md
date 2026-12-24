# 2026-12-24 地标搜索与定点降落实飞记录

当前日常入口是 [landmark.kmgr](../../../missions/landmark.kmgr)，设置与验收范围见[地标任务说明](../../../Experiment/landmark/search/README.md)。

| 记录 | 结果 |
|---|---|
| [FAST-LIO2 高度基准版](success-e450/README.md) | 确认搜索、重捕、0.845 m 交接及落地上锁。保留 ULog 和任务日志 |
| [方形搜索联录版](success-58d23/README.md) | 确认定点降落及上锁，原始相机和雷达留在 Jetson |
| [首次确认同轮降落与上锁](success-94131/README.md) | 旧版在约 0.63 m 交接，保存 ULog 和任务日志 |
| [扩大场地后的气压估高偏差](large-site-152624/README.md) | 旧版因高度差保护退出 |
| [扩大场地之前的未锁定轮](handoff-150709/README.md) | 搜索中提前进入等待接管，具体触发项无持久日志 |
| [视觉下降悬停复查](hover-81b056/analysis.md) | 旧版快照超龄触发重复重捕，最后由高度差保护退出 |
| [高度保护复飞](diag-141643/analysis.md) | 搜索末段接近目标，先触发旧版高度差保护 |

原始 MJPEG 与 MCAP 保留在本地或 Jetson。仓库证据包括可解析的 PX4 ULog、任务日志、CSV 和验收结论。不同版本的实飞结果分别保留。
