# KAMOME 协作规范

本文件补充 README.md。操作前先读 README.md、AGENT.md 和 PROC.md。项目选型、操作边界和验收条件以 README.md 与用户明确指示为准。发现冲突时，先指出具体冲突。项目首页只保留概览和入口。设计决策写入 docs/ARCHITECTURE.md，联锁与操作风险同步到 docs/SAFETY.md。

## 本机与 Orin 的分工

- 笔记本的 `~/uav` 用于 PX4 SITL、Gazebo、QGroundControl 和本机诊断。启动仿真时，先执行 `source ~/uav/.venv-px4/bin/activate`，进入 `~/uav/third_party/PX4-Autopilot` 后运行 `make px4_sitl gz_x500`。QGroundControl 位于 `downloads/QGroundControl-x86_64.AppImage`。
- Orin Nano 的 `~/uav` 用于板上算法与通信开发。按 [SSH 选路](setup/remote/README.md) 登录 Jetson 后，执行 `source ~/uav/ros_ws/install/setup.bash` 和 `source ~/uav/.venv/bin/activate`。Livox SDK2 源码在 `third_party/Livox-SDK2/`，ROS 驱动源码在 `ros_ws/src/livox_ros_driver2/`。
- 板上软件验收可检查 CUDA、MAVLink 软件回环、ROS 2 本地消息和 Livox 驱动加载。Jetson 与 NxtPX4 V2 使用 USB MAVLink，按软件文档核对 CDC ACM 串口。项目接线统一为飞控 PCB 丝印 CH5–CH8 对应 DJI M1–M4。QGC 的 MAIN 是逻辑输出号。项目已将飞控控制分配中的 Motor 1–4 排成 DJI M1–M4 顺序。调整编号时连同位置、转向和输出功能一起核对。写入 PWM 参数或更新固件前核对 [硬件文档的实测映射](docs/HARDWARE.md#nxtpx4-v2-与-m100-的输出映射)。MID-360 接入后验收实际点云。K230 下视相机的取流配置见软件文档。

## 环境复建与版本控制

- 两端按 [环境复建手册](docs/REBUILD.md) 从同一提交搭建。更新第三方依赖时同步维护 `setup/versions.env`。现场地址、SSH 密钥、实物 Flash、厂商安装包、生成目录和原始日志保留在各自设备。经整理的公开验收证据放在仓库 `logs/`。

## 交付前同步文档
- Taskmgr 只执行采用函数调用语法的 `.kmgr` 文件，不兼容旧写法。EXn 以扩展 `.kmgr` 命令为目标。按[任务命令规范](docs/ARCHITECTURE.md#任务命令规范)设计单一功能的函数，按[实验索引](Experiment/README.md)区分候选与已验收接口。维护 [API.kmsgh](docs/API.kmsgh) 时核对解释器、执行行为和示例，明确标注尚未支持的语法。

- 从 EX5 起，按 [preEX 流程](Experiment/preEX/README.md) 保存通过 Gazebo 验收的版本、证据和 Jetson 部署步骤。无需等待实机即可继续后续实验的计划与仿真。实机通过后移入 Experiment 对应编号目录。

- 每轮任务结束前主动检查受影响的技术文档、运行入口和进度记录，随实现一起更新。硬件连接、供电与台架验证写入 `docs/HARDWARE.md`。软件部署、启动命令、接口、参数和测试方法写入 `docs/SOFTWARE.md`。阶段成果与遗留事项写入 `PROC.md`。
- 用实际验证结果区分已完成的测试与待验证的场景。核对命令、路径和参数与当前实现一致，复查临时文件归档以及文档中的本地配置信息，再向用户交付。

## 进度记录与清理

- 先与用户明确任务边界和验收方法，按确认范围实施并交付审阅。开工前把任务记入 PROC.md 的 DOING，验收通过后合并到对应的 DONE 条目。
- 在实际执行的设备上使用项目根目录的 `temp/` 存放临时下载、脚本、测试输出和构建中转文件。同类任务共用该目录，按任务命名文件。
- 阶段结束后递归复查项目根目录及子目录中的文档、脚本、日志、安装包和阶段性交付物。逐项确认是否仍服务于当前开发或验收，并检查是否被现行文档、入口或工具引用。旧文档中对其配套脚本的引用只在该历史资料内部有效。
- 整个目录都属于已结束阶段时，将目录及其文档、配套脚本和校验文件一起移入 `TRASH/`。当前目录中混有过期资料时，只归档对应文件。历史环境说明、已用完的安装脚本、旧版本工具、阶段性日志和长期空置的目录均纳入检查。归档保留原相对路径，便于查阅或恢复。
- 保留当前使用的工具、依赖、配置和原始测试数据，包括 Orin 的 `.venv/` 与 `ros_ws/install/`、本机 PX4 构建和实际飞行 ULog。第三方仓库的跟踪文件随其依赖一起管理，清理前核对 Git 状态。
- 归档后检查现行文档和运行入口，修正仍指向旧路径的说明，并验证常用环境可加载。已归档的内容及其位置记入 PROC.md。
- `TRASH/` 与 `temp/` 已列入项目根目录的 Git 忽略规则。提交前检查暂存区，确保其中没有这两个目录的文件。
