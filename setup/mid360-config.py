"""Generate the local MID-360 configuration from the pinned driver template."""
import argparse
from ipaddress import IPv4Address
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("host", type=IPv4Address, help="Jetson Ethernet IPv4 address")
parser.add_argument("lidar", type=IPv4Address, help="MID-360 IPv4 address")
args = parser.parse_args()
if args.host == args.lidar:
    parser.error("the Jetson and MID-360 must have different addresses")

template = root / "ros_ws/src/livox_ros_driver2/config/MID360_config.json"
config = json.loads(template.read_text())
host_info = config["MID360"]["host_net_info"]
for field in ("cmd_data_ip", "push_msg_ip", "point_data_ip", "imu_data_ip"):
    host_info[field] = str(args.host)
config["lidar_configs"][0]["ip"] = str(args.lidar)
output = root / "config/mid360.json"
with output.open("x") as stream:
    json.dump(config, stream, indent=2)
    stream.write("\n")
print(output)
