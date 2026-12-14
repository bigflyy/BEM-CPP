#!/usr/bin/env bash
# One Muller analytic-average case of the SciIce column as a job of the remote
# GPU queue (gpuq submit --script, --cwd base or work). Runs in the foreground,
# is restart-safe (a started run is continued with "bem continue") and exits
# 0 when the run is complete, 75 when its time block ended with work left.
# Settings come from the environment (gpuq --env):
#   BEM_RUN_NAME   run folder name under runs/ (required)
#   BEM_KA, BEM_REF, BEM_ORDER, BEM_TOL, BEM_SYMMETRY   the case (required)
#   BEM_BLOCK_MINUTES   time block of this job (default 150)
#   BEM_COMPARE_WITH    another finished run folder to compare with (optional)
#   BEM_EXTRA_ARGS      extra ./bem solve options, space separated (optional)
#   BEM_STOP_ON_FALLBACK=1   end the job (exit 3) as soon as the builder gives up symmetry
#                       packing and starts solving every column singly (optional)
set -uo pipefail
export LC_ALL=C
name="${BEM_RUN_NAME:?}"
python="$HOME/neuro/bem-speedup/venv/bin/python"
out="runs/$name"
log="runs/$name.log"
mkdir -p runs

run_is_complete() {
    "$python" - "$out/result/summary.json" <<'EOF'
import json, sys
try:
    raise SystemExit(0 if json.load(open(sys.argv[1])).get('complete') else 1)
except (OSError, ValueError):
    raise SystemExit(1)
EOF
}

if ! run_is_complete; then
    start=$(date +%s)
    # shellcheck disable=SC2086
    if [ -f "$out/calculation.json" ]; then
        echo "== continue at $(date -Is)" >> "$log"
        timeout "${BEM_BLOCK_MINUTES:-150}m" "$python" bem continue "$out" >> "$log" 2>&1 &
    else
        echo "== start at $(date -Is)" >> "$log"
        timeout "${BEM_BLOCK_MINUTES:-150}m" "$python" bem solve --method muller --task analytic-average \
            --shape sciice-column --ka "${BEM_KA:?}" --index 1.3116 --wavelength .532 --ref "${BEM_REF:?}" \
            --L "${BEM_ORDER:?}" --tol "${BEM_TOL:?}" --symmetry "${BEM_SYMMETRY:?}" --threads 8 \
            --out "$out" --no-build ${BEM_EXTRA_ARGS:-} >> "$log" 2>&1 &
    fi
    solver=$!
    gave_up=0
    while kill -0 "$solver" 2>/dev/null; do
        sleep 20
        if [ "${BEM_STOP_ON_FALLBACK:-0}" = 1 ] && [ $gave_up -eq 0 ] && { [ -f "$out/result/c6_individual_fallback.json" ] \
                || grep -q '"passed": false' "$out/result/c2_audit.json" "$out/result/vertical_audit.json" 2>/dev/null; }; then
            gave_up=1
            echo "symmetry packing was given up: ending the job" | tee -a "$log"
            kill "$solver"
        fi
    done
    wait "$solver"
    status=$?
    echo "block exit $status seconds $(( $(date +%s) - start ))" | tee -a "runs/$name.blocks"
    if [ $gave_up -eq 1 ]; then
        grep -h -o '"maximum_audit_relative_error": [0-9.e-]*' "$out"/result/*_audit.json 2>/dev/null
        "$python" "$HOME/neuro/bem-speedup/work/speedup/summarize_run.py" "$out" 2>/dev/null
        exit 3
    fi
    if [ $status -eq 124 ]; then exit 75; fi
    if [ $status -ne 0 ]; then tail -25 "$log" | cut -c1-300; exit $status; fi
fi
"$python" "$HOME/neuro/bem-speedup/work/speedup/summarize_run.py" "$out" | tee "runs/$name.summary"
ls "$out/result/c6_rejections" 2>/dev/null | wc -l | sed 's/^/rejected symmetry packets: /' | tee -a "runs/$name.summary"
if [ -n "${BEM_COMPARE_WITH:-}" ] && [ -f "$BEM_COMPARE_WITH/result/tmatrix.npy" ]; then
    "$python" "$HOME/neuro/bem-speedup/work/speedup/compare_runs.py" "$BEM_COMPARE_WITH" "$out" | tee -a "runs/$name.summary"
fi
exit 0
