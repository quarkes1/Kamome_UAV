# 飞行回归基线

## 已通过实飞验收的基础能力

2026 年 12 月 26 日，项目负责人确认以下能力已通过实飞验收，精度满足当前任务需求。后续任务直接沿用这些实现，视觉搜索、对齐、降落和返航以最近一次二维码接续 T 形地标（QR-T）实飞所用的实现为准。

| 基础能力 | 复用时保留的行为 | 脚本入口 |
|---|---|---|
| 起飞、降落和高度控制 | 按相对起飞高度爬升、变高和定高，交给 PX4 降落后确认落地上锁 | `takeoff`、`altitude_to`、`hold`、`land`、`wait_for_lock` |
| 四向移动和偏航 | 以起飞点和初始航向为参考，转向后仍使用原场地坐标 | `move_to`、`yaw_to` |
| 目标主动搜索和视觉引导降落 | 主动扫掠，锁定目标后保存坐标，短时失标仍继续对齐，到位且下方检查通过后交接降落 | `landmark_search`、`qr_then_landmark` |
| 场地边界判断、主动返航和返回起飞点 | 按场地范围检查目标与航迹。需要返航时保高返回整轮最初起飞点，复飞后仍沿用该水平原点 | 边界检查由搜索控制器执行，主动返航已用于 `qr_then_landmark` |

基础能力的验收与独立 API 的发布分开记录。封装时沿用已验收的控制逻辑，按[全局变更规则](../docs/ARCHITECTURE.md#基础能力的全局变更规则)维护。功能精度已得到现场确认，绝对高度和落点误差的数值仍需独立量测。

## 按任务追溯证据

下表按 2026 年的实飞日期列出版本差异。具体触发分支以对应日志为准。

| 证据 | 当时验证的行为 | 当前回归要点 |
|---|---|---|
| [12 月 20 日基础起降](../logs/261210/README.md) | PX4 估高为主，目标 0.8 m，连续保持 3.02 s | [hover.kmgr](hover.kmgr) 保留同一任务顺序，当前高度反馈改用 FAST-LIO2 |
| [12 月 22 日四向与正方形](../Experiment/EX5/README.md) | 四向平移、偏航和返程后落地上锁 | 检查偏航前后的航点坐标和返程误差。低凳制动另案记录 |
| [12 月 24 日单段 T](../logs/261224/search/success-e450/README.md) | 在 1.45 m 搜索，降至约 0.8 m 复核，实际在 0.845 m 交接 | [landmark.kmgr](landmark.kmgr) 保留单段搜索和 60 s 超时策略，现已改为对齐后直接交接 |
| [12 月 25 日两段及返航](../logs/261225/vision-flight/README.md) | 一轮完成两次目标降落和一次复飞，另一轮于 120.049 s 转返航 | [QR-T](qr-then-landmark.kmgr) 在 1.0 m 双线搜索。各段单独计时，超时均返回整轮最初起飞点 |

视觉任务回归时，按[搜索和交接条件](../Experiment/landmark/search/README.md#轨迹和识别)检查锁定后断帧，再按[两段任务](../Experiment/preEX/QR-T/README.md)检查复飞许可、水平原点和返航。第二段实飞自行搜到 T，缓存直飞和航点不足提前返航只有仿真证据。每轮实飞按[联录说明](../docs/SOFTWARE.md#px4-ulog-与传感器联录)留存数据。

## 回归

从仓库根目录执行。视觉测试需要 NumPy 和 OpenCV，以下示例从本机临时目录加载额外依赖。第一条命令检查 QR-T 验收清单中的六个文件，不涵盖全部运行环境。

```bash
sha256sum -c logs/261225/vision-flight/baseline.sha256
./kamome check missions/hover.kmgr
./kamome check missions/landmark.kmgr
./kamome check missions/qr-then-landmark.kmgr
.venv-px4/bin/python -m unittest discover -s tests
PYTHONPATH="$PWD/taskmgr:$PWD/temp/visionlib" \
    .venv-px4/bin/python -m unittest discover -s Experiment/landmark/search -p 'test_*.py'
./ptaskmgr --model missions/hover.kmgr
```

## 历史基线校验

用 Git 中的 `afc3222` 读取当时的代码，避免用现行文件核对旧版本。基础起降的原始摘要保存在 [baseline.sha256](baseline.sha256)。

```bash
while read -r sum file; do
    git show "afc3222:$file" | sha256sum -c <(printf '%s  -\n' "$sum") || exit 1
done < missions/baseline.sha256
```
