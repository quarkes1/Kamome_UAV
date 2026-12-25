# KAMOME 实验索引

每项实验都应说明要验证或新增哪些[基础指令](../docs/ARCHITECTURE.md#任务命令规范)，以及这些指令能在哪些其他任务中复用。先定义输入、输出、完成条件和失败行为，再写组合脚本。整轮实验保留为任务脚本和验收用例。基础签名及实现状态记录在 [API.kmsgh](../docs/API.kmsgh)，分别核验各条指令和组合流程。

Gazebo 验收通过后进入实机测试阶段，冻结版本和证据留在 [preEX](preEX/README.md)。实机通过后将验收结果同步到本索引。

当前实机基线新增锁定坐标视觉降落、自动复飞、T 形地标自主搜寻及超时返航。[开发基线](../missions/BASELINE.md) · [实飞日志](../logs/261210/README.md) · [操作与常用命令](../README.md)

| 实验 | 已验证 | 待验证 |
|---|---|---|
| [EX1](EX1/README.md) | 隔离电调的实物姿态同步、Gazebo 虚拟闭环起降 | EX1 虚拟横移时的高度保持 |
| [EX2](EX2/README.md) | 拆桨台架的实体 PWM、四电机响应、Gazebo 虚拟起降，以及独立雷达采集 | 当前任务脚本在 EX2 专用固件上的回归 |
| [EX3](EX3/README.md) | FAST-LIO2 独立静态采样、机架静止时的人员横穿对照 | 已知位移、回原点误差和外参 |
| [EX4](EX4/README.md) | PX4 水平融合、旧版 Gazebo 断流降落、现版实机自动起降、.kmgr 本机 Gazebo 起降流程 | Gazebo 估高偏差、独立测高和落点测量、实机失联接管 |
| [EX5](preEX/EX5/README.md) | 本机 Gazebo 四向平移、偏航、遇阻跳过及提前停止；Jetson 实飞四向和平面方形路线 | 低凳遇阻停止未通过，避障复飞暂停 |
| [EX6](preEX/EX6/README.md) | 原地变高 Gazebo 闭环、点云预览及回放 | 0.8 → 1.6 → 0.8 m 原地升降实机待验，绕行暂停 |
| [T 形地标](landmark/search/README.md) | 3.4 × 2.4 m 网场搜索、锁定和重捕、FAST-LIO2 定高、0.8 m 交接、定点降落和上锁。标准入口为 [landmark.kmgr](../missions/landmark.kmgr) | 独立量测落点与航向误差、最新版成功飞行的雷达相机联录、实机搜索超时分支 |

EX1、EX2 的测试固件和恢复脚本仅适用于对应试验与备份。复现时先核对[复建环境](../docs/REBUILD.md)和[安全条件](../docs/SAFETY.md)，释放 Taskmgr 占用的飞控串口和雷达。

[二维码与 T 形地标两段起降](preEX/QR-T/README.md)已完成实飞验收。第二段缓存目标直飞、航点耗尽提前返航的验证范围见[验收记录](../logs/261225/vision-flight/README.md)。新目标模型的接入设计见[视觉接口](../docs/VISION-API.md)。
