# 仿真版本与实机验收

[实验索引](../README.md)按场景列出验收结论。这里保存通过仿真时的实现和证据，复现前先核对版本。

| 实验 | 复现所用代码 | 与现行任务的关系 |
|---|---|---|
| [EX5](EX5/README.md) | `ex5.sh check` 还原原航线，`check-install` 另加保护补丁 | [清场航线](../EX5/README.md)已有独立入口。低凳制动只存在于候选包 |
| [EX6](EX6/README.md) | `ex6.sh` 叠加 `runtime.patch`、`height.patch` | 独立升降的控制器和单次发布规则只适用于冻结包 |
| [QR-T](QR-T/README.md) | 当前 Taskmgr、视觉模块和配套飞控固件 | 直接使用[标准脚本](../../missions/qr-then-landmark.kmgr)，无需下方安装步骤 |

EX5、EX6 的脚本先校验各自的 `SHA256SUMS`，从 Git 提交 `afc32227a8497b0cce3ffa599b663af9a6fe8a78` 提取代码，在开发机的 `temp/EX5.*` 或 `temp/EX6.*` 中应用补丁。`check`、`sim` 均不切换当前工作分支。仿真依赖[开发机环境](../../docs/REBUILD.md)。两套记录的 `trace` 列依次为时间、航段、前向位置、右向位置、真值高度、相对航向角和 PX4 估计高度。

## 部署与回退

以下操作仅供复现 EX5、EX6 历史版本。**安装会替换 Jetson 上的 Taskmgr 并重启服务。EX5 避障和 EX6 绕行仍暂停。** 两套安装包沿用 EX4 的 ROS 环境、飞控固件和参数。

1. 确认落地上锁、动力隔离，SA、SD 低位。按[撤销流程](../../missions/README.md#发布和撤销)停止对应任务、保存并清除旧脚本。用 `./kamome status` 核对 `profile=flight`、`state=idle` 且没有已保存任务。关闭占用雷达和串口的程序。
2. 在开发机仓库根目录选择对应脚本。EX5 用 `pkg=Experiment/preEX/EX5/ex5.sh`，EX6 用 `pkg=Experiment/preEX/EX6/ex6.sh`。执行 `"$pkg" install`，记录输出中 `Rollback directory` 后的相对路径。
3. 安装和发布分开操作。恢复试验时先以 `"$pkg" hover` 检查基础起降，切换前重新满足第 1 步。现场按[上电与交接](../../docs/SAFETY.md#上电与交接)操作，保留任务日志、视频、测量结果及 `~/.local/state/kamome/maps/` 下对应的点云记录。各包的专项入口见实验页。
4. 回退前再次确认动力隔离、服务空闲且无已保存任务。把 `BACKUP` 设为第 2 步的目录，如 `temp/EX6.XXXXXXXX`，末尾不带 `/before`。执行 `"$pkg" rollback "$BACKUP"`，再核对服务状态及版本。板端回退尚待实测。

## 归档要求

从 EX5 起，仿真通过后保存任务、提交号、校验值、依赖、必要补丁和可回退的实机基线。实验页写明前置条件、复现命令、验收指标、证据位置及实机待验项。若共用步骤不适用，补充该版本的部署与回退命令。

按依赖顺序进行实机验收，等待期间可以继续后续仿真。保留未通过的场景及原始版本，改动后重新验证。编号实验通过后移入 `Experiment/EX编号/`，更新相对路径、实验索引和[项目进度](../../PROC.md)。
