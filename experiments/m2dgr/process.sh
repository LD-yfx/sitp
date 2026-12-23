#!/usr/bin/env bash
set -eo pipefail
work=$(realpath "$1")
seq=$2
out=$(realpath -m "$3")
shift 3
cd "$(dirname "$0")"
source "$HOME/camera_ws/joint_env.bash"
export OPENBLAS_NUM_THREADS=1 OPENCV_OPENCL_RUNTIME=disabled
p=$(ros2 pkg prefix localization_quality)
if [[ ! -s "$out/conversion.json" ]]; then
    PYTHONPATH="$work/deps:$PYTHONPATH" /usr/bin/python3 convert.py "$work" "$seq" "$out" "$@"
fi
cp "$p/share/localization_quality/config/quality_params.yaml" "$out/quality_params.yaml"
"$p/lib/localization_quality/offline_evaluator" "$out/bag" normal "$out/quality.csv.tmp" --ros-args \
  --params-file "$out/quality_params.yaml" -p topics.point_cloud:=/velodyne_points \
  -p topics.compressed_image:=/camera/color/image_raw/compressed \
  -p input.laser:=pointcloud2 -p input.image:=compressed -p input.odom_required:=false \
  -p fusion.mlp_enabled:=false
mv "$out/quality.csv.tmp" "$out/quality.csv"
