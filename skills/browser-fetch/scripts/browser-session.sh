#!/usr/bin/env bash
# Start/stop a headed Chrome session for the browser-fetch worker.
#   browser-session.sh start          prints "<display> <cdp-port>"
#   browser-session.sh stop <display>
set -euo pipefail

case "${1:-}" in
  start)
    used=" $(agent-gui list 2>/dev/null | grep -oE ':[0-9]+' | tr -d ':' | tr '\n' ' ' || true)"
    for n in $(seq 900 999); do
      case "$used" in *" $n "*) ;; *) break ;; esac
    done
    agent-gui start "$n" 1280x800 >/dev/null
    agent-gui browser "$n" >/dev/null
    for _ in $(seq 60); do
      curl -fs "http://127.0.0.1:$((9300 + n))/json/version" >/dev/null 2>&1 && break
      sleep 0.2
    done
    echo "$n $((9300 + n))"
    ;;
  stop)
    agent-gui stop "${2:?display number required}"
    ;;
  *) echo "usage: $0 start | stop <display>" >&2; exit 2 ;;
esac
