#!/usr/bin/env bash
# Runs ON the remote GPU PC, inside this project's own folder (~/neuro/bem-speedup).
# Builds the Muller T-matrix server in the given source copies at low priority.
# Usage: build.sh COPY [COPY ...]      (for example: build.sh base work)
set -uo pipefail
export LC_ALL=C
root="$(cd "$(dirname "$0")" && pwd)"
for copy in "$@"; do
    cd "$root/$copy" || exit 1
    rm -f build.done
    start=$(date +%s)
    nice -n 19 make -j4 bin/muller_tmatrix_fmm_server bin/tmatrix_so3_mstm bin/libtmatrix_packet.so \
        CXX=g++-12 CUDA_HOME=/usr ARCH=-arch=sm_86 > build.log 2>&1
    echo "exit $? seconds $(( $(date +%s) - start ))" > build.done
done
echo "build finished"
