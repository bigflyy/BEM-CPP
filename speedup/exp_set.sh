#!/usr/bin/env bash
# Rerun one saved launch in several solver configurations and compare them.
# Usage: speedup/exp_set.sh BUILD_COPY SAVED_RUN PREFIX VARIANT [VARIANT ...]
#   BUILD_COPY  source copy whose builder and binary are used (~/bem or ~/bem-base)
#   SAVED_RUN   a folder with launch.json (from ./bem solve or an earlier replay)
#   VARIANT     name[:setting[,setting...]], settings as for replay.py, for example
#               fix   oldff:BEM_FARFIELD_TILED=0   prod:profile=production
# Runs land in BUILD_COPY/runs/PREFIX_name; the first variant is the reference.
set -uo pipefail
copy="$1"; saved="$2"; prefix="$3"; shift 3
here="$(cd "$(dirname "$0")" && pwd)"
cd "$copy" || exit 1
. .venv/bin/activate
limit="${BEM_EXP_TIMEOUT:-1500}"
runs=()
for variant in "$@"; do
    name="${variant%%:*}"
    settings=""
    [ "$variant" != "$name" ] && settings="${variant#*:}"
    out="runs/${prefix}_${name}"
    rm -rf "${out:?}"
    # shellcheck disable=SC2086
    timeout "$limit" python "$here/replay.py" "$saved" "$out" ${settings//,/ }
    echo "--- $name ($settings)"
    if [ -f "$out/result/summary.json" ]; then
        python "$here/summarize_run.py" "$out"
        runs+=("$out")
    else
        grep -E "full FP64 residual" "$out/result/worker.log" 2>/dev/null | tail -2 | cut -c1-80
        tail -3 "$out/builder.log" | cut -c1-220
    fi
done
if [ "${#runs[@]}" -ge 2 ]; then
    python "$here/compare_runs.py" "${runs[@]}"
fi
echo "exp_set finished"
