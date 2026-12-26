# T 形地标 · 单段搜索与降落

[单段任务](../../../missions/landmark.kmgr)允许起飞时目标在画面外。飞机沿预定路径搜索，锁定后保存场地坐标，接近时即使丢帧也能继续对齐。

[12 月 24 日单段实飞](../../../logs/261224/search/success-e450/README.md)在下降到约 0.8 m 后复核目标。下文描述的直接交接策略已在 [QR-T 两段实飞](../../../logs/261225/vision-flight/README.md)中通过，单段仍待复验。

## 轨迹和识别

本实验在 1.45 m 搜索。以起飞点为原点，初始机头为前向，右侧为右向。默认场地是 4 × 5 × 3 m 隔离网场，从近中心起飞，机头沿 5 m 长边。

| 阶段 | 控制器如何处理 | 转入下一阶段的条件 |
|---|---|---|
| 搜索 `search` | 从中心依次扫过前左、前右、后右、后左，再回中心。角点前后 ±1.50 m、左右 ±1.02 m，参考速度上限 0.25 m/s | 连续六帧一致后保存目标中心和航向，进入对齐 |
| 对齐 `align` | 参考速度上限 0.18 m/s，进入目标 0.30 m 内才调整航向。一致新帧可微调，中心距首次锁定点最多 0.08 m | 水平误差 < 45 mm 且下方检查通过时直接交给 PX4。超过 22 s 未到位则重捕 |
| 重捕 `recover` | 保持高度和航向，以最高 0.10 m/s 回访最后的目标。进入 0.08 m 内后等 0.6 s，再在半径 0.15 m 内局部搜索 | 再次连续确认六帧后回到对齐。下方检查失效则请求接管 |
| 降落 `land` | Taskmgr 请求 PX4 自主降落，停止视觉修正 | 同时收到落地与上锁反馈才确认完成 |

[轨迹控制器](pattern.py)要求机体中心和目标均在前后 ±1.70 m、左右 ±1.20 m 的开区间内。边界外的候选不参与锁定。交接只检查水平位置和下方净空，没有航向误差门限。45 mm 不能用作实际落点精度。

### 一帧图像怎样成为有效观测

[相机线程](live_camera.py)异步请求 K230 JPEG，剔除重复内容，把画面缩至 960 × 540 并旋转 180°。[识别器](marker.py)按当前相对高度估算练习本尺寸，再检查封面、横杠和竖杆的对比度。多个合格目标或方向不明确时不输出位置。图像比例和安装偏移来自[台架初测](../../../docs/HARDWARE.md#双框偏移初测)。

投影使用 PX4 水平位置、航向和 FAST-LIO2 相对高度。拍摄位姿须在 100 ms 内，控制端只接纳帧龄小于 150 ms 的快照，横滚和俯仰均须小于 8°。帧龄从发出请求算起，未与曝光做硬件同步。相邻观测的位置、航向、时间间隔若分别超过 0.08 m、0.14 rad、0.22 s 中任一门限，重新累计。重复时间戳不增加计数。

### 路径受阻和搜索超时

[FlatRoute](flat_route.py)检查点云时效、相对高度和移动方向的水平回波。主动搜索时若前向净空小于 0.8 m，且反向有可信回波、净空至少 0.8 m，机体保高保向，以最高 0.15 m/s 后退，参考距离 0.35 m。退让后跳过受阻扫掠点。反向不安全、退让目标越界、点云失效或后退超过 6 s 时请求接管。对齐与返航阶段不能依赖这种退让。

单段任务的扫掠、退让、对齐和重捕共用 60 s，重新发现地标不会重置预算。超时后锁定当时位置、高度和航向。脚本中的 `flat_site` 表示现场已确认全区可落地。还需下方检查通过，并在 5 s 内达到连续 1 s 的稳定状态，才能由 PX4 就地降落。未声明场地、检查失败或不能稳定时进入 `takeover`，飞手按[现场流程](../../../docs/SAFETY.md#上电与交接)接管。

## 降落诊断

先按同一 `run` 和 Jetson 单调秒对齐 Taskmgr、定高 CSV、相机帧表及 ULog。看第一次异常前后的阶段变化，再检查 `VERTICAL` 和电压记录。交接要查 `land` 及飞控实际模式，结束要查触地和上锁。录像与控制快照独立采样，离线检出不能证明在线采用了同一帧。

| 字段 | 如何判读 |
|---|---|
| `vision=no_observation` | 查 `camera` 区分缺帧、超龄、姿态或位姿不合格，以及没有唯一候选 |
| `camera=stale_frame/duplicate` | 有效时窗内没有样本，最近跳过的 JPEG 内容重复。`age_ms` 从请求算起，缺样本时为 `na` |
| `using_lock`、`stale_using_lock` | 正沿已锁定坐标对齐。后者说明新快照超龄，两者都不会单独触发重捕 |
| `target_gate` | 新候选与目标相差至少 0.12 m 或 0.18 rad，拒绝这次修正 |
| `target_bounds`、`sequence_reset` | 目标越界，或相邻观测不一致需要重新计数 |
| `phase_timeout` | 对齐超过 22 s，检查是否从 `align` 转到 `recover` |

[任务日志字段](../../../docs/SOFTWARE.md#任务日志)可区分现行高度包线与历史高度差保护。

## 复现

从开发机仓库根目录执行。按[复建手册](../../../docs/REBUILD.md)准备 NumPy、OpenCV 和项目联锁版 PX4 SITL。单元测试及 20 个合成地标场景均不连接实物。

```bash
export PYTHONPATH="$PWD/taskmgr:$PWD/temp/visionlib"
.venv-px4/bin/python -m unittest discover -s Experiment/landmark/search -p 'test_*.py'
.venv-px4/bin/python Experiment/landmark/search/blind_test.py
```

以下场景逐一使用仿真实例 4。`takeover` 注入近距障碍并模拟 SD 回低，`retreat` 检查退让和移除受阻航点，`height-drift` 注入高度漂移。`recovery` 与 `in-place` 沿用旧场景名，分别在开始对齐后遮挡 2 s 和持续遮挡。现行代码允许使用已锁定坐标继续降落，因此持续遮挡未必触发超时。无目标的超时分支另由[单元测试](test_search.py)检查。

```bash
for scenario in takeover retreat height-drift recovery in-place; do
  GZ_IP=127.0.0.1 PYTHONPATH="$PWD/temp/visionlib" KAMOME_LANDMARK_SITL="$scenario" \
    ./ptaskmgr --sitl missions/landmark.kmgr
done
```

合成场景未完整模拟镜头畸变、曝光、传输延迟、机体倾斜和桨风。实飞前另查[传感器联录](../../../docs/SOFTWARE.md#px4-ulog-与传感器联录)。

## 只读采集

[capture.sh](capture.sh)依赖已运行的传感器发布者，不启动飞行。预热后用 `first-ready` 标记分析起点，结束后用 [audit.py](audit.py)核对时间覆盖。离线 [observe.py](observe.py) 依次接收录像目录、[对时脚本](../align.py)输出的 `aligned.csv` 和新 JSONL 路径。事件分为未见、候选、锁定、跟踪和丢失，缺测距时不计算位置。

历史脚本 [run-sim.sh](run-sim.sh)会组装 EX6 副本。`landmark_probe` 只在配套补丁中注册，现行服务无法启动。旧脚本、地面采集和仿真结果见[12 月 23 日记录](../../../logs/261223/search/README.md#当日的地面联测与仿真)。
