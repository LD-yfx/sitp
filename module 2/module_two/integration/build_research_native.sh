#!/usr/bin/env bash
set -eo pipefail
module_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
project_dir="$(cd "$module_dir/../.." && pwd)"
research_workspace="${SITP_RESEARCH_WS:-$project_dir/runtime/ros2_ws}"
mkdir -p "$research_workspace/src"
# Windows source remains authoritative; no --delete and no generated build migration.
rsync -a --exclude __pycache__ --exclude .pytest_cache \
  "$module_dir/ros2_ws/src/" "$research_workspace/src/"
unset PYTHONPATH AMENT_PREFIX_PATH COLCON_PREFIX_PATH CMAKE_PREFIX_PATH
source /opt/ros/humble/setup.bash
export PATH="/usr/bin:/bin:$PATH"
cd "$research_workspace"
export CMAKE_BUILD_PARALLEL_LEVEL="${SITP_BUILD_JOBS:-4}"
export MAKEFLAGS="-j${SITP_BUILD_JOBS:-4} -l${SITP_BUILD_JOBS:-4}"
colcon build --executor sequential --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
  -DPython3_EXECUTABLE=/usr/bin/python3 -DPYTHON_EXECUTABLE=/usr/bin/python3 \
  -Dfmt_DIR=/usr/lib/x86_64-linux-gnu/cmake/fmt -Dyaml-cpp_DIR=/usr/lib/x86_64-linux-gnu/cmake/yaml-cpp \
  --event-handlers console_direct+ "$@"
