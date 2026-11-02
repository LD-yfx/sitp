#!/usr/bin/env bash
# Execute stages separately; formal collection requires successful live smoke.
set -eo pipefail
module_dir="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
project_dir="$(cd "$module_dir/../.." && pwd)"
research_workspace="${SITP_RESEARCH_WS:-$project_dir/runtime/ros2_ws}"
result_dir="${SITP_SIM_RESULTS:-$module_dir/results/local_runs}"
stage="${1:-preflight}"
if [ "$#" -gt 0 ]; then shift; fi
source /opt/ros/humble/setup.bash
export PATH="/usr/bin:/bin:$PATH"
export PYTHONPATH="$module_dir/ros2_ws/src/quality_localization_benchmark:$module_dir/ros2_ws/src/quality_aware_navigation:$module_dir/ros2_ws/src/quality_navigation_demo:${PYTHONPATH:-}"
mkdir -p "$result_dir"
case "$stage" in
  preflight)
    exec /usr/bin/python3 "$module_dir/integration/simulation_preflight.py" --output "$result_dir/preflight" ;;
  core-build-test)
    # Build the available ament CMake packages even on hosts missing colcon/Nav2.
    # This stage is explicitly partial and cannot satisfy full-workspace acceptance.
    mkdir -p "$research_workspace/src"
    rsync -a --exclude __pycache__ --exclude .pytest_cache "$module_dir/ros2_ws/src/" "$research_workspace/src/"
    for package in quality_navigation_msgs localization_quality quality_localization_audit; do
      cmake -S "$research_workspace/src/$package" -B "$research_workspace/build/$package" \
        -DCMAKE_INSTALL_PREFIX="$research_workspace/install/$package" -DCMAKE_BUILD_TYPE=Release \
        -DPython3_EXECUTABLE=/usr/bin/python3 -DPYTHON_EXECUTABLE=/usr/bin/python3 -DBUILD_TESTING=ON \
        -Dfmt_DIR=/usr/lib/x86_64-linux-gnu/cmake/fmt -Dyaml-cpp_DIR=/usr/lib/x86_64-linux-gnu/cmake/yaml-cpp \
        > "$result_dir/${package}_configure.log" 2>&1
      cmake --build "$research_workspace/build/$package" --parallel 4 > "$result_dir/${package}_build.log" 2>&1
      cmake --install "$research_workspace/build/$package" > "$result_dir/${package}_install.log" 2>&1
      export CMAKE_PREFIX_PATH="$research_workspace/install/$package:${CMAKE_PREFIX_PATH:-}"
      source "$research_workspace/install/$package/share/$package/local_setup.bash"
      ctest --test-dir "$research_workspace/build/$package" --output-on-failure \
        > "$result_dir/${package}_ctest.log" 2>&1
    done ;;
  build)
    command -v colcon > /dev/null || { echo 'Missing colcon; see simulation_v2_reproduction.md dependencies.' >&2; exit 2; }
    export SITP_RESEARCH_WS="$research_workspace"
    exec bash "$module_dir/integration/build_research_native.sh" "$@" ;;
  test)
    for package in quality_navigation_msgs quality_localization_audit; do
      setup_file="$research_workspace/install/$package/share/$package/local_setup.bash"
      if [ -f "$setup_file" ]; then source "$setup_file"; fi
    done
    cd "$module_dir"
    export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
    exec /usr/bin/python3 -m pytest tests ros2_ws/src/quality_localization_benchmark/test \
      ros2_ws/src/quality_navigation_demo/test --continue-on-collection-errors \
      --junitxml="$result_dir/python_tests.xml" -q -rs "$@" ;;
  plan)
    /usr/bin/python3 - "$result_dir" <<'PY'
import csv,json,sys
from pathlib import Path
from quality_localization_benchmark.campaign import matrix
out=Path(sys.argv[1])
rows=[dict(r,status='not_run',evidence_path='') for p in ('calibration','test','dynamic') for r in matrix(p)]
with (out/'matrix.csv').open('x',newline='') as stream:
    w=csv.DictWriter(stream,fieldnames=['run_id','phase','map_id','seed','condition','method','scenario','comparison_group','sequence','status','evidence_path'])
    w.writeheader();w.writerows(rows)
(out/'matrix.json').write_text(json.dumps(dict(protocol='simulation_v2_243',total=len(rows),completed=0,runs=rows),indent=2)+'\n')
print('Planned',len(rows),'runs; no simulation has been dispatched.')
PY
    ;;
  calibrate)
    exec /usr/bin/python3 -m quality_localization_benchmark.calibration "$@" ;;
  freeze)
    phase="${1:?phase required}"; campaign_dir="${2:?campaign directory required}"
    shift 2
    command_json='["/usr/bin/python3","-m","quality_localization_benchmark.runner"]'
    config_root="$module_dir/ros2_ws/src/quality_localization_benchmark/config"
    if [ "$phase" != calibration ]; then
      calibrated_model="${SITP_CALIBRATED_MODEL:?set the calibrated model path}"
      /usr/bin/python3 - "$calibrated_model" <<'PY'
import sys
from quality_localization_benchmark.calibration import validate_model
validate_model(sys.argv[1])
PY
      config_root="$(dirname "$calibrated_model")"
      command_json="$(/usr/bin/python3 - "$calibrated_model" <<'PY'
import json,sys
from pathlib import Path
print(json.dumps(['/usr/bin/python3','-m','quality_localization_benchmark.runner','--fusion','amcl_mlp','--model-path',str(Path(sys.argv[1]).resolve())]))
PY
)"
    fi
    exec /usr/bin/python3 -m quality_localization_benchmark.campaign freeze --phase "$phase" --output "$campaign_dir" \
      --runtime-root "$research_workspace/install" --code-root "$module_dir/ros2_ws/src" \
      --config-root "$config_root" --maps-root "$module_dir/ros2_ws/src/quality_localization_benchmark/worlds" \
      --protocol-root "$module_dir/docs/research_validation_protocol.md" --runner-command-json "$command_json" \
      --process-timeout-seconds 7200 "$@" ;;
  run|execute|summarize)
    unset PYTHONPATH
    source /opt/ros/humble/setup.bash
    source "$research_workspace/install/setup.bash"
    if [ "$stage" = run ]; then
      exec /usr/bin/python3 -m quality_localization_benchmark.runner "$@"
    elif [ "$stage" = execute ]; then
      exec /usr/bin/python3 -m quality_localization_benchmark.campaign execute "$@"
    else
      exec /usr/bin/python3 -m quality_localization_benchmark.campaign summarize "$@"
    fi ;;
  *) echo "Unknown stage: $stage" >&2; exit 2 ;;
esac
