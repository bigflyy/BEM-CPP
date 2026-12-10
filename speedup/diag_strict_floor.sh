#!/usr/bin/env bash
# Does the full-precision residual check stall because parts of its far field
# run in single precision? Replays the first packets of a stalled run with the
# FMM leaf steps forced to double precision and prints the residual history.
# Usage: speedup/diag_strict_floor.sh BUILD_COPY STALLED_RUN [packets]
set -uo pipefail
copy="$1"; run="$2"; packets="${3:-2}"
here="$(cd "$(dirname "$0")" && pwd)"
cd "$copy" || exit 1
. .venv/bin/activate
show() {
    local out="$1"
    grep -E "full FP64 residual" "$out/result/worker.log" | head -8 | cut -c1-80
    echo "strict checks: $(grep -c 'full FP64 residual' "$out/result/worker.log")," \
         "iterations lines: $(grep -c 'T sector GMRES' "$out/result/worker.log")"
    grep -E "columns \[" "$out/builder.log" | head -4 | cut -c1-200
    tail -2 "$out/builder.log" | cut -c1-200
}
echo "== A: single-precision L2P off (BEM_FMM_L2P_FP32=0)"
rm -rf runs/diag_l2p64
timeout 900 python "$here/replay.py" "$run" runs/diag_l2p64 BEM_FMM_L2P_FP32=0 -- --max-pairs-this-run "$packets"
show runs/diag_l2p64
echo "== B: also no single-precision phase cache (BEM_FMM_PHASE_CACHE=0)"
rm -rf runs/diag_l2p64_nocache
timeout 900 python "$here/replay.py" "$run" runs/diag_l2p64_nocache BEM_FMM_L2P_FP32=0 BEM_FMM_PHASE_CACHE=0 -- --max-pairs-this-run "$packets"
show runs/diag_l2p64_nocache
echo "diag finished"
