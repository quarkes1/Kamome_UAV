# 跨网 SSH

Jetson 通过手机热点上网，调试机可以连接另一网络。两端在同一 Tailscale 私有网络注册，使用原 OpenSSH 用户和密钥，沿用 USB 已验证的主机指纹。无需将 SSH、MAVLink 或 ROS 端口映射到公网。此通道只供调试，遥控与失联保护独立运行。

1. Jetson Ubuntu 24.04 在项目根目录执行 `bash setup/remote/install-jetson.sh`，然后执行 `sudo tailscale up --hostname=kamome-jetson --accept-dns=false --accept-routes=false --ssh=false`。保留原 OpenSSH 服务。
2. amd64 调试机运行 `bash setup/remote/install-client.sh`，安装用户态守护进程，再执行 `setup/remote/ts up --hostname=kamome-debug --accept-dns=false --accept-routes=false --shields-up`。两台设备分别通过官方网页登录。登录链接和设备密钥不进入版本库。
3. 在 Jetson 用 `tailscale ip -4` 查看私网地址，核对管理后台的设备身份。调试机运行 `bash setup/remote/ssh-config.sh 地址`。已有 SSH 配置需保留，避免覆盖。客户端通过 `setup/remote/connect` 选路。开发机需安装 netcat-openbsd，在已忽略的 `config/local.env` 设置 JETSON_LAN_IP 和 JETSON_WLAN_MAC，分别对应 Jetson 无线网卡的 IPv4 地址和 MAC。用 `ssh kamome-jetson` 验证。
4. 使用 `TASKMGR_LINK=tailscale ./kamome status` 强制跨网，`TASKMGR_LINK=usb ./kamome status` 强制 USB。默认优先同网 Wi-Fi，其次 USB，最后 Tailscale。用 `TASKMGR_LINK=lan ./kamome status` 强制局域网。优先使用本机邻居表中匹配 MAC 的地址，再尝试保存的地址。热点重新分配地址且邻居表没有记录时需更新地址。只在 SSH 握手前选择链路，主机指纹错误时中止，已发出的命令不会跨链路重试。调试界面仍只监听本地回环。组网中断时不要以远程 SSH 代替遥控接管。

在管理后台将访问权限限制为指定调试机到 Jetson 的 TCP 22。没有明确许可时不更改共享网络的访问策略。参考 [Tailscale 连接机制](https://tailscale.com/kb/1257/connection-types)和[官方软件包](https://pkgs.tailscale.com/stable/)。

### 本机链路验收

断开笔记本 USB 网络接口后，手机热点与校园网之间能通过 Tailscale 直连探测，但 SSH 建连超时。当前调试机给用户服务增加了 `~/.config/systemd/user/kamome-tailscale.service.d/relay.conf`，内容如下。

```ini
[Service]
Environment=TS_DEBUG_ALWAYS_USE_DERP=true
```

改动后执行 `systemctl --user daemon-reload && systemctl --user restart kamome-tailscale`。这是 1.106.6 的调试选项，升级时须复测。经香港 DERP 实测 SSH、Taskmgr 状态与健康查询成功。中继有明显延迟，仅供维护。其他客户端需单独授权并配置 SSH 密钥。
