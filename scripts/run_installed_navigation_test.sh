#!/usr/bin/env bash
set -eo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/workspace.sh"
source "$research_workspace/install/setup.bash"
set -u
export ROS_DOMAIN_ID="${ROS_DOMAIN_ID:-74}"
exec ros2 run quality_navigation_demo integration_runner \
  --require-installed --output "$module_dir/results/ros_navigation" "$@"
