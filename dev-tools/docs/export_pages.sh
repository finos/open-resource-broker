#!/bin/bash
set -euo pipefail

# export_pages.sh — write the content of the gh-pages branch to a plain
# directory for actions/upload-pages-artifact.
#
# Usage:
#   export_pages.sh [--ref <local-ref>] [--out <dir>]
#
# Without --ref the script fetches the current gh-pages tip from origin first,
# so the exported site is exactly what is published at that moment (the
# repository is public; the fetch needs no credential). With --ref it exports
# that local ref instead (local builds that have not been pushed).

REF=""
OUT="docs/site"

while [ $# -gt 0 ]; do
    case "$1" in
        --ref)
            REF="${2:?--ref needs a value}"
            shift 2
            ;;
        --out)
            OUT="${2:?--out needs a value}"
            shift 2
            ;;
        *)
            echo "ERROR: unknown argument '$1'. Use: [--ref <ref>] [--out <dir>]" >&2
            exit 1
            ;;
    esac
done

if [ -z "$REF" ]; then
    echo "==> Fetching the gh-pages tip from origin..."
    git fetch --no-tags origin gh-pages
    REF="FETCH_HEAD"
fi

TIP=$(git rev-parse --verify "${REF}^{commit}")
echo "==> Exporting gh-pages at ${TIP} to ${OUT}..."

rm -rf "${OUT:?}"
mkdir -p "$OUT"
# git archive avoids worktree cleanup problems in CI.
git archive "$TIP" | tar -x -C "$OUT"
rm -rf "${OUT:?}/.git"

if [ ! -f "${OUT}/versions.json" ]; then
    echo "ERROR: ${OUT}/versions.json not found; the gh-pages branch looks incomplete." >&2
    exit 1
fi
# The root redirect to the default alias is written by 'mike set-default'.
if [ ! -f "${OUT}/index.html" ]; then
    echo "ERROR: ${OUT}/index.html not found; the root redirect is missing." >&2
    exit 1
fi

echo "==> ${OUT} contents (top-level):"
ls -1 "$OUT"
echo "==> versions.json:"
cat "${OUT}/versions.json"

if [ -n "${GITHUB_STEP_SUMMARY:-}" ]; then
    echo "Pages content exported from gh-pages at \`${TIP}\`." >> "$GITHUB_STEP_SUMMARY"
fi
