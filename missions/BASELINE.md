# Kamome 飞行开发基线

**2026-12-25 最新基线**。以二维码接续 T 形地标的成功实飞，以及单独的超时返航实飞，冻结当前导航和视觉降落行为。[验收记录](../logs/261225/vision-flight/README.md)

| 能力 | 标准入口 | 当前基线 |
|---|---|---|
| 基础起降 | [hover.kmgr](hover.kmgr) | 0.8 m 自动起飞、保持 3 s、PX4 降落及落地上锁 |
| 自主搜寻 | [landmark.kmgr](landmark.kmgr) 或 [qr-then-landmark.kmgr](qr-then-landmark.kmgr) | 默认 4 × 5 × 3 m 隔离网场、近中心起飞、机头沿长边。机体中心限制在 3.4 × 2.4 m，水平净空门限 0.8 m。QR-T 在 1.0 m 双线扫掠，单独 T 形任务沿用 1.45 m |
| 视觉引导降落 | 同上 | 连续六帧一致后保存场地坐标。接近时允许新帧限幅修正，失标仍按已锁定坐标对齐。到位且净空有效时直接交给 PX4，下降途中不再做视觉复核。QR-T 两段均实飞通过 |
| 自主返航降落 | [qr-then-landmark.kmgr](qr-then-landmark.kmgr) | 未找到目标累计达到 120 s 时，保高返回整轮最初起飞点，满足净空和到位条件后降落上锁。路径受阻按现有联锁处置 |
| 自动复飞 | 同上 | 首段正常目标降落上锁后连续停留至少 2 s，一次性自动解锁并开始 T 形搜索。保持首段遥控许可，无需再拨 SA 或 SD |
| 定位与联录 | Taskmgr `flight` 工作流 | FAST-LIO2 提供水平定位和相对高度，PX4 提供设定点坐标与短时垂速，ToF 用于对照。每轮分别保存相机原始录像、帧表、雷达 MCAP、任务日志与 ULog |

本页记录实飞验证的任务行为。两段实验作为标准复现脚本保留。可独立组合的签名见 [API.kmsgh](../docs/API.kmsgh)，视觉能力的拆分见[基础指令设计](../docs/VISION-API.md)。

QR-T 实飞验证了第二段自行搜索 T。缓存坐标优先直飞 T、扫掠航点耗尽提前返航的证据来自 Gazebo。两次实飞的落点尚未独立尺测。任意新视觉目标的换模接入按[模型契约设计](../docs/VISION-API.md)另行验收。

基础起降和单独 T 形地标任务的历史实飞仍是回归依据。2026-12-24 的 T 形地标实飞使用当时的 0.8 m 复核策略。[历史 T 形验收](../logs/261224/search/success-e450/README.md) · [基础实飞](../logs/261210/README.md)

## 回归

```bash
./kamome check missions/hover.kmgr
./kamome check missions/landmark.kmgr
./kamome check missions/qr-then-landmark.kmgr
.venv-px4/bin/python -m unittest discover -s tests
PYTHONPATH="$PWD/taskmgr:$PWD/temp/visionlib" \
    .venv-px4/bin/python -m unittest discover -s Experiment/landmark/search -p 'test_*.py'
./ptaskmgr --model missions/hover.kmgr
```

视觉 Gazebo、锁定后断帧和返航分支命令见 [QR-T 验证说明](../Experiment/preEX/QR-T/README.md)。实机发布流程见[任务脚本](README.md)和[安全说明](../docs/SAFETY.md)。软件默认 `bench`，机载实飞配置为 `flight`。

## 历史基线校验

提交 `afc3222` 的基础起降实飞完成 0.8 m 起飞、连续定高 3.02 秒及落地上锁。当时由 PX4 相对高度闭环定高。原始摘要保存在 [baseline.sha256](baseline.sha256)。

```bash
while read -r sum file; do
    git show "afc3222:$file" | sha256sum -c <(printf '%s  -\n' "$sum") || exit 1
done < missions/baseline.sha256
```
