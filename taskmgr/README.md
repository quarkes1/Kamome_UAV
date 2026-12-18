# Taskmgr

Taskmgr 是 KAMOME 唯一的上层任务调度中心。Jetson 用户服务开机进入待命，当前每次运行一个任务。调试机通过 SSH 访问用户私有套接字。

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

确认返回 `idle`。旧编号不能停止新的任务。若出现错误，查看状态中的 `error`、`events` 和 Jetson 上的 `journalctl --user -u taskmgr.service -n 50`。

## 其他入口

- `bash taskmgr/ctl web` 建立本机隧道，用浏览器打开 http://127.0.0.1:8765/ 。Ctrl+C 关闭隧道，任务仍须显式停止。
- `TASKMGR_WIFI="$JETSON_WIFI_IP" bash taskmgr/ctl status` 使用事先设置的板端无线地址，沿用 USB 主机密钥校验。
- `bash taskmgr/ctl start mid360` 需要先完成[雷达接线与配置](../docs/SOFTWARE.md#mid-360-数据采集)。检查点云和 IMU 时间戳持续更新，再按本次 run 值停止。不要同时启动独立驱动。

自检通过只说明任务进程在持续报告状态。当前服务没有飞行任务入口。[脚本、SDK 与 MCP 设计](../docs/ARCHITECTURE.md)仍在规划中。
