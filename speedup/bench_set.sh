#!/usr/bin/env bash
# Run a fixed list of timing cases one after another in one build copy and keep
# each case's printed summary next to its run folder (runs/NAME.summary).
# Usage: speedup/bench_set.sh BUILD_COPY PREFIX THREADS CASE [CASE ...]
#   CASE is one of: k5 (ka=5, ref 3, L 16), k5d6h (same, --symmetry d6h),
#                   k10 (ka=10, ref 4, L 27), k10tight (same, tol 2e-6)
set -uo pipefail
copy="$1"; prefix="$2"; threads="$3"; shift 3
here="$(cd "$(dirname "$0")" && pwd)"
export BEM_BUILD_COPY="$copy"
mkdir -p "$copy/runs"
for case in "$@"; do
    case "$case" in
        k5)       set_args="5 3 16 1e-5 auto" ;;
        k5d6h)    set_args="5 3 16 1e-5 d6h" ;;
        k10)      set_args="10 4 27 1e-5 auto" ;;
        k10tight) set_args="10 4 27 2e-6 auto" ;;
        *) echo "unknown case $case"; exit 2 ;;
    esac
    name="${prefix}_${case}"
    # shellcheck disable=SC2086
    bash "$here/bench_case.sh" "$name" $set_args --threads "$threads" > "$copy/runs/$name.summary" 2>&1
    echo "--- $name"; cat "$copy/runs/$name.summary"
done
echo "bench_set finished"
