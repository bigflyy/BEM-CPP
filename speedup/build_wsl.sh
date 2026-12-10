#!/usr/bin/env bash
# Build the Muller T-matrix GPU server and the SO(3) averaging tool in the
# Linux build copy (see sync_to_wsl.sh). The log goes to build.log there.
# Usage: speedup/build_wsl.sh [jobs] [build copy]   (defaults: 4, ~/bem)
set -uo pipefail
jobs="${1:-4}"
dst="${2:-$HOME/bem}"
bash "$(dirname "$0")/sync_to_wsl.sh" "$dst"
cd "$dst" || exit 1
cuda_home="${CUDA_HOME:-/usr/local/cuda}"
start=$(date +%s)
nice -n 10 make -j"$jobs" bin/muller_tmatrix_fmm_server bin/tmatrix_so3_mstm \
    CUDA_HOME="$cuda_home" ARCH=-arch=sm_86 > build.log 2>&1
status=$?
echo "build exit $status after $(( $(date +%s) - start )) s"
grep -n -E "error|Error|undefined reference" build.log | head -30
tail -5 build.log | cut -c1-300
ls -la bin 2>/dev/null
exit $status
