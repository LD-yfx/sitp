#!/usr/bin/env bash
# Restore a verified snapshot in isolation. Never merge it into a working tree.
set -euo pipefail
root="$(cd -P "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
archive="$root/archive"
base=before-refactor-20261216
if [[ $# -gt 1 || ${1:-} == --help ]]; then
  echo "Usage: bash scripts/restore_history.sh [--check | NEW_DIRECTORY]"
  exit 0
fi
if [[ ! -f "$archive/$base.tar.zst" ]]; then
  echo "Missing local history archive: $archive/$base.tar.zst" >&2
  exit 1
fi
dest="$(realpath -m "${1:-$archive/restored}")"
if [[ ${1:-} != --check && ( -e "$dest" || -L "$dest" ) ]]; then
  echo "Choose a new destination. Already exists: $dest" >&2
  exit 1
fi
(cd "$archive" && sha256sum --check "$base.tar.zst.sha256")
if [[ ${1:-} == --check ]]; then exit 0; fi
mkdir -p "$(dirname "$dest")"
mkdir "$dest"
tar --zstd --no-same-owner -xf "$archive/$base.tar.zst" -C "$dest"
(cd "$dest" && gzip -dc "$archive/$base.files.sha256.gz" | sha256sum --check --quiet -)
echo "Verified snapshot: $dest"
