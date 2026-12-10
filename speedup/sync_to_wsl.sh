#!/usr/bin/env bash
# Copy the working tree (edited on the Windows side) into a build copy on the
# Linux filesystem, where compiling and running is much faster than on /mnt/c.
# Build outputs, run outputs and the Python environment in the copy are kept.
# Usage: speedup/sync_to_wsl.sh [destination]   (default: ~/bem)
set -euo pipefail
src="$(cd "$(dirname "$0")/.." && pwd)"
dst="${1:-$HOME/bem}"
mkdir -p "$dst"
rsync -a --delete \
    --exclude '/.git/' --exclude '/bin/' --exclude '/build/' --exclude '/runs/' \
    --exclude '/.venv/' --exclude '*.o' --exclude '__pycache__/' --exclude '/build.log' \
    --exclude '/tests/*_check' --exclude '/tests/*_probe' \
    "$src"/ "$dst"/
echo "synced $src -> $dst"
