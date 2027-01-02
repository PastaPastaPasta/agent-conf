#!/usr/bin/env bash
# PreToolUse/Bash guard for cloud-compute Boat.dev / fbox rules:
#   1. Never create Boat `xlarge` sandboxes (`--type xlarge` is banned, $0.20/h).
#   2. Never create Boat sandboxes with `--no-auto-stop` (unbounded billing).
#   3. `boat new/run --from <snapshot>` must pass an explicit `--type small|default|large`
#      so older `xlarge` snapshots (e.g. dwd-gates-base-1128) cannot inherit `xlarge`.
#   4. Plain `boat new` / `boat run` (without `--from`) bypasses `fbox` local-first
#      placement: use `fbox new` / `fbox run` instead (set BOAT_DIRECT_OK=1 only if
#      off-LAN Boat isolation is explicitly required).
#   5. `fbox new` / `fbox run` with `--cloud` bypasses the local fleet: drop `--cloud`
#      so `fbox` tries local hosts first and falls back to Boat automatically (set
#      FBOX_CLOUD_OK=1 only if off-LAN isolation is explicitly required).
#   6. Max 2 concurrent Boat.dev sandboxes per thread (`--count > 2` is blocked here;
#      live per-thread count is enforced by `bin/boat-cli-guard`).
# Used by Claude (settings.json) and Codex (~/.codex/hooks.json); tests in tests/test_boat_guard.py.
set -u

parsed=$(jq -r '((.tool_input | (.command // .cmd // empty) | if type != "array" then .
  elif length >= 3 and (.[0] | test("(^|/)(ba|z|da)?sh$")) and (.[1] | test("^-l?c$")) then .[2]
  elif length > 0 and (.[0] | test("(^|/)(boat|fbox)$")) then join(" ") else empty end) // "")')
[ -n "$parsed" ] || exit 0

# Single escape-aware quote pass + split on shell separators AND subshell/substitution parens.
segs=$(printf '%s' "$parsed" | perl -0777 -pe '
  s/\\\n/ /g;
  s/\x27([^\x27]*)\x27|"((?:\\.|[^"\\])*)"/my $v = defined $1 ? $1 : $2; $v =~ m{[\s\\\x27"&|;`\$()]} ? "Q" : $v/ges;
  s/[;&|`()]|\$\(/\n/g')

block() {
  printf 'Blocked by boat-guard: %s\n' "$1" >&2
  exit 2
}

exported_direct_ok=0
exported_cloud_ok=0

check_seg() {
  local seg=$1
  local tok i bin="" sub="" has_help=0 has_xlarge=0 has_no_autostop=0 has_from=0 has_type=0 has_cloud=0 has_count=0 req_count=1
  local has_direct_ok=$exported_direct_ok has_cloud_ok=$exported_cloud_ok next="" a

  read -ra tok <<<"$seg"
  [ "${#tok[@]}" -gt 0 ] || return 0

  # Track `export BOAT_DIRECT_OK=1` / `export FBOX_CLOUD_OK=1` across segments.
  if [ "${tok[0]}" = "export" ]; then
    for ((i = 1; i < ${#tok[@]}; i++)); do
      case ${tok[i]} in
        BOAT_DIRECT_OK=1) exported_direct_ok=1 ;;
        FBOX_CLOUD_OK=1) exported_cloud_ok=1 ;;
      esac
    done
    return 0
  fi

  # Walk leading keywords, wrappers (and their options), and env assignments to find the actual binary.
  i=0
  while [ "$i" -lt "${#tok[@]}" ]; do
    a=${tok[i]}
    case $a in
      if | elif | while | until | do | then | else | exec | command | nohup | time | '!')
        i=$((i + 1)) ;;
      sudo | env | nice | timeout)
        i=$((i + 1))
        while [ "$i" -lt "${#tok[@]}" ]; do
          case ${tok[i]} in
            -u | -n | -s | -k | -C | -g) i=$((i + 2)) ;;
            -*) i=$((i + 1)) ;;
            [0-9]*[smhd] | [0-9]*)
              if [ "$a" = "timeout" ]; then i=$((i + 1)); else break; fi ;;
            *) break ;;
          esac
        done ;;
      BOAT_DIRECT_OK=1)
        has_direct_ok=1
        i=$((i + 1)) ;;
      FBOX_CLOUD_OK=1)
        has_cloud_ok=1
        i=$((i + 1)) ;;
      *=*)
        i=$((i + 1)) ;;
      boat | */boat | fbox | */fbox)
        bin=${a##*/}
        break ;;
      *)
        return 0 ;;
    esac
  done
  [ -n "$bin" ] || return 0

  for ((i++; i < ${#tok[@]}; i++)); do
    a=${tok[i]}
    case $next in
      type)
        next=""
        has_type=1
        [ "$a" = "xlarge" ] && has_xlarge=1
        continue ;;
      from)
        next=""
        has_from=1
        continue ;;
      count)
        next=""
        has_count=1
        req_count=$a
        continue ;;
      skip)
        next=""
        continue ;;
    esac
    case $a in
      --) break ;;
      -h | --help) has_help=1 ;;
      --type) next=type ;;
      --type=*)
        has_type=1
        [ "${a#*=}" = "xlarge" ] && has_xlarge=1 ;;
      --from) next=from ;;
      --from=*) has_from=1 ;;
      --count) next=count ;;
      --count=*)
        has_count=1
        req_count=${a#*=} ;;
      --no-auto-stop) has_no_autostop=1 ;;
      --cloud) has_cloud=1 ;;
      --api-url | --org | --key-file | --ttl | --name | --host | --os | --arch | --cpus | --memory-mib | --push | --timeout | --env | -e | --label)
        next=skip ;;
      -*) ;;
      *)
        if [ -z "$sub" ]; then
          sub=$a
        fi ;;
    esac
  done

  [ "$has_help" -eq 1 ] && return 0

  if [ "$bin" = "boat" ]; then
    case $sub in
      new | run | fork)
        if [ "$has_xlarge" -eq 1 ]; then
          block '`boat --type xlarge` is banned ($0.20/h). Use `fbox new --type xlarge` for free local 16c/32G, or cap Boat at `--type large`.'
        fi
        if [ "$has_no_autostop" -eq 1 ]; then
          block '`boat --no-auto-stop` is banned (unbounded billing). Pass an explicit `--ttl` (e.g. `--ttl 7200`) and use `boat extend` if needed.'
        fi
        if [ "$has_from" -eq 1 ] && [ "$has_type" -eq 0 ]; then
          block '`boat --from <snapshot>` must pass an explicit `--type large` (or `default`/`small`) so older `xlarge` snapshots do not inherit `xlarge`.'
        fi
        if [ "$has_count" -eq 1 ]; then
          if ! [[ "$req_count" =~ ^[0-9]+$ ]] || [ "$req_count" -lt 1 ] || [ "$req_count" -gt 2 ]; then
            block "--count must be between 1 and 2 (requested $req_count; max 2 concurrent Boat.dev sandboxes per thread). Use minimal necessary compute and confirm shutdown of finished boxes first."
          fi
        fi
        if [ "$sub" != "fork" ] && [ "$has_from" -eq 0 ] && [ "$has_direct_ok" -eq 0 ]; then
          block 'do not call `boat new`/`boat run` directly for plain VMs — use `fbox new` / `fbox run`, which places on the local fleet first and falls back to Boat automatically when full. (Set BOAT_DIRECT_OK=1 only if off-LAN isolation is explicitly required.)'
        fi ;;
    esac
  elif [ "$bin" = "fbox" ]; then
    case $sub in
      new | run)
        if [ "$has_cloud" -eq 1 ] && [ "$has_cloud_ok" -eq 0 ]; then
          block 'do not pass `--cloud` to `fbox` — drop `--cloud` so `fbox` uses local fleet capacity first and falls back to Boat automatically if full. (Set FBOX_CLOUD_OK=1 only if off-LAN isolation is explicitly required.)'
        fi ;;
    esac
  fi
}

while IFS= read -r seg; do
  [ -n "$seg" ] || continue
  check_seg "$seg"
done <<<"$segs"

exit 0
