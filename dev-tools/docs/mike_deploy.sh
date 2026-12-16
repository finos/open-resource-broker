#!/bin/bash
set -euo pipefail

# mike_deploy.sh — deploy versioned docs via mike to the gh-pages branch.
#
# Usage:
#   mike_deploy.sh dev [--push]
#       Deploy/update the 'dev' alias from the current working tree.
#
#   mike_deploy.sh release <X.Y> [--push]
#       Deploy version X.Y, update the 'latest' alias, and set latest as default.
#
# The --push flag (optional, must come last) pushes gh-pages to origin. Without
# it nothing is pushed and the branch content is exported to docs/site for a
# local check (PR validation, local testing). Publishing the exported site is
# the job of docs.yml; this script never deploys Pages itself.
#
# Credentials: mike and everything it loads run without any credential. Only
# the final push carries PUSH_AUTH_HEADER (a basic-auth header value), passed as
# one-command git configuration, never written to a config file.
#
# gh-pages is a shared branch, so a push can lose a race. The whole sequence
# (fetch the tip, run mike, push) is retried up to three times, each time on top
# of the new tip. The push is never forced.

MODE="${1:-}"
PUSH=false
MAX_ATTEMPTS=3

case "$MODE" in
    dev)
        VERSION_ARG=""
        PUSH_ARG="${2:-}"
        ;;
    release)
        VERSION_ARG="${2:-}"
        if [ -z "$VERSION_ARG" ]; then
            echo "ERROR: 'release' mode requires a version argument (e.g. mike_deploy.sh release 1.7)" >&2
            exit 1
        fi
        PUSH_ARG="${3:-}"
        ;;
    *)
        echo "ERROR: Unknown mode '${MODE}'. Use: dev [--push] | release <X.Y> [--push]" >&2
        exit 1
        ;;
esac

if [ "${PUSH_ARG:-}" = "--push" ]; then
    PUSH=true
fi

echo "==> mike_deploy.sh: mode=${MODE}${VERSION_ARG:+ version=${VERSION_ARG}} push=${PUSH}"

# Configure git identity in CI (mike needs a committer to write to gh-pages).
if [ -n "${CI:-}" ] || [ -n "${GITHUB_ACTIONS:-}" ]; then
    echo "==> Configuring git identity for CI..."
    git config --global user.name "github-actions[bot]"
    git config --global user.email "github-actions[bot]@users.noreply.github.com"
fi

# mike runs without the push credential; --frozen keeps the lock untouched and
# --no-sync keeps uv from syncing or building the project, so no project hook
# or plugin runs with a credential in its environment.
run_mike() {
    local sub="$1"
    shift
    env -u PUSH_AUTH_HEADER uv run --frozen --no-sync mike "$sub" \
        --config-file docs/mkdocs.yml --branch gh-pages "$@"
}

deploy_once() {
    # The local gh-pages is a throwaway: take the origin tip, forced. The fetch
    # is anonymous. The branch may not exist yet on first deploy.
    echo "==> Checking for gh-pages branch on origin..."
    if git ls-remote --exit-code --heads origin gh-pages >/dev/null 2>&1; then
        echo "==> Found gh-pages on origin, fetching..."
        git fetch --no-tags origin +refs/heads/gh-pages:refs/heads/gh-pages
    else
        echo "==> gh-pages branch not found on origin; mike will initialise it on first deploy."
    fi

    echo "==> Running mike deploy (mode=${MODE})..."
    case "$MODE" in
        dev)
            run_mike deploy dev

            # Set root default to 'dev' only when no 'latest' alias exists yet
            # (pre-first-release). Once a release sets default=latest a dev push
            # must never move it back.
            echo "==> Checking whether a 'latest' alias exists..."
            mike_list=$(run_mike list 2>/dev/null) || mike_list=""
            if grep -q '\blatest\b' <<<"$mike_list"; then
                echo "==> 'latest' alias found; leaving default unchanged."
            else
                echo "==> 'latest' alias not found; setting default to 'dev' so the site root is reachable."
                run_mike set-default dev
            fi
            ;;
        release)
            run_mike deploy --update-aliases "${VERSION_ARG}" latest
            echo "==> Setting 'latest' as default..."
            run_mike set-default latest
            ;;
    esac
    echo "==> mike deploy complete."
}

push_once() {
    if [ -n "${PUSH_AUTH_HEADER:-}" ]; then
        GIT_CONFIG_COUNT=1 \
            GIT_CONFIG_KEY_0="http.https://github.com/.extraheader" \
            GIT_CONFIG_VALUE_0="$PUSH_AUTH_HEADER" \
            git push origin gh-pages
    else
        git push origin gh-pages
    fi
}

attempt=1
while true; do
    deploy_once
    if [ "$PUSH" != "true" ]; then
        break
    fi
    echo "==> Pushing gh-pages to origin (attempt ${attempt} of ${MAX_ATTEMPTS})..."
    if push_once; then
        echo "==> Push complete."
        break
    fi
    if [ "$attempt" -ge "$MAX_ATTEMPTS" ]; then
        echo "ERROR: gh-pages push failed after ${MAX_ATTEMPTS} attempts." >&2
        exit 1
    fi
    sleep_for=$((5 * attempt))
    echo "==> Push rejected; retrying on the new tip in ${sleep_for}s..."
    sleep "${MIKE_RETRY_SLEEP:-$sleep_for}"
    attempt=$((attempt + 1))
done

if [ "$PUSH" != "true" ]; then
    bash "$(dirname "$0")/export_pages.sh" --ref gh-pages
    echo "==> mike_deploy.sh complete. docs/site is ready for a local check."
else
    echo "==> mike_deploy.sh complete."
fi
