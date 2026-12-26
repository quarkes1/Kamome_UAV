# 开发机如何连接 Jetson

开发机通过 `ssh kamome-jetson` 访问 Jetson 上同一个 OpenSSH 服务。装好[选路脚本](connect)后，默认依次尝试同网 Wi-Fi、直连 USB 和 Tailscale。只在 SSH 握手前选择链路，主机指纹不符时中止，已发出的命令不会换一条链路重发。远程调试无法代替遥控接管。

## 配置两端

先按[复建手册](../../docs/REBUILD.md#建立两端连接)验证 USB SSH。开发机需安装 `netcat-openbsd`，并在本地 `config/local.env` 中设置 `JETSON_LAN_IP` 和 `JETSON_WLAN_MAC`，分别填写 Jetson 无线网卡的 IPv4 地址和 MAC。脚本优先尝试邻居表中匹配 MAC 的地址，再尝试保存的地址。热点重新分配地址且邻居表无记录时，更新保存值。

需要跨网访问时，将两端注册到同一个 Tailscale 私网。仍使用原 OpenSSH 用户、密钥和已经核验的 USB 主机指纹，无需将 SSH、ROS 或 MAVLink 端口映射到公网。

**Jetson** 在项目根目录安装系统服务并按登录提示授权。

```bash
bash setup/remote/install-jetson.sh
sudo tailscale up --hostname=kamome-jetson --accept-dns=false --accept-routes=false --ssh=false
tailscale ip -4
```

**开发机** 在项目根目录安装用户态客户端。核对管理后台设备身份，把上一步查到的 Jetson 私网地址赋给 `PEER`。

```bash
bash setup/remote/install-client.sh
setup/remote/ts up --hostname=kamome-debug --accept-dns=false --accept-routes=false --shields-up
bash setup/remote/ssh-config.sh "$PEER"
ssh kamome-jetson
```

[配置脚本](ssh-config.sh)遇到非空的 SSH 配置或符号链接时会退出。保留现有配置，参照脚本中的 Host 段手动加入别名，替换实际地址、用户名、密钥和项目路径。登录链接、现场地址及设备密钥留在本机。

在管理后台将访问权限限制为指定调试机到 Jetson 的 TCP 22。没有明确许可时不更改共享网络的访问策略。参考 [Tailscale 连接机制](https://tailscale.com/kb/1257/connection-types)和[官方软件包](https://pkgs.tailscale.com/stable/)。

## 逐条核验链路

在开发机按需运行下面的查询。切换链路前后若任务仍在运行，检查 `run` 是否一致。调试界面只监听本机回环地址。

```bash
TASKMGR_LINK=lan ./kamome status
TASKMGR_LINK=usb ./kamome status
TASKMGR_LINK=tailscale ./kamome status
```

## 跨网探测成功但 SSH 超时

断开笔记本 USB 网络接口后，手机热点与校园网之间能通过 Tailscale 直连探测，但 SSH 建连超时。当前调试机给用户服务增加了 `~/.config/systemd/user/kamome-tailscale.service.d/relay.conf`，保留的配置为

```ini
[Service]
Environment=TS_DEBUG_ALWAYS_USE_DERP=true
```

改动后执行 `systemctl --user daemon-reload && systemctl --user restart kamome-tailscale`。这是 1.106.6 的调试选项，升级时须复测。经香港 DERP 实测 SSH、Taskmgr 状态与健康查询成功。中继有明显延迟，仅供维护。其他客户端需单独授权并配置 SSH 密钥。
