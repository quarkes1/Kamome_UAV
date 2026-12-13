#!/usr/bin/env bash
set -eo pipefail
root=$(cd -- "$(dirname -- "$0")/.." && pwd)
cd "$root"
source setup/versions.env

checkout() {
    local url=$1 path=$2 ref=$3
    if [[ ! -e "$path" ]]; then
        mkdir -p "$(dirname -- "$path")"
        git clone --no-checkout "$url" "$path"
        git -C "$path" checkout --detach "$ref"
    fi
    if [[ $(git -C "$path" rev-parse HEAD) != "$ref" ]]; then
        printf 'Unexpected revision in %s. Expected %s.\n' "$path" "$ref" >&2
        return 1
    fi
}

case "${1:-}" in
    dev)
        test "$(uname -m)" = x86_64
        px4=third_party/PX4-Autopilot
        checkout https://github.com/PX4/PX4-Autopilot.git "$px4" "$PX4_REF"
        git -C "$px4" submodule update --init --recursive
        bash "$px4/Tools/setup/ubuntu.sh"
        sudo apt-get install -y curl openssh-client dfu-util libfuse2t64 \
            libxcb-xinerama0 libxkbcommon-x11-0 libxcb-cursor0 \
            python3-gz-transport13 python3-gz-msgs10
        python3 -m venv .venv-px4
        .venv-px4/bin/python -m pip install -r "$px4/Tools/setup/requirements.txt" \
            'pymavlink==2.4.50' 'pyserial==3.5'
        mkdir -p downloads temp
        qgc=downloads/QGroundControl-x86_64.AppImage
        if [[ ! -f "$qgc" ]]; then
            candidate=$(mktemp "$root/temp/qgc.XXXXXXXX")
            trap 'test ! -e "$candidate" || unlink "$candidate"' EXIT
            curl -fL --retry 3 \
                "https://github.com/mavlink/qgroundcontrol/releases/download/v$QGC_VERSION/QGroundControl-x86_64.AppImage" \
                -o "$candidate"
            printf '%s  %s\n' "$QGC_SHA256" "$candidate" | sha256sum -c -
            install -m 755 "$candidate" "$qgc"
        fi
        printf '%s  %s\n' "$QGC_SHA256" "$qgc" | sha256sum -c -
        (
            source .venv-px4/bin/activate
            make -C "$px4" -j "${JOBS:-4}" px4_sitl
        )
        ;;
    jetson)
        test "$(uname -m)" = aarch64
        test -f /opt/ros/jazzy/setup.bash || {
            printf 'Install ROS 2 Jazzy from the upstream Ubuntu Noble apt repository first. See docs/REBUILD.md.\n' >&2
            exit 1
        }
        sudo apt-get update
        sudo apt-get install -y build-essential cmake git ninja-build python3-venv \
            openssh-server dfu-util python3-serial python3-opencv python3-colcon-common-extensions \
            libpcl-dev libboost-all-dev libapr1-dev ros-jazzy-pcl-ros \
            ros-jazzy-pcl-conversions ros-jazzy-rosidl-default-generators ros-jazzy-ament-cmake-auto
        sudo usermod -aG dialout "$(id -un)"
        sudo systemctl enable --now ssh.service
        python3 -m venv --system-site-packages .venv
        .venv/bin/python -m pip install 'pymavlink==2.4.50' 'pyserial==3.5'
        checkout https://github.com/Livox-SDK/Livox-SDK2.git third_party/Livox-SDK2 "$LIVOX_SDK_REF"
        cmake -S third_party/Livox-SDK2 -B third_party/Livox-SDK2/build -G Ninja \
            -DCMAKE_BUILD_TYPE=Release '-DCMAKE_CXX_FLAGS=-include cstdint'
        cmake --build third_party/Livox-SDK2/build -j "${JOBS:-4}"
        sudo cmake --install third_party/Livox-SDK2/build
        sudo ldconfig
        checkout https://github.com/Livox-SDK/livox_ros_driver2.git ros_ws/src/livox_ros_driver2 "$LIVOX_ROS_REF"
        cp ros_ws/src/livox_ros_driver2/{package_ROS2.xml,package.xml}
        source /opt/ros/jazzy/setup.bash
        (
            cd ros_ws
            colcon build --symlink-install --packages-select livox_ros_driver2 \
                --cmake-args -DROS_EDITION=ROS2 -DDISTRO_ROS=jazzy -DCMAKE_BUILD_TYPE=Release
        )
        ;;
    *)
        printf 'Usage: %s dev|jetson\n' "$0" >&2
        exit 2
        ;;
esac
