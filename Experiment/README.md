# KAMOME 实验索引

当前实机基线已完成 0.8 m 目标自动起飞、定高 3.02 秒、主动降落和上锁。[开发基线](../missions/BASELINE.md) · [实飞日志](../logs/261210/README.md) · [操作与常用命令](../README.md)

| 实验 | 已验证 | 待验证 |
|---|---|---|
| [EX1](EX1/README.md) | 隔离电调的实物姿态同步、Gazebo 虚拟闭环起降 | EX1 虚拟横移时的高度保持 |
| [EX2](EX2/README.md) | 拆桨台架的实体 PWM、四电机响应、Gazebo 虚拟起降，以及独立雷达采集 | 当前任务脚本在 EX2 专用固件上的回归 |
| [EX3](EX3/README.md) | FAST-LIO2 独立静态采样、机架静止时的人员横穿对照 | 已知位移、回原点误差和外参 |
| [EX4](EX4/README.md) | PX4 水平融合、旧版 Gazebo 断流降落、现版实机自动起降 | 现版 Gazebo 闭环、独立测高和落点测量、实机失联接管 |

EX1、EX2 的测试固件和恢复脚本仅适用于对应试验与备份。复现时先核对[复建环境](../docs/REBUILD.md)和[安全条件](../docs/SAFETY.md)，释放 Taskmgr 占用的飞控串口和雷达。
