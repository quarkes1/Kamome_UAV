# KAMOME 实验索引

每项实验都应说明要新增或完善哪些 [.kmgr 命令](../docs/ARCHITECTURE.md#任务命令规范)，并逐项记录验证结果。设计中的接口写入实验方案，仿真通过后随 preEX 保存签名、调用示例和测试证据。实机验收通过后，将已验证的命令及参数说明同步到 [API.kmsgh](../docs/API.kmsgh)。

从 EX5 起，Gazebo 验收通过后进入 [preEX 实机待验队列](preEX/README.md)，可继续下一项仿真。实机通过后移入本目录。

当前实机基线已完成 0.8 m 目标自动起飞、定高 3.02 秒、主动降落和上锁。[开发基线](../missions/BASELINE.md) · [实飞日志](../logs/261210/README.md) · [操作与常用命令](../README.md)

| 实验 | 已验证 | 待验证 |
|---|---|---|
| [EX1](EX1/README.md) | 隔离电调的实物姿态同步、Gazebo 虚拟闭环起降 | EX1 虚拟横移时的高度保持 |
| [EX2](EX2/README.md) | 拆桨台架的实体 PWM、四电机响应、Gazebo 虚拟起降，以及独立雷达采集 | 当前任务脚本在 EX2 专用固件上的回归 |
| [EX3](EX3/README.md) | FAST-LIO2 独立静态采样、机架静止时的人员横穿对照 | 已知位移、回原点误差和外参 |
| [EX4](EX4/README.md) | PX4 水平融合、旧版 Gazebo 断流降落、现版实机自动起降、.kmgr 本机 Gazebo 起降流程 | Gazebo 估高偏差、独立测高和落点测量、实机失联接管 |
| [EX5](preEX/EX5/README.md) | 本机 Gazebo 四向平移、偏航、遇阻跳过及提前停止；Jetson 实飞四向和平面方形路线 | 低凳遇阻停止未通过，避障复飞暂停 |
| [EX6](preEX/EX6/README.md) | 原地变高 Gazebo 闭环、点云预览及回放 | 0.8 → 1.6 → 0.8 m 原地升降实机待验，绕行暂停 |
| [T 形地标](landmark/search/README.md) | 实机巡航、锁定、重捕、视觉下降；两轮落点经飞手确认，已完成 ULog 联录 | 同轮自动降落交接、落地上锁及落点量测 |

EX1、EX2 的测试固件和恢复脚本仅适用于对应试验与备份。复现时先核对[复建环境](../docs/REBUILD.md)和[安全条件](../docs/SAFETY.md)，释放 Taskmgr 占用的飞控串口和雷达。
