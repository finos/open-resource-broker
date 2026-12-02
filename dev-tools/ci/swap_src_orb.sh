#!/bin/bash
# Replace the tracked package code in src/orb with the version at a git ref.
# Only src/orb is touched: src/orb_py.egg-info (the editable-install metadata) is
# untracked and must survive the swap.
# Usage: swap_src_orb.sh <git-ref>
set -euo pipefail
ref="${1:?git ref required}"
rm -rf src/orb
git checkout "$ref" -- src/orb
