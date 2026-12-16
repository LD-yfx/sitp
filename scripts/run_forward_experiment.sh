#!/usr/bin/env bash
# Independent dev_asymmetric surveys and free-choice benchmark. Separate from frozen v2.
set -eo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/workspace.sh"
cd "$module_dir"
if [[ -n "${1:-}" ]]; then
  mkdir "$1"
  out="$(realpath "$1")"
else
  mkdir -p local_runs
  out="$(mktemp -d "$module_dir/local_runs/forecast.XXXXXXXX")"
fi
echo "Results in $out"
source /opt/ros/humble/setup.bash
source "$research_workspace/install/setup.bash"
model="$module_dir/models/amcl_v1/amcl_quality.yaml"
world="$(ros2 pkg prefix --share quality_localization_benchmark)/worlds/dev_asymmetric"
common=(--map-id dev_asymmetric --fusion amcl_mlp --model-path "$model"
        --ros-domain "${FORWARD_DOMAIN:-84}" --gazebo-port "${FORWARD_PORT:-11684}")
if [[ "${RECORD_BAGS:-0}" != 1 ]]; then common+=(--no-bag); fi
# Retry only an infrastructure timeout before a goal. Keep both attempts.
attempts=()
run_trial() {
  local dest="$1"
  shift
  if ros2 run quality_localization_benchmark benchmark_runner "${common[@]}" --output "$dest" "$@"; then
    return 0
  fi
  if [[ ! -s "$dest/events.jsonl" ]] && grep -q 'startup_timeout_no_independent_navigation_chain' "$dest/exception.txt"; then
    attempts+=("$dest")
    target="${dest}_startup_retry"
    ros2 run quality_localization_benchmark benchmark_runner "${common[@]}" --output "$target" "$@"
  else
    return 1
  fi
}
surveys=()
for seed in 41 42 43; do
  for via in -2.5 2.5; do
    target="$out/survey_${seed}_${via}"
    run_trial "$target" --seed "$seed" --method geometric --survey-via 0 "$via"
    surveys+=("$target")
  done
done
ros2 run quality_localization_benchmark build_survey --world "$world" --output "$out/prior.json" "${surveys[@]}"
trials=()
for seed in 71 72 73; do
  for mode in geometric constant online map history fused; do
    target="$out/dev_${seed}_$mode"
    case "$mode" in
      geometric) options=(--method geometric) ;;
      fused|history) options=(--method full --forward-mode "$mode" --survey-path "$out/prior.json") ;;
      *) options=(--method full --forward-mode "$mode") ;;
    esac
    run_trial "$target" --seed "$seed" "${options[@]}" || echo "Trial failed, preserving $target" >&2
    trials+=("$target")
  done
done
python3 experiments/summarize_forward.py --output "$out/trials.csv" "${surveys[@]}" "${trials[@]}" "${attempts[@]}"
echo "Trial evidence in $out/trials.csv"
