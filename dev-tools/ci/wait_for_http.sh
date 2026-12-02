#!/usr/bin/env bash
# Wait until an HTTP endpoint answers with a success status.
#
# usage: wait_for_http.sh <url> <max_seconds> [pid] [extra curl args...]
#
# Polls with exponential backoff (0.2s doubling to 2s). When <pid> is given
# (use "" for none) it is checked every round, so a server that died is
# reported at once instead of after the whole timeout.
#
# Exit codes: 0 ready, 1 timed out, 2 the watched process exited.
set -uo pipefail

if [[ $# -lt 2 ]]; then
  echo "usage: $0 <url> <max_seconds> [pid] [extra curl args...]" >&2
  exit 64
fi

url="$1"
max_seconds="$2"
pid="${3:-}"
shift $(( $# < 3 ? $# : 3 ))

deadline_ms=$(( max_seconds * 1000 ))
waited_ms=0
delay_ms=200

while :; do
  if curl -sf "$@" "$url" >/dev/null 2>&1; then
    exit 0
  fi
  if [[ -n "$pid" ]] && ! kill -0 "$pid" 2>/dev/null; then
    echo "ERROR: process $pid exited before $url became ready" >&2
    exit 2
  fi
  if (( waited_ms >= deadline_ms )); then
    echo "ERROR: $url not ready after ${max_seconds}s" >&2
    exit 1
  fi
  sleep "$(printf '%d.%03d' $(( delay_ms / 1000 )) $(( delay_ms % 1000 )))"
  waited_ms=$(( waited_ms + delay_ms ))
  delay_ms=$(( delay_ms * 2 > 2000 ? 2000 : delay_ms * 2 ))
done
