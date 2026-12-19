#!/usr/bin/env bash
set -euo pipefail
[[ $# -gt 0 ]] || { echo "Pass at least one generated directory" >&2; exit 2; }
for folder in "$@"; do
  COPYFILE_DISABLE=1 tar --no-xattrs -C "$folder/spec" -cf - src antt-project.json |
    container exec -i rattle-macos bash -ec '
      work=$(mktemp -d)
      trap "rm -rf -- $work" EXIT
      cd "$work"
      tar -xf -
      /opt/rattle-src/rattle/build/cargo/release/antt check --no-cache src'
done
