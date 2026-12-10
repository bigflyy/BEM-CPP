#!/usr/bin/env bash
# Runs in local WSL. Copies the two source trees (baseline and work) into this
# project's own folder on the remote GPU PC and starts the build there in tmux.
# Nothing outside ~/neuro/bem-speedup is written on the remote.
# Usage: speedup/remote/push.sh [build]
set -euo pipefail
host="${BEM_REMOTE_HOST:-kirill@100.100.225.5}"
ssh_options=(-o ConnectTimeout=15 -o BatchMode=yes)
here="$(cd "$(dirname "$0")" && pwd)"
ssh "${ssh_options[@]}" "$host" 'mkdir -p ~/neuro/bem-speedup/base ~/neuro/bem-speedup/work'
excludes=(--exclude '/.venv' --exclude '/runs/' --exclude '/bin/' --exclude '/build/' --exclude '*.o'
          --exclude '/build.log' --exclude '/build.done' --exclude '__pycache__/' --exclude '/tests/*_check')
rsync -a --delete -e "ssh ${ssh_options[*]}" "${excludes[@]}" "$HOME/bem-base/" "$host:neuro/bem-speedup/base/"
rsync -a --delete -e "ssh ${ssh_options[*]}" "${excludes[@]}" "$HOME/bem/" "$host:neuro/bem-speedup/work/"
rsync -a -e "ssh ${ssh_options[*]}" "$here/build.sh" "$host:neuro/bem-speedup/build.sh"
echo "pushed both trees"
if [ "${1:-}" = build ]; then
    ssh "${ssh_options[@]}" "$host" 'bash -s' <<'EOF'
if tmux has-session -t '=bemsp-build' 2>/dev/null; then
    echo "a build session already runs"
else
    tmux new-session -d -s bemsp-build 'bash ~/neuro/bem-speedup/build.sh base work'
    echo "build started in tmux session bemsp-build"
fi
EOF
fi
