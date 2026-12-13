#!/usr/bin/env bash
# Rerun only the symmetry control columns and audit packets of a saved run
# with several singular-quadrature (Duffy) orders and print the audit records.
# Usage: speedup/diag_duffy.sh SOURCE_RUN PAIRS ORDER [ORDER ...]   (in the build copy)
set -uo pipefail
source_run="$1"; pairs="$2"; shift 2
cd "$(dirname "$0")/.." || exit 1
. .venv/bin/activate
for order in "$@"; do
    out="${source_run}_duffy${order}"
    rm -rf "${out:?}"
    start=$(date +%s)
    python speedup/replay.py "$source_run" "$out" BEM_TMATRIX_DUFFY_ORDER="$order" \
        -- --max-pairs-this-run "$pairs" > "$out.log" 2>&1
    echo "== Duffy order $order: exit $? after $(( $(date +%s) - start )) s"
    grep -m1 -o '"duffy_order": [0-9]*' "$out/result/operator_metadata.json"
    bash speedup/show_audits.sh "$out" | grep -v "^   {'source" | cut -c1-260
    python - "$out" <<'PY'
import json, sys, glob
for path in sorted(glob.glob(sys.argv[1] + '/result/c6_audits/*.json')):
    audit = json.load(open(path))
    worst = max(c['phase_code_relative_difference'] for c in audit['checks'])
    print('   C6 audit', path[-29:-5], 'passed', audit['passed'], 'largest phase-code difference %.3e' % worst)
PY
done
