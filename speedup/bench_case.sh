#!/usr/bin/env bash
# Run one Muller analytic-average case of the SciIce column in the Linux build
# copy and print where the time went. Extra BEM_* settings can be given in the
# environment; they reach the solver only through "direct" mode (see below).
#
# Usage: speedup/bench_case.sh NAME KA REF L TOL SYMMETRY [extra ./bem solve arguments]
#   SYMMETRY: d6h (the README example) or auto (the front end's default)
# The run goes to ~/bem/runs/NAME; an existing folder of that name is replaced.
set -uo pipefail
name="$1"; ka="$2"; ref="$3"; order="$4"; tol="$5"; symmetry="$6"; shift 6
here="$(cd "$(dirname "$0")" && pwd)"
dst="${BEM_BUILD_COPY:-$HOME/bem}"
cd "$dst" || exit 1
. .venv/bin/activate
out="runs/$name"
rm -rf "${out:?}"
mkdir -p runs
start=$(date +%s.%N)
CUDA_HOME="${CUDA_HOME:-/usr/local/cuda}" ARCH=-arch=sm_86 \
    ./bem solve --method muller --task analytic-average --shape sciice-column \
    --ka "$ka" --index 1.3116 --wavelength .532 --ref "$ref" --L "$order" --tol "$tol" \
    --symmetry "$symmetry" --out "$out" --no-build "$@" > "runs/$name.log" 2>&1
status=$?
end=$(date +%s.%N)
echo "exit $status wall_s $(LC_ALL=C awk -v a="$start" -v b="$end" 'BEGIN{printf "%.1f", b-a}')"
if [ $status -ne 0 ]; then tail -25 "runs/$name.log" | cut -c1-300; exit $status; fi
python "$here/summarize_run.py" "$out"
sha256sum "$out/result/mueller.csv" 2>/dev/null | cut -c1-16
