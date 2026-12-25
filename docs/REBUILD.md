# 从 GitHub 复建调试环境

开发机基线为 x86_64 Ubuntu 24.04、PX4 1.17.0、Gazebo Harmonic 和 QGroundControl 5.1.5。Jetson Orin Nano 基线为 ARM64 Jetson Linux 39.2.2、Ubuntu 24.04、CUDA 13.2 和 ROS 2 Jazzy。PX4、Livox SDK2、Livox ROS Driver 2 的提交及 QGC 校验值维护在 [versions.env](../setup/versions.env)。

## 开发机

```bash
git clone https://github.com/quarkes1/Kamome_UAV.git ~/uav
cd ~/uav
bash setup/bootstrap.sh dev
```

安装脚本使用 PX4 上游的 Ubuntu 安装程序，下载锁定版本 QGC，创建项目 Python 环境并构建 SITL。若需直接通过 USB 打开飞控串口，将当前用户加入 `dialout` 后重新登录。不带硬件跑基线仿真时，在两个终端运行以下命令。

```bash
cd ~/uav
source .venv-px4/bin/activate
make -C third_party/PX4-Autopilot px4_sitl gz_x500
```

```bash
cd ~/uav
./downloads/QGroundControl-x86_64.AppImage
```

检查 Gazebo 中的 x500 能启动、QGC 能连接模拟飞控。EX1、EX2 分别见 [EX1](../Experiment/EX1/README.md) 和 [EX2](../Experiment/EX2/README.md)。当前整机固件使用 `bash config/lipo6s-protection/build.sh`，包含无卡、联锁、定高和电池保护。只复建基础无卡版可运行 `bash config/nxtpx4-v2-no-sd/build.sh` 重建，产物输出到 PX4 的 `build/hkust_nxt-dual_nosd/`，统一的 M100 PWM 参数见 [参数文件](../config/nxtpx4-v2-m100-pwm.params)。

## Jetson

先用 NVIDIA 的镜像为实际载板安装 Jetson Linux 39.2.2 和 CUDA 组件。按 ROS 2 官方指南添加 Noble 的 ROS apt 源并安装 `ros-jazzy-ros-base`。校准系统时钟后验证 CUDA 工具链，再搭建应用层。 [Jetson Linux 发布说明](https://docs.nvidia.com/jetson/archives/r39.2.2/ReleaseNotes/Jetson_Linux_Release_Notes_r39.2.2.pdf) · [ROS 2 Jazzy 安装指南](https://docs.ros.org/en/jazzy/Installation/Ubuntu-Install-Debs.html)

```bash
git clone https://github.com/quarkes1/Kamome_UAV.git ~/uav
cd ~/uav
bash setup/bootstrap.sh jetson
source ros_ws/install/setup.bash
.venv/bin/python -c 'import cv2, serial, pymavlink; print(cv2.__version__)'
ros2 interface show livox_ros_driver2/msg/CustomMsg
```

安装后用新登录会话确认 `dialout`。开发机接 Jetson 的 USB 设备口，飞控及相机接 Jetson 的 USB 主机口。开发机使用自行生成的 SSH 密钥，把**公钥**安装到 Jetson，并在开发机的本地环境中设置 `JETSON_HOST` 与 `JETSON_SSH_KEY`。前者填实际的 `用户名@USB网口IPv4`，后者填该会话使用的私钥路径。随后用 `ssh "$JETSON_HOST"` 或带对应 `-i` 的命令验收。Taskmgr 要求将两项 `export` 命令保存在被忽略的 `config/local.env`，实验和点云预览入口会自动读取。

按 [Taskmgr 部署与自检](../taskmgr/README.md) 安装用户服务，先用 check 验证启停。新设备首次 SSH 连接应通过可信渠道核对主机指纹。两端用 `git rev-parse HEAD` 对比版本。

先按[校时说明](../setup/time-sync/README.md)确认时钟来源。飞控参数复建另见[下视测距接入](SOFTWARE.md#下视测距接入)。

### 传感器

- 将 MID-360 与 Jetson 的独立有线网口直连。为 Jetson 该网口设置和实物雷达同子网的静态 IPv4，且该连接不设默认路由。运行 `python3 setup/mid360-config.py <Jetson雷达口IP> <雷达IP>` 生成本地 `config/mid360.json`。用 [软件文档](SOFTWARE.md#mid-360-数据采集) 中的命令启动驱动。开发机可用 `./livoxviewer2/Viewer2_2.6.2_Linux/JetsonPreview.sh --check` 验收收到有效点云。
- 若接入 K230，在 Jetson 执行 `bash setup/install-camera.sh`。一块 CanMV 时自动识别稳定设备名，多块时用接收脚本的 `--device` 指定。用 `curl -f http://127.0.0.1:8766/snapshot.jpg --output /tmp/k230-check.jpg` 验收。实时图像地址及本机 SSH 转发见 [K230 下视 USB 图像](SOFTWARE.md#k230-下视-usb-图像)。相机固件使用已验证的 Yahboom CanMV 1.8，摄像采集脚本由 Jetson 下发。

QR-T 复建还需同版本的 PX4 一次性复飞固件和二维码 YOLO 权重。飞控板号为 1013。验收使用板端生成的 TensorRT 引擎，通过 Taskmgr 用户服务的 `KAMOME_QR_YOLO_ENGINE` 指向引擎文件。模型和实物日志保留在各自设备，本仓库不含权重。沿用本机已保存的权重及构建记录，核验板端模型哈希、独立视频回放和固件能力查询后再发布。现行模型与下一阶段通用目标的边界见[视觉接口](VISION-API.md)。
- 飞控正常 USB 模式用 `ls -l /dev/serial/by-id/` 识别 NxtPX4 串口。整机用 `./kamome health` 查看飞控和雷达状态。独立姿态台架需要释放设备并按 [EX1 条件](../Experiment/EX1/README.md)操作。

## 实物备份与实验恢复

每块飞控的原厂 Flash、完整参数、DFU 枚举记录、运行日志由操作方保管。EX1 恢复脚本读取其本地 `logs/20261130-firmware/`，EX2 读取其本地 `logs/preflight/`，包括 `original-flash.sha256`、`original-parameters.json` 和 `dfu-layout.log`。须恢复时，按校验记录中的相对路径准备开发机镜像，在 Jetson 的 `~/uav/temp/ex1-dfu/` 或 `~/uav/temp/ex2-dfu/` 准备一致的 `original-a.bin`。恢复脚本使用 Jetson 系统安装的 `dfu-util`，需要事先验证对应板号、Flash 校验和 DFU 访问权限。用各实验的构建脚本生成测试镜像。

公共仓库保存源码、可复建配置和部署入口。原厂 Flash、现场专用配置、安装包、虚拟环境、构建产物及台架原始日志保留在设备或独立备份中。历史文档中提到的 `TRASH/` 和实验日志路径供持有原机资料的团队成员查阅。

### 定位与跨网调试

复建现行实机流程时核对 [Kamome 开发基线](../missions/BASELINE.md) 的文件与任务版本，配置机载 `flight` 后按 [操作说明](../README.md#操作) 验收。安装默认 `bench`，切换方式见[机载测试配置](../missions/README.md#机载测试配置)。

完成 ROS 驱动安装后按 [EX3](../Experiment/EX3/README.md) 构建 lio_ws 与 lidar_clock_ws。前者提供定位，后者为未硬件授时的 Livox 设备提供连续时基。两者都是板端 lio、mission 的运行依赖。可选动态过滤器在独立 lio_filter_ws 构建。跨网调试见[远程连接](../setup/remote/README.md)。
