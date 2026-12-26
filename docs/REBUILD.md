# 从 GitHub 复建 KAMOME 调试环境

开发机负责构建、仿真和调试，Jetson 负责采集、定位和机载服务。两端都在 `~/uav` 检出同一提交，安装后用 `git rev-parse HEAD` 比对。下列步骤按新设备编排。已有检出时先检查本地改动，直接进入对应目录核对版本。

开发机基线为 x86_64 Ubuntu 24.04、PX4 1.17.0、Gazebo Harmonic 和 QGroundControl 5.1.5。Jetson Orin Nano 基线为 ARM64 Jetson Linux 39.2.2、Ubuntu 24.04、CUDA 13.2 和 ROS 2 Jazzy。PX4、Livox SDK2、Livox ROS Driver 2、FAST-LIO2 和 ikd-Tree 的提交及 QGC 校验值维护在 [versions.env](../setup/versions.env)。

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

看到 x500 启动、QGC 收到模拟飞控心跳后，先关闭该实例。基础安装只构建上游 SITL。复现项目任务时，还要构建联锁版 SITL。视觉测试需要 NumPy 和 OpenCV，若虚拟环境缺少 OpenCV，可将其安装到项目使用的临时依赖目录。

```bash
bash config/manual-altitude/build.sh sitl
.venv-px4/bin/python -m pip install --target temp/visionlib --no-deps opencv-python-headless==4.10.0.84
PYTHONPATH="$PWD/temp/visionlib" .venv-px4/bin/python -c 'import numpy, cv2'
```

[EX1](../Experiment/EX1/README.md) 和 [EX2](../Experiment/EX2/README.md) 使用各自的专用固件。整机固件由 `bash config/lipo6s-protection/build.sh` 构建，包含无卡、遥控联锁、人工定高及电池保护，输出 `downloads/nxtpx4-v2-lipo6s-protection.px4`。单独构建基础无卡版及恢复 M100 参数见[固件说明](SOFTWARE.md#无-microsd-固件)。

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

## 建立两端连接

安装后重新登录 Jetson，确认用户已加入 `dialout`。开发机接 Jetson USB 设备口，飞控和相机接 Jetson USB 主机口。将开发机 SSH 公钥安装到 Jetson，首次连接通过可信渠道核对主机指纹。私钥留在开发机。

在开发机被 Git 忽略的 `config/local.env` 中设置以下两项，把示意值换成本机实际配置。Taskmgr、实验和点云预览脚本会读取该文件。

```bash
export JETSON_HOST='用户名@Jetson的USB网口IPv4'
export JETSON_SSH_KEY='私钥绝对路径'
```

从开发机执行 `source config/local.env`，再用 `ssh -i "$JETSON_SSH_KEY" "$JETSON_HOST"` 验证登录。需要同网优先或跨网调试时配置 [SSH 别名](../setup/remote/README.md)。按 [Taskmgr 部署与自检](../taskmgr/README.md)安装用户服务，先用 `check` 验证启动和停止。确认空闲后检查[校时来源](../setup/time-sync/README.md)。

## 接通传感器和定位

- 将 MID-360 与 Jetson 的独立有线网口直连。为 Jetson 该网口设置和实物雷达同子网的静态 IPv4，且该连接不设默认路由。运行 `python3 setup/mid360-config.py <Jetson雷达口IP> <雷达IP>` 生成本地 `config/mid360.json`。用 [软件文档](SOFTWARE.md#mid-360-数据采集) 中的命令启动驱动。开发机可用 `./livoxviewer2/Viewer2_2.6.2_Linux/JetsonPreview.sh --check` 验收收到有效点云。
- 若接入 K230，在 Jetson 执行 `bash setup/install-camera.sh`。一块 CanMV 时自动识别稳定设备名，多块时用接收脚本的 `--device` 指定。先在仓库根目录执行 `mkdir -p temp`，用 `curl -f http://127.0.0.1:8766/snapshot.jpg --output temp/k230-check.jpg` 验收。实时图像地址及本机 SSH 转发见 [K230 下视 USB 图像](SOFTWARE.md#k230-下视-usb-图像)。相机固件使用已验证的 Yahboom CanMV 1.8，摄像采集脚本由 Jetson 下发。

- 飞控正常 USB 模式用 `ls -l /dev/serial/by-id/` 识别 NxtPX4 串口。下视测距另见[驱动及参数](SOFTWARE.md#下视测距接入)。整机用 `./kamome health` 查看飞控和雷达状态。独立姿态台架需要释放设备并按 [EX1 条件](../Experiment/EX1/README.md)操作。

完成 ROS 驱动安装后按 [EX3](../Experiment/EX3/README.md) 构建 lio_ws 与 lidar_clock_ws。前者提供定位，后者为未硬件授时的 Livox 设备提供连续时基。两者都是板端 lio、mission 的运行依赖。可选动态过滤器在独立 lio_filter_ws 构建。用 `./taskmgr/ctl start lio` 检查三路数据后，按本轮运行编号停止。

## 从自检过渡到任务

先按[开发基线](../missions/BASELINE.md)执行本地校验。新装服务默认 `bench`，已有覆盖配置时以实际 `profile` 为准。切换至 `flight` 须按[机载测试配置](../missions/README.md#机载测试配置)操作。

QR-T 复建还需同版本的 PX4 一次性复飞固件和二维码 YOLO 权重。飞控板号为 1013。验收使用板端生成的 TensorRT 引擎，通过 Taskmgr 用户服务的 `KAMOME_QR_YOLO_ENGINE` 指向引擎文件。模型和实物日志保留在各自设备，本仓库不含权重。沿用本机已保存的权重及构建记录，对照[成功轮摘要](../logs/261225/vision-flight/README.md)核验板端模型哈希、独立视频回放和固件能力查询后再发布。现行模型与下一阶段通用目标的边界见[视觉接口](VISION-API.md)。

## 实物备份与实验恢复

每块飞控的原厂 Flash、完整参数、DFU 枚举记录、运行日志由操作方保管。EX1 恢复脚本读取其本地 `logs/20261130-firmware/`，EX2 读取其本地 `logs/preflight/`，包括 `original-flash.sha256`、`original-parameters.json` 和 `dfu-layout.log`。须恢复时，按校验记录中的相对路径准备开发机镜像，在 Jetson 的 `~/uav/temp/ex1-dfu/` 或 `~/uav/temp/ex2-dfu/` 准备一致的 `original-a.bin`。恢复脚本使用 Jetson 系统安装的 `dfu-util`，需要事先验证对应板号、Flash 校验和 DFU 访问权限。用各实验的构建脚本生成测试镜像。

公共仓库保存源码、可复建配置和部署入口。原厂 Flash、现场专用配置、安装包、虚拟环境、构建产物及台架原始日志保留在设备或独立备份中。历史文档中提到的 `TRASH/` 和实验日志路径供持有原机资料的团队成员查阅。
