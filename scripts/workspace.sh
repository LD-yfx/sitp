# Resolve legacy symlinks before locating the canonical ROS workspace.
module_dir="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
research_workspace="$(realpath -m "${SITP_RESEARCH_WS:-$module_dir/ros2_ws}")"
# ROS Humble uses the system Python even in a Conda shell.
export PATH="/usr/bin:/bin:$PATH"

prepare_workspace_source() {
  local src="$module_dir/ros2_ws/src" dest="$research_workspace/src"
  if [[ "$src" -ef "$dest" ]]; then
    return 0
  fi
  if [[ -L "$dest" || ! -d "$src" ]]; then
    echo "Cannot synchronize $src to $dest" >&2
    return 1
  fi
  # Experiments can modify their own copy without changing the development tree.
  mkdir -p "$dest"
  rsync -a --exclude __pycache__ --exclude .pytest_cache "$src/" "$dest/"
}
