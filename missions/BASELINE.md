# Kamome 飞行开发基线

当前以 DJI M100 已验收的基础起降和 T 形地标任务为回归基线。2026-12-24 的地标实飞完成主动搜索、重捕、定点降落和落地上锁。[现行地标任务](landmark.kmgr) · [实飞记录](../logs/261224/search/success-e450/README.md)

| 能力 | 现行行为 |
|---|---|
| 基础起降 | [悬停任务](hover.kmgr) 从 0.8 m 起飞、定高 3 秒，交给 PX4 降落并确认落地上锁 |
| 任务发布和遥控交接 | Taskmgr 发布并加载任务，飞手先拨 SA 解锁，再按就绪提示拨 SD 交接。软件默认 `bench`，机载实飞配置为 `flight` |
| 定位与高度 | FAST-LIO2 提供水平定位和相对起飞高度。任务高度取 FAST-LIO2，PX4 提供设定点坐标和短时垂速，ToF 供遥测对照 |
| 主动搜索 | 4 × 5 × 3 m 隔离网场近中心起飞，机头沿长边。搜索边界为 3.4 × 2.4 m，沿移动方向采用 0.8 m 水平净空门限 |
| 定点降落 | 搜索高度 1.45 m。高处稳定确认 1.5 s 后降到 0.8 m，重新确认 1.5 s 后交给 PX4。下降阶段不重复判定对齐或视觉丢失。等待确认时允许保高回访最后确认位置 |
| 故障复位 | 退出自动档、确认落地上锁，再按现行流程用两次 SA 低→高→低恢复待命 |
| 实飞记录 | 每轮独立保存任务日志、K230 MJPEG 及帧时间表、雷达 MCAP 和 PX4 ULog。核对录制就绪和数据增量。地标基线实飞留有 ULog、任务日志及高度和电压 CSV |

任务参数用 [API](../docs/API.kmsgh) 和对应任务文件核对。遥控联锁、故障接管和联录要求见[安全说明](../docs/SAFETY.md)及[协作规范](../AGENT.md)。

## 回归

```bash
./kamome check missions/hover.kmgr
./kamome check missions/landmark.kmgr
.venv-px4/bin/python -m unittest discover -s tests
PYTHONPATH="$PWD/taskmgr:$PWD/temp/visionlib" \
    .venv-px4/bin/python -m unittest discover -s Experiment/landmark/search -p 'test_*.py'
./ptaskmgr --model missions/hover.kmgr
GZ_IP=127.0.0.1 PYTHONPATH="$PWD/temp/visionlib" ./ptaskmgr --sitl missions/landmark.kmgr
```

[二维码接续 T 形地标实验](../Experiment/preEX/QR-T/README.md)已通过 Gazebo 两段起降验证，实机验收待完成。

## 历史参考

提交 `afc3222` 的基础起降实飞完成 0.8 m 起飞、连续定高 3.02 秒及落地上锁。当时由 PX4 相对高度闭环定高。原始文件摘要保存在 [baseline.sha256](baseline.sha256)，对应[历史验收日志](../logs/261210/README.md)。

```bash
while read -r sum file; do
    git show "afc3222:$file" | sha256sum -c <(printf '%s  -\n' "$sum") || exit 1
done < missions/baseline.sha256
```
