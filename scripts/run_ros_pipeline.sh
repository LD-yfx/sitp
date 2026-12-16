#!/usr/bin/env bash
set -eo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/workspace.sh"
unset PYTHONPATH
source /opt/ros/humble/setup.bash
source "$research_workspace/install/setup.bash"
python3 -c 'import rclpy; print("ROS2 Python imports ready", flush=True)'
exec python3 "$module_dir/scripts/check_ros_pipeline.py" "$@"
