"""Cases for claude/scripts/git-guard.sh: 2 = blocked, 0 = allowed."""
import atexit, json, pathlib, shutil, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor

GUARD = pathlib.Path(__file__).resolve().parent.parent / "claude/scripts/git-guard.sh"

CASES = [
    (2, "git add -A"),
    (2, "git add ."),
    (2, "git add --all"),
    (2, "git add -u"),
    (2, "git -C repo add --all"),
    (2, "cd x && git add -A && git commit -m hi"),
    (2, "git add -- ."),
    (2, "git add -Av"),
    (2, "git add :/"),
    (2, 'git commit -am "msg"'),
    (2, "git commit -a -m msg"),
    (2, "git commit --all"),
    (0, "git add foo.txt bar/baz.py"),
    (0, "git add ./src/main.rs"),
    (0, "git add -p foo"),
    (0, 'git add src/ && git commit -m "x"'),
    (0, 'git commit -m "fix a bug"'),
    (0, "git commit --amend --no-edit"),
    (0, "git commit -m msg -S"),
    (0, "git status"),
    (0, "echo git add -A"),
    # signing
    (2, "git commit --no-gpg-sign -m msg"),
    (2, "git -C repo commit -m msg --no-gpg-sign"),
    (2, "git rebase --no-gpg-sign main"),
    (2, "git tag --no-sign v1"),
    (2, "git -c commit.gpgsign=false commit -m msg"),
    (2, "git -c commit.gpgSign=false commit -m msg"),
    (2, "git -c gpg.format=openpgp commit -m msg"),
    (2, "git config commit.gpgsign false"),
    (2, "git config --global user.signingkey ~/.ssh/other.pub"),
    (2, "git config --local gpg.format openpgp"),
    (2, "git config --unset user.signingkey"),
    (2, "git config unset commit.gpgsign"),
    (2, "git config set commit.gpgsign false"),
    (2, "GIT_CONFIG_COUNT=0 git commit -m msg"),
    (2, "export GIT_CONFIG_COUNT=0"),
    (2, "unset GIT_CONFIG_COUNT GIT_CONFIG_KEY_0"),
    (2, "env -u GIT_CONFIG_COUNT git commit -m msg"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null git commit -m msg"),
    (0, "git config user.signingkey"),
    (0, "git config --get commit.gpgsign"),
    (0, "git config user.signingkey 2>/dev/null"),
    (0, "git config --get-all gpg.format"),
    (0, "git config user.name pasta"),
    (0, "git config --list"),
    (0, "git log --format='%h %G?' -3"),
    (0, "git commit -S -m msg"),
    (0, "echo $GIT_CONFIG_COUNT"),
    (0, "env | grep GIT_CONFIG_"),
    # redirections
    (2, "git add -A 2>&1"),
    (2, "git add . >/dev/null"),
    (2, "git commit -a -m msg 2>&1 | tail -3"),
    (2, "git add 2>/dev/null -A"),
    (0, "git add foo.txt 2>&1"),
    (0, "git diff > ./-A"),
    (0, "git commit -F - <<'EOF'\nfix: a > b\nEOF"),
    # > and < inside a word are not redirections
    (2, 'git commit --author="Foo<f@x.y>" -a -m msg'),
    (2, 'git commit -m "<wip>" --no-gpg-sign'),
    (2, 'git commit -m "a=>" -a'),
    (2, "git commit -m \\<wip\\> -a"),
    (2, "echo x > $(git add -A)"),
    (2, "git commit -m wip\\> --no-gpg-sign"),
    (0, "cat > /tmp/b.md <<'EOF'\ngit config user.signingkey <key>\nEOF"),
    (0, "cat > /tmp/b.md <<'EOF'\n> Never git add -A here\nEOF"),
    (0, "cat > /tmp/b.md <<'EOF'\n<li>Never git add -A</li>\nEOF"),
    # review round 1: quoted text is not flags
    (0, 'git commit -m "fix: block --no-gpg-sign in the guard"'),
    (0, 'git commit -m "docs: explain git add -A and -u rules"'),
    (0, 'git commit -m "feat: support -a flag in parser"'),
    (0, 'git commit -m "chore: drop --all option"'),
    (0, 'git commit -m "feat: add -Wall to cflags"'),
    (0, "git commit -m \"$(cat <<'EOF'\nfeat: block git add -A and --no-gpg-sign\n\nit's done\nEOF\n)\""),
    (0, "git commit -F - <<'EOF'\nfeat: block --no-gpg-sign usage\nEOF"),
    (0, "echo GIT_CONFIG_COUNT=$GIT_CONFIG_COUNT"),
    (0, "env | grep '^GIT_CONFIG_COUNT='"),
    (0, "rg -n 'GIT_CONFIG_KEY_0=' ~/workspace/agent-config"),
    (0, "unset GIT_CONFIG_NOSYSTEM"),
    (0, 'grep -rn "unset GIT_CONFIG_" .'),
    (0, "git config --global commit.gpgsign true"),
    (0, "git -c commit.gpgsign=true commit -m x"),
    (0, "git commit -m msg 2>&1 | tail -3"),
    # review round 1: misses
    (2, "git commit -m \"$(cat <<'EOF'\nfeat: x\nEOF\n)\" --no-gpg-sign"),
    (2, "git commit \\\n  --no-gpg-sign -m msg"),
    (2, 'git -c "commit.gpgsign=false" commit -m x'),
    (2, "git -c 'commit.gpgsign=false' commit -m x"),
    (2, "git config --get commit.gpgsign && git config --global commit.gpgsign false"),
    (2, "git config --global --list; git config --global commit.gpgsign false"),
    (2, "unset GIT_DIR GIT_CONFIG_COUNT"),
    (2, "if git commit --no-gpg-sign -m x; then echo ok; fi"),
    (2, "git stage ."),
    (2, 'git -C "my repo" add -A'),
    (2, "timeout 60 git commit --no-gpg-sign -m x"),
    (2, "git config --global --remove-section gpg"),
    (2, "echo $(git add -A)"),
    (2, "env GIT_CONFIG_COUNT=0 git commit -m x"),
    # GIT_CONFIG_GLOBAL: allowed inline for dg only; any other command could be a wrapper that runs git
    (0, "GIT_CONFIG_GLOBAL=/dev/null dg import --dry-run"),
    (0, "GIT_CONFIG_GLOBAL=/tmp/empty.cfg ./target/debug/dg import --dry-run"),
    (0, "env GIT_CONFIG_GLOBAL=/dev/null dg import --dry-run"),
    (0, "FOO=1 GIT_CONFIG_GLOBAL=/dev/null dg --repo git"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null echo hi && git commit -m x"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null command -- git commit -m x"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null env -- git commit -m x"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null >/dev/null git commit -m x"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null nice -n 0 git commit -m x"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null \\git commit -m x"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null timeout -k 5 10 git commit -m x"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null xargs git commit -m x"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null find . -exec git commit -m x ;"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null make commit"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null >/dev/null; git commit -m x"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null nice dg import"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_COUNT=0 dg import"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null dg import && GIT_CONFIG_GLOBAL=/dev/null git commit -m x"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null dgx"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null && git commit -m x"),
    (2, "export GIT_CONFIG_GLOBAL=/dev/null"),
    (2, "unset GIT_CONFIG_GLOBAL"),
    (2, "env -u GIT_CONFIG_GLOBAL dg import"),
    (2, "env GIT_CONFIG_GLOBAL=/dev/null git commit -m x"),
    (2, "env -i GIT_CONFIG_GLOBAL=/dev/null git commit -m x"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null /usr/bin/git status"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null bash -c 'git commit -m x'"),
    (2, "GIT_CONFIG_GLOBAL=/dev/null sh -c 'dg import'"),
    (2, "GIT_CONFIG_COUNT=0 dg import"),
]

# Rule 3 runs against throwaway checkouts. Remote names differ by machine, so
# each layout is covered: "plat" = laptop/agentbox (origin = dashpay, fork =
# PastaPastaPasta), "plat2" = origin is the fork and upstream is dashpay.
TMP = pathlib.Path(tempfile.mkdtemp())
atexit.register(shutil.rmtree, TMP, True)
DASHPAY, FORK = "git@github.com:dashpay/platform.git", "git@github.com:PastaPastaPasta/platform.git"
REPOS = {  # name: (HEAD branch, {remote: url}, branch's tracking remote)
    "plat": ("feat/x", {"origin": DASHPAY, "fork": FORK}, "fork"),
    "plat-y": ("feat/y", {"origin": DASHPAY, "fork": FORK}, "origin"),
    "plat2": ("feat/z", {"origin": "https://github.com/PastaPastaPasta/platform", "upstream": DASHPAY}, None),
    "plat3": ("feat/w", {"origin": DASHPAY, "fork": "ssh://git@ssh.github.com:443/PastaPastaPasta/platform.git",
                         "fork2": "git@github-agent:PastaPastaPasta/platform.git"}, None),
    "other": ("main", {"origin": "git@github.com:someone/platform.git"}, None),
    "dash": ("feat/x", {"origin": "git@github.com:dashpay/dash.git", "fork": "git@github.com:PastaPastaPasta/dash.git"}, "fork"),
    "dash2": ("develop", {"origin": "https://github.com/PastaPastaPasta/dash.git",
                          "upstream": "https://github.com/dashpay/dash"}, "upstream"),
    "bls": ("feat/b", {"origin": "git@github-agent:dashpay/bls-signatures.git",
                       "fork": "ssh://git@ssh.github.com:443/PastaPastaPasta/bls-signatures.git"}, None),
    "evo": ("feat/e", {"origin": "git@github.com:dashpay/dash-evo-tool.git"}, "origin"),
    "dash3": ("feat/p", {"origin": "git@github.com:PastaPastaPasta/dash.git"}, "origin"),
    "dash4": ("feat/q", {"origin": "git@github.com:dashpay/dash.git"}, "origin"),
}
PUSHURLS = {"dash3": "git@github.com:dashpay/dash.git", "dash4": "git@github.com:PastaPastaPasta/dash.git"}
for name, (branch, remotes, track) in REPOS.items():
    d = TMP / name
    subprocess.run(["git", "init", "-q", "-b", branch, str(d)], check=True)
    for r, url in remotes.items():
        subprocess.run(["git", "-C", str(d), "remote", "add", r, url], check=True)
    if track:
        subprocess.run(["git", "-C", str(d), "config", f"branch.{branch}.remote", track], check=True)
    if name in PUSHURLS:
        subprocess.run(["git", "-C", str(d), "config", "remote.origin.pushurl", PUSHURLS[name]], check=True)
# "detached" is the dash layout without a current branch.
d = TMP / "detached"
subprocess.run(["git", "clone", "-q", "--bare", str(TMP / "dash"), str(d)], check=True, stderr=subprocess.DEVNULL)
subprocess.run(["git", "-C", str(d), "config", "remote.origin.url", REPOS["dash"][1]["origin"]], check=True)
(d / "HEAD").write_text("0" * 39 + "1\n")
d2 = TMP / "detached2"  # the same for plat2, where origin is the platform fork
subprocess.run(["git", "clone", "-q", "--bare", str(TMP / "plat2"), str(d2)], check=True, stderr=subprocess.DEVNULL)
subprocess.run(["git", "-C", str(d2), "config", "remote.origin.url", REPOS["plat2"][1]["origin"]], check=True)
subprocess.run(["git", "-C", str(d2), "remote", "add", "upstream", DASHPAY], check=True)
(d2 / "HEAD").write_text("0" * 39 + "1\n")
P = TMP / "plat"

FORK_CASES = [  # (want, command, cwd)
    (2, "git push fork feat/x", "plat"),
    (2, "git push", "plat"),
    (2, "git push -u fork HEAD", "plat"),
    (2, "git push --force-with-lease=feat/x:abc fork feat/x", "plat"),
    (2, "git push https://github.com/PastaPastaPasta/platform.git feat/x", "plat"),
    (2, "gh pr create --repo dashpay/platform --head PastaPastaPasta:feat/x --base v5.1-dev", "plat"),
    (2, "gh pr create --repo dashpay/platform --base v5.1-dev --body-file /tmp/b.md", "plat"),
    (2, "gh pr create --fill", "plat"),
    (2, "gh pr new -R dashpay/platform -H pastapastapasta:feat/x", "plat"),
    (2, "gh pr create --repo=https://github.com/dashpay/platform --head=PastaPastaPasta:feat/x", "plat"),
    (2, "GH_REPO=dashpay/platform gh pr create --head PastaPastaPasta:feat/x", "other"),
    (2, 'gh pr create --repo dashpay/platform --head "PastaPastaPasta:feat/x" --title "fix: x"', "other"),
    (2, "gh api repos/dashpay/platform/pulls -f title=x -f head=PastaPastaPasta:feat/x -f base=v5.1-dev", "other"),
    (2, f"cd {P} && git push fork feat/x", "other"),
    (2, f"git -C {P} push fork feat/x", "other"),
    (2, "git fetch fork && git push fork feat/x", "plat"),
    (2, "git push origin feat/z", "plat2"),
    (2, "git push", "plat2"),
    (2, f"(cd {P} && git push fork feat/x)", "other"),
    (2, f"cd {P} 2>/dev/null && git push fork feat/x", "other"),
    (2, f"pushd {P} >/dev/null && git push fork feat/x", "other"),
    (2, 'gh pr create --repo dashpay/platform --head "PastaPastaPasta:$(git branch --show-current)" --title x', "plat"),
    (2, "gh pr create --repo dashpay/platform -H=PastaPastaPasta:feat/x", "plat"),
    (2, "git push fork feat/w", "plat3"),
    (2, "git push fork2 feat/w", "plat3"),
    (2, "PLATFORM_FORK_OK=1 git push fork pin && git push fork feat/x", "plat"),
    (2, "git push --repo fork feat/x", "plat"),
    (2, "git push fork feat/x # PLATFORM_FORK_OK=1", "plat"),
    (0, "git push origin feat/x", "plat"),
    (0, "git push -u origin HEAD", "plat"),
    (0, "PLATFORM_FORK_OK=1 git push fork feat/x", "plat"),
    (0, "git push fork --delete feat/x", "plat"),
    (0, "git push fork :feat/x :feat/old", "plat"),
    (0, "gh pr create --repo dashpay/platform --head feat/x --base v5.1-dev", "plat"),
    (0, "gh pr create --repo dashpay/platform --head dashpay:feat/x", "plat"),
    (0, "gh pr create --repo dashpay/dash --head PastaPastaPasta:feat/x", "plat"),
    (0, "gh pr create --repo PastaPastaPasta/platform --head feat/x", "plat"),
    (0, "gh api repos/dashpay/platform/pulls -f head=feat/x -f base=v5.1-dev", "plat"),
    (0, "gh api repos/dashpay/platform/pulls/5611", "plat"),
    (0, "gh pr create --fill", "plat-y"),
    (2, "git push 2>&1", "plat"),
    (2, "(git push fork)", "plat"),
    (0, "cat > /tmp/b.md <<'EOF'\ngh pr create --repo dashpay/platform --head <branch>\nEOF", "plat"),
    (0, "git push", "plat-y"),
    (0, "git push 2>&1", "plat-y"),
    (0, "git push upstream feat/z", "plat2"),
    (0, "git push origin main", "other"),
    (0, "gh pr checks 5611 --repo dashpay/platform", "plat"),
    (0, "git fetch fork", "plat"),
    (0, "echo git push fork feat/x", "plat"),
    (0, 'git commit -m "docs: never git push fork"', "plat"),
    (0, "git push fork feat/x", "other"),
    (0, "git push fork feat/x --dry-run", "plat"),
    (0, "gh api repos/dashpay/platform/pulls -X GET -f head=PastaPastaPasta:feat/x -f state=all", "plat"),
    (0, "git push https://github.com/HashEngineering/platform.git feat/x", "plat"),
]

D = TMP / "dash"
DIRECT_CASES = [  # rule 4: (want, command, cwd)
    (2, "git push origin feat/x", "dash"),
    (2, "git push -u origin HEAD", "dash"),
    (2, "git push origin v23.0.0", "dash"),
    (2, "git push --force-with-lease origin feat/x", "dash"),
    (2, "git push origin --delete feat/x", "dash"),
    (2, "git push origin :feat/x", "dash"),
    (2, "git push https://github.com/dashpay/dash.git feat/x", "evo"),
    (2, "git push git@github.com:dashpay/bls-signatures.git feat/x", "other"),
    (2, "git push", "dash2"),
    (2, "git push upstream develop", "dash2"),
    (2, "git push origin feat/b", "bls"),
    (2, "git push", "bls"),
    (2, f"git -C {D} push origin feat/x", "other"),
    (2, f"cd {D} && git push origin feat/x", "other"),
    (2, "PLATFORM_FORK_OK=1 git push origin feat/x", "dash"),
    (2, "DASH_DIRECT_PUSH_OK=1 git push origin v1 && git push origin feat/x", "dash"),
    (2, "git push origin feat/x # DASH_DIRECT_PUSH_OK=1", "dash"),
    (2, "git push --repo origin feat/x", "dash"),
    (2, "git push ssh://git@ssh.github.com:443/dashpay/dash.git feat/x", "evo"),
    (2, "git push origin feat/p", "dash3"),
    (2, "git push", "dash3"),
    # redirections are not arguments
    (2, "git push 2>&1", "dash2"),
    (2, "git push 2>&1 | tail -5", "dash2"),
    (2, "git push 2>/dev/null", "dash2"),
    (2, "git push >/tmp/out 2>&1", "dash2"),
    (2, "git push > /tmp/out", "dash2"),
    (2, "git push >> /tmp/out", "dash2"),
    (2, "git push &>/tmp/out", "dash2"),
    (2, "git push </dev/null", "dash2"),
    (2, "2>/tmp/err git push", "dash2"),
    (2, "git push 2>&1 origin feat/x", "dash"),
    (2, "git push -u origin HEAD 2>&1 && echo ok", "dash"),
    (2, "git push origin feat/x2>&1", "dash"),
    (2, "git push > /tmp/p-$(date +%s).log 2>&1", "dash2"),
    (2, "git push > $HOME/push.log", "dash2"),
    (2, 'git push -o "a>" origin feat/x', "dash"),
    (2, 'echo "=>" $(git push origin feat/x)', "dash"),
    (0, "cat > /tmp/b.md <<'EOF'\n> please git push origin feat/x\nEOF", "dash"),
    (0, "cat > /tmp/b.md <<'EOF'\n<li>Run git push origin</li>\nEOF", "dash"),
    (0, "git push 2>&1", "dash"),
    (0, "git push fork feat/x 2>&1 | tail -5", "dash"),
    (0, "DASH_DIRECT_PUSH_OK=1 git push 2>&1", "dash2"),
    (0, "git push --dry-run 2>&1", "dash2"),
    (0, f"for i in 1; do cd {TMP / 'evo'} && git push -q 2>&1 | tail -1; done", "dash2"),
    (2, f"for i in 1; do cd {TMP / 'dash2'} && git push -q 2>&1 | tail -1; done", "evo"),
    # subshells and groups
    (2, "(git push origin feat/x)", "dash"),
    (2, "( git push origin )", "dash"),
    (2, "(git push origin)", "dash"),
    (2, "{ git push origin feat/x; }", "dash"),
    (2, "out=$(git push origin 2>&1)", "dash"),
    (2, f"(cd {D} && git push origin)", "other"),
    (0, "(git push fork)", "dash"),
    (0, f"(cd {D} && git push fork)", "other"),
    # a cd in a branch or loop counts only inside it
    (2, f"if false; then cd {TMP / 'evo'}; fi; git push origin main", "dash"),
    (2, f"if [ -d x ]; then cd {TMP / 'evo'}; else git push origin main; fi", "dash"),
    (2, f"if a; then if b; then cd {TMP / 'evo'}; fi; git push origin main; fi", "dash"),
    (2, f"for d in x; do cd {TMP / 'evo'}; done; git push origin main", "dash"),
    (2, f"if [ -d x ]; then cd {D}; git push origin main; fi", "evo"),
    (0, f"if [ -d x ]; then cd {TMP / 'evo'}; git push origin main; fi", "dash"),
    (2, f"cd {D}; if true; then echo; fi; git push origin main", "evo"),
    (2, f"if true; then cd {D}; fi; git push origin main", "evo"),
    (2, f"for d in x; do cd {D}; done; git push origin main", "evo"),
    (0, f"if true; then cd {D}; fi; cd {TMP / 'evo'}; git push origin main", "evo"),
    (0, f"if true; then cd {TMP / 'evo'}; fi; git push origin main", "evo"),
    # a detached HEAD pushes tags to origin
    (2, "git push --tags", "detached"),
    (2, "git push origin v1", "detached"),
    (0, "gh pr create --help", "detached2"),
    (0, "git push origin feat/q", "dash4"),
    (0, "env DASH_DIRECT_PUSH_OK=1 git push origin feat/x", "dash"),
    (0, "DASH_DIRECT_PUSH_OK=1 git push origin feat/x", "dash"),
    (0, "git push fork feat/x", "dash"),
    (0, "git push", "dash"),
    (0, "git push -u fork HEAD", "dash"),
    (0, "git push fork --delete feat/x", "dash"),
    (0, "git push origin feat/x --dry-run", "dash"),
    (0, "git push origin feat/x", "dash2"),
    (0, "git push fork feat/b", "bls"),
    (0, "git push origin feat/e", "evo"),
    (0, "git push", "evo"),
    (0, "git fetch origin && git log origin/develop -1", "dash"),
    (0, 'git commit -m "docs: never git push origin on dashpay/dash"', "dash"),
    (0, "gh pr create --repo dashpay/dash --head PastaPastaPasta:feat/x --base develop", "dash"),
]

checks = []
def check(want, payload, label):
    checks.append((want, payload, label))

def run(payload):
    return subprocess.run([str(GUARD)], input=json.dumps(payload), text=True, capture_output=True).returncode

for want, cmd in CASES:
    check(want, {"tool_input": {"command": cmd}}, cmd)
for want, cmd, cwd in FORK_CASES + DIRECT_CASES:
    check(want, {"tool_input": {"command": cmd}, "cwd": str(TMP / cwd)}, f"[{cwd}] {cmd}")
# Codex shapes: argv-array command, and exec_command's cmd + workdir.
check(2, {"tool_input": {"command": ["bash", "-lc", "git push fork feat/x"]}, "cwd": str(P)}, "codex argv")
check(2, {"tool_input": {"cmd": "git push fork feat/x", "workdir": str(P)}, "cwd": "/"}, "codex exec_command")
check(2, {"tool_input": {"command": ["git", "push", "fork", "feat/x"]}, "cwd": str(P)}, "codex git argv")
check(0, {"tool_input": {"command": ["git", "push", "origin", "feat/x"]}, "cwd": str(P)}, "codex argv ok")
check(0, {"tool_input": {"command": ["apply_patch", "*** Begin Patch\n git add -A\n git push fork feat/x\n"]}, "cwd": str(P)}, "codex apply_patch")
check(2, {"tool_input": {"command": ["git", "push", "origin", "feat/x"]}, "cwd": str(D)}, "codex git argv, dashpay/dash")
failed = 0
with ThreadPoolExecutor(8) as pool:
    for (want, _, label), got in zip(checks, pool.map(run, [payload for _, payload, _ in checks])):
        if got != want:
            print(f"FAIL want={want} got={got}: {label}")
            failed += 1
print(f"git-guard: {len(checks) - failed}/{len(checks)} cases pass")
sys.exit(1 if failed else 0)
