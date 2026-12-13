#!/usr/bin/env bash
# Print the symmetry audit records of saved runs: the C2/vertical column audit
# and every C6 packet audit, plus the audit lines of the builder log.
# Usage: speedup/show_audits.sh RUN_DIR [RUN_DIR ...]
set -uo pipefail
for run in "$@"; do
    echo "== $run"
    python3 - "$run" <<'EOF'
import json, sys
from pathlib import Path
run = Path(sys.argv[1])
result = run / 'result' if (run / 'result').is_dir() else run
for name in ('c2_audit.json', 'vertical_audit.json'):
    path = result / name
    if path.exists():
        report = json.loads(path.read_text())
        print(name, {k: v for k, v in report.items() if k != 'audit_columns'})
        for item in report['audit_columns']:
            print('  ', item)
for path in sorted((result / 'c6_audits').glob('*.json')):
    audit = json.loads(path.read_text())
    status = audit.pop('status', {})
    print(path.name, json.dumps(audit)[:1500])
    print('   residuals', status.get('strict_residual_x'), status.get('strict_residual_y'),
          'tolerance', status.get('requested_tolerance'))
fallback = result / 'c6_individual_fallback.json'
if fallback.exists():
    print('fallback', fallback.read_text()[:300])
EOF
    grep -n -i "audit\|reject\|covariance\|retry" "$run.log" 2>/dev/null | cut -c1-200 | head -20
done
