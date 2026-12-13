#!/usr/bin/env bash
# Runs in local WSL. Pushes both source trees (push.sh) and builds them on the
# remote GPU PC in the foreground of one ssh call, without a tmux session: the
# remote job queue starts nothing while a bemsp-* tmux session exists.
# Usage: speedup/remote/build_foreground.sh
set -euo pipefail
host="${BEM_REMOTE_HOST:-kirill@100.100.225.5}"
here="$(cd "$(dirname "$0")" && pwd)"
bash "$here/push.sh"
ssh -o ConnectTimeout=15 -o BatchMode=yes -o ServerAliveInterval=30 "$host" 'bash -s' <<'EOF'
set -uo pipefail
export LC_ALL=C
cd ~/neuro/bem-speedup || exit 1
df -h ~/neuro | tail -1
bash build.sh base work
for copy in base work; do
    echo "$copy: $(cat "$copy/build.done") $(ls -la --time-style=long-iso "$copy/bin/muller_tmatrix_fmm_server" | cut -d' ' -f5-7)"
    grep -n -E " error |undefined reference" "$copy/build.log" | head -5
done
ls venv/bin/python* | head -3
venv/bin/python -c "import numpy, scipy, psutil, trimesh; print('python packages ok', numpy.__version__)"
date
EOF
