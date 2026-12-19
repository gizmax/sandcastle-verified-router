#!/usr/bin/env bash
# Run from the root of the Rattle Bazel module after copying in sandcastle_router/.
set -euo pipefail
test -x build/rattle || { echo "Compiler unavailable" >&2; exit 1; }
bazel build //sandcastle_router/policy:policy //sandcastle_router/router:router
bin=bazel-bin/sandcastle_router/router/router
check() {
    expected=$1
    shift
    got=$("$bin" 50 90 3000 "$@")
    [[ "$got" == "$expected" ]] || { echo "Expected $expected, got $got" >&2; exit 1; }
}
check 0
check 0 0 0 100 0 1 51 90 3000 1 50 89 0 1 50 90 3001
check 1 1 50 90 3000 1 50 90 3000
check 2 1 40 95 10 1 0 90 3000
echo "Rattle targets built and four CLI checks passed"
