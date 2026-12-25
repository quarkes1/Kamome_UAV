# Taskmgr

Taskmgr 是 KAMOME 唯一的上层任务调度中心。Jetson 用户服务开机加载已发布的[任务脚本](../missions/README.md)。仅接受函数调用语法的 `.kmgr` 文件。升级后旧语法任务无法启动，需重新发布。无脚本时空闲，有失败标记时暂停。每次运行一个任务。调试机通过 SSH 访问用户私有套接字。

## 已验收任务

标准入口包括 [hover.kmgr](../missions/hover.kmgr)、[landmark.kmgr](../missions/landmark.kmgr) 及 [qr-then-landmark.kmgr](../missions/qr-then-landmark.kmgr)。最新实飞基线已验证自主搜寻、锁定坐标直接降落、两段自动复飞以及超时返航降落。[实飞记录](../logs/261225/vision-flight/README.md) · [视觉适配器接口](../docs/VISION-API.md)。日常发布使用原脚本，现场条件及超时行为见[任务说明](../missions/README.md#已验收入口)。每轮实飞单独开启相机与雷达联录，并核验 ULog。任务调用使用 [.kmgr 命令参考](../docs/API.kmsgh)。

## 部署

两端按[复建手册](../docs/REBUILD.md)准备相同版本。Jetson 在没有运行任务时执行以下命令。安装脚本会重启服务，且需要能以 `sudo -n` 执行 `loginctl enable-linger`。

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

## 其他入口

- `bash taskmgr/ctl web` 建立本机隧道，用浏览器打开 http://127.0.0.1:8765/ 。Ctrl+C 关闭隧道，机载任务继续按原状态运行。
- `TASKMGR_WIFI="$JETSON_WIFI_IP" bash taskmgr/ctl status` 使用事先设置的板端无线地址，沿用 USB 主机密钥校验。
- `bash taskmgr/ctl start mid360` 需要先完成[雷达接线与配置](../docs/SOFTWARE.md#mid-360-数据采集)。检查点云和 IMU 时间戳持续更新，再按本次 run 值停止。不要同时启动独立驱动。

自检通过只说明任务进程在持续报告状态。[任务脚本](../missions/README.md)通过 CLI 发布，SDK 与 MCP 仍在规划中。

## 整机数据健康

在开发机运行 `bash taskmgr/ctl health`，或运行 `bash taskmgr/ctl web` 打开设备数据面板。普通 `status` 只查调度状态。健康查询使用 SSH 隧道内的 `GET /health`，多个请求共享短时缓存，采样不占用任务名额。

- 飞控通过 Jetson 的项目虚拟环境被动采样约 2.5 秒，不发送 MAVLink 指令。检查 PX4 心跳、上锁与模式、IMU、姿态、气压、遥控通道、电压、下视距离及 MAIN 5–8 指令。只核对收到的通道数值，未验证无线链路质量。维护或飞行前关闭面板，等采样结束并确认串口释放。若其他进程已持有串口则跳过。此策略不能防止另一个不遵循互斥约定的进程在采样中途接入。
- 相机检查本机 MJPEG 连续两帧的 JPEG 边界，不保存图像。雷达未启动显示待命，运行期间显示点云与 IMU 的有效消息频率。系统时间标识本次启动的校时来源，详见[校时说明](../setup/time-sync/README.md)。
- `ok` 表示收到符合检查条件的数据，`warn` 表示告警或缺少数据，`busy` 表示设备占用，`idle` 表示未采集，`info` 仅展示读数。以上结果不能代替飞行预检。

## 自动任务状态

运行中的 mission 由板端独占飞控与雷达。QR-T 单次任务只在明确发布后启动，服务重启和完成后均须重新发布。此时 health 返回任务进程报告，不启动独立串口采样。running 只代表进程在更新，需另查 detail 中的等待条件、上锁状态和传感器状态。任务阶段变化写入用户服务日志。用 `./kamome watch` 查看实时状态和最近一轮起降时刻。失败暂停跨服务重启保留，按[双次 SA 恢复](../missions/README.md#任务失败后的遥控恢复)处理。正常任务具备真实爬升能力。已通过[自动起降实机验收](../logs/261210/README.md)。使用前核对[安全条件](../docs/SAFETY.md)。只有确认已上锁并隔离动力后，才可停止任务并执行 `./kamome clear` 撤销下次加载。

任务可选用 `KAMOME_ULOG_DIR` 录制 PX4 ULog。该功能使用飞行进程的既有串口，录制就绪纳入交接前检查。ToF 仅显示和记录。见[联录配置](../docs/SOFTWARE.md#px4-ulog-与传感器联录)。

若用户日志为空，Jetson 上可用 `sudo journalctl -b _SYSTEMD_USER_UNIT=taskmgr.service` 查看本次开机记录。该记录无法替代独立飞行数据记录器。

软件默认 `KAMOME_MISSION_PROFILE=bench`，板端用户服务配置保存在 `~/.config/systemd/user/taskmgr.service.d/profile.conf`。2026-12-20 拆桨复测后已在动力隔离下切至 `flight`。每次操作前检查状态中的 profile，见[机载测试配置](../missions/README.md#机载测试配置)。

已安装[远程连接配置](../setup/remote/README.md)时，开发机默认按同网 Wi-Fi、USB、Tailscale 依次选择可达链路。显式指定 TASKMGR_WIFI 仍可直连给定地址。
