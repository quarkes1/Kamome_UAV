# Taskmgr 机载服务

Taskmgr 是 Jetson 上唯一的上层任务调度中心。开发机经 SSH 访问用户私有套接字，一次只能运行一个任务。发布脚本、手动交接和换任务见[任务手册](../missions/README.md)。本页用于安装、检查和排查服务。

## 先读懂状态

在开发机运行 `./kamome status`。先看 `state`，再用 `task`、`run` 和 `detail` 确认是哪一次运行、正在等待什么。

| 状态 | 含义与下一步 |
|---|---|
| `idle` | 无活动进程。查看 `mission_saved` 判断是否仍有保存的脚本 |
| `starting` | 等待首条有效更新。15 s 内未收到时服务会停止进程组 |
| `running` | 已有状态更新。等待 SA、预发送和实际爬升都可能显示此状态，靠 `detail` 区分。连续 3 s 无更新会超时 |
| `failed` | 查 `error`、最近事件及服务日志。任务失败标记跨重启保留，须先独立确认飞控状态 |

服务默认使用 `bench`，机载覆盖配置在 `~/.config/systemd/user/taskmgr.service.d/profile.conf`。2026 年 12 月 20 日实机曾切至 `flight`。每次操作以本次查询到的 `profile` 为准。[两种配置的区别](../missions/README.md#机载测试配置)

普通任务在没有失败标记时，服务启动和正常完成都会尝试加载已保存脚本。QR-T 每轮只在发布时启动。旧式逐行脚本无法通过解析，需按[现行语法](../missions/README.md#脚本格式)重新发布。

## 部署

两端按[复建手册](../docs/REBUILD.md)准备相同版本。确认飞控上锁、动力隔离且没有活动任务后，在 Jetson 执行以下命令。安装脚本会重启服务，且需要能以 `sudo -n` 执行 `loginctl enable-linger`。

```bash
cd ~/uav
bash taskmgr/install.sh
systemctl --user is-active taskmgr.service
```

## 第一次自检

确认开发机的 `config/local.env` 已设置 SSH 目标和密钥，且已核验主机密钥。以下命令在开发机执行。先查状态，只有待命时才启动自检。

```bash
cd ~/uav
bash taskmgr/ctl status
bash taskmgr/ctl start check
bash taskmgr/ctl status
```

自检会持续报告系统负载和心跳。核对返回的 `task` 是 `check`，状态进入 `running`。复制该次任务的 32 位 `run` 值后停止。

```bash
read -r -p '输入本次 run 值 ' RUN_ID
bash taskmgr/ctl stop "$RUN_ID"
bash taskmgr/ctl status
```

确认返回 `idle`。旧编号不能停止新的任务。若出现错误，查看状态中的 `error`、`events`，并在 Jetson 执行 `sudo -n journalctl -b _SYSTEMD_USER_UNIT=taskmgr.service -n 50`。

## 采集与监看

- `bash taskmgr/ctl web` 建立本机隧道，用浏览器打开 [本机面板](http://127.0.0.1:8765/)。Ctrl+C 关闭隧道，机载任务继续按原状态运行。
- `TASKMGR_WIFI="$JETSON_WIFI_IP" bash taskmgr/ctl status` 使用事先设置的板端无线地址，沿用 USB 主机密钥校验。
- `bash taskmgr/ctl start mid360` 需要先完成[雷达接线与配置](../docs/SOFTWARE.md#mid-360-数据采集)。检查点云和 IMU 时间戳持续更新，再按本次 run 值停止。不要同时启动独立驱动。
- `bash taskmgr/ctl start lio` 同时启动雷达和 FAST-LIO2，先完成 [EX3 构建](../Experiment/EX3/README.md)。用 `./kamome watch -lidar` 查看实时地图。关闭浏览器不会停止定位。

## 整机数据健康

在开发机运行 `bash taskmgr/ctl health`，或运行 `bash taskmgr/ctl web` 打开设备数据面板。普通 `status` 只查调度状态。健康查询使用 SSH 隧道内的 `GET /health`，多个请求共享短时缓存，采样不占用任务名额。

- 飞控通过 Jetson 的项目虚拟环境被动采样约 2.5 秒，不发送 MAVLink 指令。检查 PX4 心跳、上锁与模式、IMU、姿态、气压、遥控通道、电压、下视距离及 MAIN 5–8 指令。只核对收到的通道数值，未验证无线链路质量。维护或飞行前关闭面板，等采样结束并确认串口释放。若其他进程已持有串口则跳过。此策略不能防止另一个不遵循互斥约定的进程在采样中途接入。
- 相机检查本机 MJPEG 连续两帧的 JPEG 边界，不保存图像。雷达未启动显示待命，运行期间显示点云与 IMU 的有效消息频率。系统时间标识本次启动的校时来源，详见[校时说明](../setup/time-sync/README.md)。
- `ok` 表示收到符合检查条件的数据，`warn` 表示告警或缺少数据，`busy` 表示设备占用，`idle` 表示未采集，`info` 仅展示读数。以上结果不能代替飞行预检。

## 自动任务状态

飞行任务独占串口和雷达，`health` 此时复用任务进程的遥测。用 `./kamome watch` 跟踪实时提示。服务内存只保留最近 40 条事件，重启即清空。查看带日期的记录时，在 Jetson 执行以下命令。

```bash
sudo -n journalctl -b _SYSTEMD_USER_UNIT=taskmgr.service -o short-iso-precise -f
```

现场联调还要配置 [ULog 和传感器联录](../docs/SOFTWARE.md#px4-ulog-与传感器联录)。设置 `KAMOME_ULOG_DIR` 后，飞行进程通过原串口接收飞控日志，交接前检查录制是否就绪。服务日志无法替代独立飞行记录。

出现故障先按[双次 SA 恢复](../missions/README.md#任务失败后的遥控恢复)核实状态。确认落地上锁、隔离动力后才能停止任务或用 `./kamome clear` 撤销后续加载。切换调试链路时按[SSH 选路](../setup/remote/README.md)核对同一 `run`，无需重新启动。
