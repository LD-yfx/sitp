#!/usr/bin/env bash
set -eo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/workspace.sh"
prepare_workspace_source
unset PYTHONPATH AMENT_PREFIX_PATH COLCON_PREFIX_PATH CMAKE_PREFIX_PATH
source /opt/ros/humble/setup.bash
cd "$research_workspace"
export CMAKE_BUILD_PARALLEL_LEVEL="${SITP_BUILD_JOBS:-4}"
export MAKEFLAGS="-j${SITP_BUILD_JOBS:-4} -l${SITP_BUILD_JOBS:-4}"
colcon build --executor sequential --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=ON \
  -DPython3_EXECUTABLE=/usr/bin/python3 -DPYTHON_EXECUTABLE=/usr/bin/python3 \
  -Dfmt_DIR=/usr/lib/x86_64-linux-gnu/cmake/fmt -Dyaml-cpp_DIR=/usr/lib/x86_64-linux-gnu/cmake/yaml-cpp \
  --event-handlers console_direct+ "$@"
