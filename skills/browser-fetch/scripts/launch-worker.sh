#!/usr/bin/env bash
# Shell-only launcher for the browser-fetch worker (T3 callers use delegate_task instead).
#   launch-worker.sh --url URL --want "..." --outdir DIR [--model strix-inkling/glimmer]
# Runs an OpenCode agent with the worker brief from SKILL.md and prints the
# resulting result.json summary. Needs: opencode, agent-gui, node.
set -euo pipefail
URL=""; WANT=""; OUTDIR=""; MODEL="strix-inkling/glimmer"
while [ $# -gt 0 ]; do
  case "$1" in
    --url) URL="$2"; shift 2 ;;
    --want) WANT="$2"; shift 2 ;;
    --outdir) OUTDIR="$2"; shift 2 ;;
    --model) MODEL="$2"; shift 2 ;;
    *) echo "unknown arg: $1" >&2; exit 2 ;;
  esac
done
[ -n "$URL" ] && [ -n "$WANT" ] && [ -n "$OUTDIR" ] || { echo "usage: $0 --url URL --want TEXT --outdir DIR [--model MODEL]" >&2; exit 2; }
SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$OUTDIR"
PROMPT="You are the browser-fetch worker. Fetch one URL for a calling agent, with no human in the loop.

- URL: $URL
- Want: $WANT
- Output directory: $OUTDIR (create it)

Follow the browser-fetch skill at $SKILL_DIR/SKILL.md: cheap paths first with $SKILL_DIR/scripts/cheap-fetch.py, then a headed Chrome session via $SKILL_DIR/scripts/browser-session.sh driven by $SKILL_DIR/scripts/cdp-fetch.mjs. If a simple captcha or bot check appears, solve it yourself in the browser (checkbox, image grid, text, or audio challenge — audio only with a local ASR tool, never by guessing), up to 3 attempts counting VERIFY rejections. Stop on login walls, paid paywalls, or explicit blocks.

Write result.json in the output directory in the shape the skill defines, with a short log of every step, save the fetched content and a final screenshot, and stop the browser session. Your final message must state the status, the final URL, and the file paths. Do not fetch anything beyond this one URL and its cheap-path resolvers."
opencode run --model "$MODEL" --auto --format json --title browser-fetch "$PROMPT" > "$OUTDIR/worker-output.jsonl"
cat "$OUTDIR/result.json" 2>/dev/null || { echo "worker produced no result.json" >&2; exit 1; }
