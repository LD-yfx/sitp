#!/usr/bin/env bash
set -eo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/workspace.sh"
source "$research_workspace/install/setup.bash"
set -u
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-74}"
# Source overlay permits iterative Python development without altering generated
# install artifacts; all ROS dependencies and C++ plugins are from the build.
export PYTHONPATH="$module_dir/ros2_ws/src/quality_navigation_demo:$module_dir/ros2_ws/src/quality_aware_navigation:${PYTHONPATH:-}"
exec python3 -m quality_navigation_demo.runner --output "$module_dir/results/ros_navigation" "$@"
