# Jetson 校时

Jetson 保留系统原有的 NTP 服务。公共 NTP 不可达时，可通过 USB 网络和已同步的开发机校时。开发机在项目根目录运行以下命令。

```bash
bash setup/time-sync/sync-from-host.sh
```

脚本使用本机 `config/local.env` 的 SSH 主机、私钥和已核验的主机密钥。Jetson 的账号需要能以非交互方式使用 sudo。脚本在整机上锁待命时执行，避免系统时钟跳变影响运行中的传感器任务。它将可信的开发机 UTC 时间写入 Jetson 系统时钟、启动 RTC 及 systemd 的磁盘时间下界。它不会把手动校时伪装成 NTP 同步。

查看输出中的 Jetson 时间、RTC 及磁盘时间下界，并和开发机当前时间比较。确认彻底断电一段时间后启动的 RTC 仍接近当前时间，才能证明 RTC 后备供电有效。缺少 RTC 后备供电及网络 NTP 时，磁盘记录提供启动时间下界，无法补算设备关闭期间经过的时间。此时可在新的离线会话开始前再次运行脚本。

通过 `timedatectl timesync-status` 检查 Jetson 外部 NTP 是否收到回复。来源说明见 [systemd-timesyncd 手册](https://www.freedesktop.org/software/systemd/man/latest/systemd-timesyncd.service.html)。

## USB 启动校时

开发机从仓库根目录执行 `bash setup/time-sync/install.sh`，安装当前用户的 `kamome-clock.timer`，在用户服务运行期间约每 45 秒检查一次直连 USB。用 `systemctl --user list-timers kamome-clock.timer` 和 `journalctl --user -u kamome-clock.service` 排查。停用时执行 `systemctl --user disable --now kamome-clock.timer`。

仅在 Jetson 启动前 240 秒、当前启动没有 USB 或网络同步记录时尝试。开发机必须已获 NTP 同步，SSH 主机密钥已核验，Taskmgr 待命，飞控串口空闲且心跳显示上锁。先后两次检查调度状态。只有整秒差超过 1 秒才跳变系统时间。成功后写入 /run/kamome-host-clock，重启后标记清空。串口忙等情况会跳过本次，启动窗口外可在安全待命时手动执行上述校时命令。

该方法用于日志和日历时间，受 SSH 时延与设备时钟漂移影响。传感器融合仍应独立核对采样时间戳和各设备时基。

2026-12-20 曾在完全断电后读到 1970 年，手动同步后重启恢复。软重启不能验证 RTC 掉电保持。已加载任务时 USB 校时会跳过，断网独立启动需另查时钟。禁止在控制中跳变系统时间。
