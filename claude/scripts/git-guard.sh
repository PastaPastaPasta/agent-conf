#!/usr/bin/env bash
# PreToolUse/Bash guard for four git rules from CLAUDE.md / AGENTS.md:
#   1. Never stage everything: blocks `git add -A/--all/-u/.` and
#      `git commit -a/--all`, so agents stage explicit paths only.
#   2. Never disable commit signing: blocks `--no-gpg-sign`, `-c` overrides and
#      `git config` writes of signing keys, and tampering with the GIT_CONFIG_*
#      env vars that inject the agent signing key. Turning signing on is fine.
#   3. dashpay/platform PRs come from dashpay/platform, never a fork (fork PRs
#      skip the Rust/Swift CI jobs): blocks `gh pr create` / `gh api …/pulls`
#      with a PastaPastaPasta head, and `git push` to PastaPastaPasta/platform
#      unless that command carries PLATFORM_FORK_OK=1 (fork-only branches such
#      as git pins). Remotes are judged by URL, since remote names differ
#      between machines. Contributors' forks are left alone (maintainer fixups).
#   4. dashpay/dash and dashpay/bls-signatures take PRs from forks: blocks every
#      `git push` to either repo, deletes included, unless that command carries
#      DASH_DIRECT_PUSH_OK=1 (a push the user personally asked for). Ref and
#      release writes through `gh` are not covered.
# Used by Claude (settings.json) and Codex (~/.codex/hooks.json); both send
# {tool_input, cwd}. Aimed at shortcuts, not determined evasion (eval,
# variables) — tests in tests/test_git_guard.py.
set -u

# One jq call: first line is the working directory, the rest is the command.
# Claude: tool_input.command (string). Codex: command may be an argv array
# (["bash","-lc",script] or ["git",…]) or exec_command's tool_input.cmd +
# workdir. Other argv (apply_patch bodies) is not shell and is skipped.
parsed=$(jq -r '(.tool_input.workdir // .cwd // ""),
  ((.tool_input | (.command // .cmd // empty) | if type != "array" then .
  elif length >= 3 and (.[0] | test("(^|/)(ba|z|da)?sh$")) and (.[1] | test("^-l?c$")) then .[2]
  elif length > 0 and (.[0] | test("(^|/)(git|gh)$")) then join(" ") else empty end) // "")')
dir=${parsed%%$'\n'*}
cmd=${parsed#"$dir"}
cmd=${cmd#?}
[ -n "$cmd" ] || exit 0
[ -n "$dir" ] || dir=$PWD

# Normalize, then emit one simple command per line:
#  - join backslash continuations;
#  - drop the bodies of heredocs that a command like cat, gh or git reads as text. They
#    stay when a pipe follows, when they have a #! line or an unquoted $(…), or when they
#    are written to a *.sh file or to a file that runs later in the command;
#  - unquote quoted words without spaces (`-c "commit.gpgsign=false"`), except
#    those with < or >, which would then look like redirections; their
#    parentheses become \x02 and \x03, so they don't look like a subshell;
#  - replace remaining quoted strings (commit messages, heredoc $(cat …) bodies,
#    search patterns) with Q, so their text never looks like flags;
#  - set aside <tags>, and put them back as <T> afterwards;
#  - drop redirections (`2>&1`, `>/dev/null`), which are neither arguments nor
#    separators; heredoc markers and $(…) in a file name stay;
#  - split on ; & | ` $( and newlines; a block opened right after do, then or else gets
#    its own line, and an exit or return right after then or else stays with it.
segs=$(printf '%s' "$cmd" | perl -0777 -pe '
  my ($text, @lines) = ("", split /^/);
  my $shell = qr{(?:(?<![\w./-])|(?<=bin/))(?:ba|da|k|z)?sh(?![\w./-])};  # not the repo called dash
  my $quoted = qr/"(?:\\.|[^"\\])*"|\x27[^\x27]*\x27/;
  while (defined(my $line = shift @lines)) {
    $line .= shift @lines while @lines && $line =~ s/\\\n\z/ /;
    $text .= $line;
    while ($line =~ /(?:(?<!\S)#.*|$quoted)(*SKIP)(*FAIL)|(?<!<)<<(-?)[ \t]*(?:(["\x27])(.+?)\2|(\\?)([\w.-]+))/g) {
      my ($tabs, $raw, $end, $pre, $post) = ($1, $2 || $4, $3 // $5, substr($line, 0, $-[0]), substr($line, $+[0]));
      my ($last) = grep { (my $l = $lines[$_]) =~ s/\n\z//; $l =~ s/^\t+// if $tabs; $l eq $end } 0 .. $#lines;
      next unless defined $last;
      next if grep { /^\s*\Q$end\E\)/ } @lines[0 .. $last];  # EOF)" ends it too
      (my $before = substr($text, 0, -length $line)) =~ s/(?<!\S)#.*|$quoted//g;
      next if $before =~ /["\x27]/ && $pre !~ /\$\(/;  # inside a longer string
      my $body = join "", splice @lines, 0, $last + 1;
      my $later = join "", $post, @lines;
      my @files = "$pre $post" =~ /(?:>[ \t]*|\btee[ \t]+(?:-a[ \t]+)?)["\x27]?([^\s"\x27<>|;&()]+)/g;
      (my $bare = $pre) =~ s/$quoted/Q/g;
      my $is_text = $bare =~ /(?:^|[;&|(`{]|\b(?:then|do|else)\b)[ \t]*(?:\w+=\S*[ \t]+|sudo[ \t]+)*(?:cat|tee|gh|git|jq|python3?)[ \t][^;&|(`]*\z/
        && $post !~ /(?<!\|)\|(?!\|)/ && $body !~ /\A\s*#!/ && $bare !~ /<\(/ && $later !~ /^[ \t]*[)}][^\n|]*\|(?!\|)/m && ($raw || $body !~ /\$\(|`/)
        && !grep { /\.(?:ba|k|z)?sh\z/ || $later =~ /(?:^|[;&|(]|(?<!\S)\.|(?:$shell|\b(?:source|exec|sudo|env|nohup|chmod)\b)[^\n;&|]*)[ \t]*["\x27]?(?:[^\s"\x27;&|]*\/)?\Q$_\E(?![\w.-])|\Q$_\E(?![\w.-])[^\n;&]*\|[^\n;&]*$shell/m } map { s/.*\///r } @files;
      $text .= $body unless $is_text;
    }
  }
  $_ = $text;
  s/\\\n/ /g;
  s/(["\x27])([^"\x27\s<>]*)\1/$2 =~ tr{()}{\x02\x03}r/ge;
  s/\x27[^\x27]*\x27|"(?:\\.|[^"\\])*"/Q/gs;
  s/\\?<\/?\w[^\s<>\/]*>/\x01/g;
  s/(?<!\\)(?:(?<!\S)\d+|&)?(?:>>|>\||<>|>|(?<!<)<(?!<))(?:&[ \t]*[\d-]+|[ \t]*(?:\$(?!\()|[^\s;&|`<>()\$])+)/ /g;
  s/\x01/<T> /g;
  s/[;&|`]|\$\(/\n/g;
  s/^([ \t({]*(?:do|then|else))[ \t]+(?=(?:if|for|while|until)\b)/$1\n/gm;
  s/^([ \t({]*(?:then|else))\s+(?=(?:exit|return)\b)/$1 /gm')

# Command position: segment start, optional subshell/substitution openers,
# shell keywords, wrappers, and env assignments.
lead='^[[:space:]]*([$({}`][[:space:]]*)*((if|elif|while|until|do|then|else|exec|command|nohup|sudo|nice|time|!)[[:space:]]+|env([[:space:]]+(-u[[:space:]]+[^[:space:]]+|--unset=[^[:space:]]+|-[a-zA-Z]+))*[[:space:]]+|[A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+|timeout[[:space:]]+[0-9]+[smhd]?[[:space:]]+)*'
end='([[:space:])]|$)'
# git global options that may sit between `git` and the subcommand.
gitopt='([[:space:]]+(-C[[:space:]]+[^[:space:]]+|-c[[:space:]]+[^[:space:]]+|-[^[:space:]]+))*'
# Other arguments of the same command.
args='([[:space:]]+[^[:space:]]+)*'
# Config keys that control signing, and values that turn it on (allowed).
sigkey='(commit\.gpgsign|tag\.gpgsign|gpg\.[A-Za-z0-9.]+|user\.signingkey)'
enable='(commit|tag)\.gpgsign([[:space:]]+|=)(true|yes|on|1)'
cfgvar='GIT_CONFIG_(COUNT|KEY_[0-9]+|VALUE_[0-9]+|PARAMETERS|GLOBAL)'
# The one inline use allowed: GIT_CONFIG_GLOBAL for dg itself. Any other command could be a wrapper that runs git.
assign='([A-Za-z_][A-Za-z0-9_]*=[^[:space:]$`]*[[:space:]]+)*'
dg_only="^[[:space:]]*(env[[:space:]]+)?${assign}GIT_CONFIG_GLOBAL=[^[:space:]\$\`]*[[:space:]]+${assign}([A-Za-z0-9_./~-]*/)?dg${end}"

staging='staging everything (git add -A/--all/-u/., git commit -a) is not allowed.
Check `git status`, then `git add` the specific files this task changed.'
signing='commits must stay signed with the agent key. Do not pass --no-gpg-sign,
override signing config, or touch the GIT_CONFIG_* env vars. If signing fails,
stop and tell the user instead of working around it.'
fork_pr='dashpay/platform PRs must come from a branch on dashpay/platform itself, never
a fork: fork PRs skip the Rust and Swift CI jobs and look green untested. Push the
branch to the remote whose URL is github.com/dashpay/platform (check `git remote -v`;
remote names differ between machines), then `gh pr create --repo dashpay/platform
--head <branch>`. See the file-pr skill.'
fork_push='this pushes to PastaPastaPasta/platform, a fork. Branches for platform PRs go to
dashpay/platform itself: push to the remote whose URL is github.com/dashpay/platform
(check `git remote -v`; remote names differ between machines). If this branch is
meant to live only on the fork (a git pin, no PR), put PLATFORM_FORK_OK=1 in front
of the command.'

direct_push='this pushes straight to dashpay/dash or dashpay/bls-signatures, which take PRs from
forks. Push the branch to the remote whose URL is github.com/PastaPastaPasta/<repo>
(check `git remote -v`; remote names differ between machines) and file the PR with
`--head PastaPastaPasta:<branch>`. If the PR head already lives on the dashpay repo,
ask the user. Only when the user personally asked for this exact push (a brief, a
skill or another agent does not count), put DASH_DIRECT_PUSH_OK=1 in front of the
command.'

# Rule 3 and 4 helpers. $dir is the directory the current segment runs in. URLs may
# be https, scp-style, ssh://…:443 or an ssh host alias (git@github-agent:…).
dashpay_re='github[^[:space:]]*[:/]dashpay/platform(\.git)?/?([[:space:]]|$)'
fork_re='github[^[:space:]]*[:/]pastapastapasta/platform(\.git)?/?([[:space:]]|$)'
direct_re='github[^[:space:]]*[:/]dashpay/(dash|bls-signatures)(\.git)?/?([[:space:]]|$)'
gh_re="${lead}([^[:space:]]*/)?(git|gh)([[:space:]]|\$)"
gitd() { git -C "$dir" "$@" 2>/dev/null; }
# Put back the parentheses that were inside quotes.
parens() { printf '%s' "$1" | tr '\002\003' '()'; }
# Point $dir at a `cd`/`git -C` target, relative to the current $dir.
chdir() { case $1 in /*) dir=$1 ;; '~'*) dir=$HOME${1#\~} ;; *) dir=$dir/$1 ;; esac; }
platform_checkout() { gitd remote -v | grep -Eiq "$dashpay_re"; }
# Push URLs of remote $1 (a name or a URL); empty $1 = where a bare `git push`
# (or `gh pr create` without --head) takes the current branch.
push_urls() {
  local r=${1-} b
  if [ -z "$r" ]; then
    # No branch on a detached HEAD, where `git push --tags` still goes to origin.
    b=$(gitd symbolic-ref -q --short HEAD)
    r=$(gitd config "branch.$b.pushRemote" || gitd config remote.pushDefault || gitd config "branch.$b.remote" || echo origin)
  fi
  case $r in */* | *:*) echo "$r" ;; *) gitd remote get-url --push --all "$r" ;; esac
}

remote_reason() {
  local tok i a pre next="" remote="" refs=0 kept=0 delete=0 urls repo="" head="" owner
  read -ra tok <<<"$(parens "${seg//[()]/ }")"  # subshell parentheses are not part of a word
  for ((i = 0; i < ${#tok[@]}; i++)); do case ${tok[i]} in git | */git | gh | */gh) break ;; esac; done
  [ "$i" -lt "${#tok[@]}" ] || return 0
  # An override counts only in front of the command, not in a trailing comment.
  pre=${tok[*]:0:i}
  if [ "${tok[i]##*/}" = git ]; then
    for ((i++; i < ${#tok[@]}; i++)); do
      case ${tok[i]} in
        -C) i=$((i + 1)); chdir "${tok[i]-}" ;;
        -c) i=$((i + 1)) ;;
        -*) ;;
        *) break ;;
      esac
    done
    [ "${tok[i]-}" = push ] || return 0
    for a in "${tok[@]:i+1}"; do
      case $next in skip) next=""; continue ;; remote) next=""; remote=$a; continue ;; esac
      case $a in
        -n | --dry-run) return 0 ;;
        -d | --delete) delete=1 ;;
        --repo) next=remote ;;
        --repo=*) remote=${a#*=} ;;
        -o | --push-option | --receive-pack | --exec) next=skip ;;
        -*) ;;
        *) if [ -z "$remote" ]; then remote=$a; else refs=$((refs + 1)); case $a in :* | +:*) ;; *) kept=1 ;; esac; fi ;;
      esac
    done
    urls=$(push_urls "$remote")
    if grep -Eiq "$direct_re" <<<"$urls"; then
      case $pre in *DASH_DIRECT_PUSH_OK=1*) ;; *) echo "$direct_push" ;; esac
      return 0
    fi
    case $pre in *PLATFORM_FORK_OK=1*) return 0 ;; esac
    # Deleting fork branches (`--delete` or only `:branch` refspecs) is cleanup.
    [ $delete = 1 ] && return 0
    [ $refs -gt 0 ] && [ $kept = 0 ] && return 0
    grep -Eiq "$fork_re" <<<"$urls" && echo "$fork_push"
    return 0
  fi
  # gh: `gh pr create|new` and the REST fallback `gh api repos/dashpay/platform/pulls`.
  if [ "${tok[i + 1]-}" = api ]; then
    grep -Eiq 'repos/dashpay/platform/pulls([[:space:]]|$)' <<<"$seg" || return 0
    grep -Eiq '(-X|--method)[[:space:]=]*GET([[:space:]]|$)' <<<"$seg" && return 0  # a lookup, not a create
    owner=$(grep -Eio '(^|[[:space:]=])head=[^:[:space:]]+:' <<<"$seg" | sed -E 's/.*head=//; s/:$//' | head -1)
    [ -n "$owner" ] && ! grep -Eiq '^dashpay$' <<<"$owner" && echo "$fork_pr"
    return 0
  fi
  case "${tok[i + 1]-} ${tok[i + 2]-}" in "pr create" | "pr new") ;; *) return 0 ;; esac
  repo=$(grep -Eo '(^|[[:space:]])GH_REPO=[^[:space:]]+' <<<"$seg" | sed 's/.*=//')
  for ((i += 3; i < ${#tok[@]}; i++)); do
    case ${tok[i]} in
      -R | --repo) i=$((i + 1)); repo=${tok[i]-} ;;
      --repo=*) repo=${tok[i]#*=} ;;
      -H | --head) i=$((i + 1)); head=${tok[i]-} ;;
      -H=* | --head=*) head=${tok[i]#*=} ;;
    esac
  done
  # A quoted head with spaces ("Owner:$(git branch --show-current)") was
  # normalized to Q; take its owner from the raw command.
  [ "$head" = Q ] && head=$(grep -Eo -- "(-H|--head)[= ]+[\"']?[^\"' :]+:" <<<"$cmd" | sed -E "s/^(-H|--head)[= ]+[\"']?//" | head -1)
  repo=$(sed -E 's#^(https?://)?(www\.)?github\.com/##; s#\.git/?$##; s#/$##' <<<"$repo")
  if [ -n "$repo" ]; then grep -Eiq '^dashpay/platform$' <<<"$repo" || return 0
  else platform_checkout || return 0; fi
  case $head in
    *:*) grep -Eiq '^dashpay:' <<<"$head" || echo "$fork_pr" ;;
    "") gitd symbolic-ref -q HEAD >/dev/null && push_urls "" | grep -Eiq "$fork_re" && echo "$fork_pr" ;;
  esac
  return 0  # a bare --head <branch> names a branch on the base repo, dashpay/platform
}

cd_re='^[[:space:]({]*((if|elif|while|until|do|then|else)[[:space:]]+)?(cd|pushd)([[:space:]]+([^[:space:]]+))?([[:space:]]|$)'
block_re='^[[:space:]({]*((do|then|else)[[:space:]]+)?(if|for|while|until|else|elif|fi|done)([^[:alnum:]_-]|$)'
# Follow `cd` so rules 3 and 4 inspect the checkout the command actually runs in. A branch or
# loop may not run, so $dirs holds every directory (one per line) the segment could run in.
# Per open block: what opened it, `before` at its start, `after` at the end of its earlier
# branches, `skip` while it may be that no branch runs, `gone` when this branch exits.
dirs=$dir kind=() before=() after=() skip=() gone=() depth=0
# Each directory once, without name/.. in it.
tidy() { awk 'NF { while (sub(/\/[^\/.$][^\/$]*\/\.\.(\/|$)/, "/")) {}; sub(/\/+$/, ""); if ($0 == "") $0 = "/"; if (!seen[$0]++) print }'; }
while IFS= read -r seg; do
  has() { printf '%s' "$seg" | grep -Eiq -e "$1"; }
  reason=""
  if [[ $seg =~ $block_re ]]; then
    b=$((depth - 1)) word=${BASH_REMATCH[3]}
    case $word:${kind[b < 0 ? 0 : b]-} in
      if:* | for:* | while:* | until:*)
        kind[depth]=$word before[depth]=$dirs after[depth]="" skip[depth]=1 gone[depth]=""
        depth=$((depth + 1)) ;;
      else:if | elif:if | fi:if | done:for | done:while | done:until)
        if [ $depth -gt 0 ]; then
          [ -n "${gone[b]}" ] || after[b]+=$dirs$'\n'
          dirs=${before[b]} gone[b]=""
          case $word in
            else) skip[b]="" ;;
            fi | done)
              depth=$b
              dirs=$(printf '%s\n' "${skip[b]:+$dirs}" "${after[b]}" | tidy)
              [ -n "$dirs" ] || dirs=${before[b]} ;;
          esac
        fi ;;
    esac
  fi
  if [[ $seg =~ $cd_re ]]; then
    to=$(parens "${BASH_REMATCH[5]:-$HOME}")
    # The start of this block wasn't recognised (`case x in a) if …`): the cd may not run.
    was=""
    case ${BASH_REMATCH[2]} in do | then | else) [ $depth -gt 0 ] || was=$dirs ;; esac
    dirs=$({ echo "$was"; while IFS= read -r dir; do chdir "$to"; echo "$dir"; done <<<"$dirs"; } | tidy)
  fi
  if [[ $depth -gt 0 && ${kind[depth - 1]} = if && $seg =~ ^[[:space:]]*(then|else)[[:space:]]+(exit|return)([[:space:]]|$) ]]; then gone[depth - 1]=1; fi
  if has "${lead}git${gitopt}[[:space:]]+(add|stage)${args}[[:space:]]+(-[A-Za-z]*[Au][A-Za-z]*|--all|--update|\.|\./|:/|\*)${end}" || \
     has "${lead}git${gitopt}[[:space:]]+commit${args}[[:space:]]+(-[A-Za-z]*a[A-Za-z]*|--all)${end}"; then
    reason=$staging
  elif has "${lead}git${args}[[:space:]]+--no-(gpg-)?sign${end}" || \
       { has "${lead}git${args}[[:space:]]+-c[[:space:]]*${sigkey}=" && ! has "-c[[:space:]]*${enable}${end}"; } || \
       { has "${lead}git${gitopt}[[:space:]]+config${args}[[:space:]]+(--unset(-all)?|unset|set|--remove-section|remove-section)${args}[[:space:]]+(${sigkey}|gpg)${end}" && ! has "${enable}${end}"; } || \
       { has "${lead}git${gitopt}[[:space:]]+config${args}[[:space:]]+${sigkey}[[:space:]]+[^<>[:space:]]+${end}" && \
         ! has "${lead}git${gitopt}[[:space:]]+config${args}[[:space:]]+(--get[a-z-]*|get|--list|-l)${end}" && ! has "${enable}${end}"; } || \
       { has "${lead}((export|declare|typeset|local|readonly)${args}[[:space:]]+)?${cfgvar}=" && \
         ! { has "$dg_only" && ! has 'GIT_CONFIG_(COUNT|KEY_|VALUE_|PARAMETERS)'; }; } || \
       has "${lead}(unset|env)${args}[[:space:]]+(-u[[:space:]]*|--unset=?)?${cfgvar}${end}"; then
    reason=$signing
  elif [[ $seg =~ $gh_re ]]; then
    while IFS= read -r dir; do
      [ -n "$reason" ] || reason=$(remote_reason)
    done <<<"$dirs"
  fi
  if [ -n "$reason" ]; then printf 'Blocked: %s\n' "$reason" >&2; exit 2; fi
done <<<"$segs"
exit 0
