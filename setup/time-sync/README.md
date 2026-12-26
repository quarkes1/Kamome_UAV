# Jetson 校时

Jetson 优先通过系统 NTP 校时。先在板端用 `timedatectl timesync-status` 检查是否收到回复。若公共 NTP 不可达，可从已同步的开发机经 USB 写入时间。校时只解决日历时间与日志对照，传感器采样仍需[独立连续时基](../../Experiment/EX3/README.md)。

**不要在控制或采集过程中跳变系统时间。** 2026 年 12 月 20 日，Jetson 完全断电后曾回到 1970 年，手动同步后软重启能保时。是否有可靠的 RTC 后备供电，仍需完全断电一段时间再验证。

## 手动校时

开发机需已获 NTP 同步，并在 `config/local.env` 中保存 SSH 主机和私钥路径。先核验主机密钥，确认 Jetson 账号能非交互使用 sudo，再从开发机仓库根目录运行以下命令。

```bash
bash setup/time-sync/sync-from-host.sh
```

脚本在读取飞控心跳前后各检查一次 Taskmgr，要求服务空闲、串口空闲且 PX4 已上锁。整秒差超过 1 s 才调整系统时间。随后它更新 systemd 的磁盘时间下界，检测到内核选用的启动 RTC 时也会写入 UTC。手动校时不会改变 NTP 同步标识。

核对输出中的校时前后时间、RTC 和磁盘记录。若提示未找到启动 RTC，磁盘时间只能给出下次启动的最早可能时间，无法补算关机时长。

## USB 启动校时

开发机从仓库根目录执行 `bash setup/time-sync/install.sh`，安装当前用户的 `kamome-clock.timer`，在用户服务运行期间约每 45 秒检查一次直连 USB。用 `systemctl --user list-timers kamome-clock.timer` 和 `journalctl --user -u kamome-clock.service` 排查。停用时执行 `systemctl --user disable --now kamome-clock.timer`。

定时器仅在 Jetson 启动前 240 秒、当前启动没有 USB 或网络同步记录时尝试。开发机必须已获 NTP 同步，SSH 主机密钥已核验，Taskmgr 待命，飞控串口空闲且心跳显示上锁。检查条件与手动方式相同。成功后写入 `/run/kamome-host-clock`，重启后标记清空。串口忙等情况会跳过本次，启动窗口外可在安全待命时手动执行上述校时命令。

已加载任务、串口忙或 USB 不可达时会跳过本次校时。启动窗口结束后，可在安全待命时执行手动校时。若没有开发机，另查网络授时和 RTC 状态。[systemd-timesyncd 手册](https://www.freedesktop.org/software/systemd/man/latest/systemd-timesyncd.service.html)
