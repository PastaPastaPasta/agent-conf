"""Cases for claude/scripts/sandbox-ssh-guard.sh: 2 = blocked, 0 = allowed."""
import atexit
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

GUARD = pathlib.Path(__file__).resolve().parent.parent / "claude/scripts/sandbox-ssh-guard.sh"
TMP = pathlib.Path(tempfile.mkdtemp(prefix="sandbox-ssh-guard-test-"))
atexit.register(shutil.rmtree, TMP, True)

failures = 0


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def run_guard(payload, *, env_extra=None, bash_bin="bash"):
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": str(TMP / "empty-home"),
    }
    if env_extra:
        env.update(env_extra)
    p = subprocess.run(
        [bash_bin, str(GUARD)],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
        env=env,
    )
    return p.returncode, p.stderr


def check(want, payload, label, *, env_extra=None, bash_bin="bash"):
    global failures
    rc, err = run_guard(payload, env_extra=env_extra, bash_bin=bash_bin)
    if rc != want:
        failures += 1
        print(f"FAIL [{label}]: expected {want}, got {rc}; stderr={err!r}")


# Sandbox off by default (no settings enabling sandbox): never blocks ssh/git/rsync
scratch = TMP / "scratch"
scratch.mkdir()
user_no_sandbox = TMP / "home-off"
write_json(
    user_no_sandbox / ".claude/settings.json",
    {"sandbox": {"network": {"allowedDomains": ["example.com"]}}},
)
for cmd in [
    "ssh host uptime",
    "cat a; ssh -o BatchMode=yes host id",
    "scp a host:/tmp/",
    "rsync -av src/ host:dst/",
    "git fetch origin",
    "git push origin feat/x",
]:
    check(
        0,
        {"tool_input": {"command": cmd}, "cwd": str(scratch)},
        f"sandbox off: {cmd}",
        env_extra={"HOME": str(user_no_sandbox)},
    )

# User-level sandbox.enabled=true blocks ssh/rsync/git-network unless disabled on call
user_on = TMP / "home-on"
write_json(user_on / ".claude/settings.json", {"sandbox": {"enabled": True}})
for want, cmd in [
    (2, "ssh host uptime"),
    (2, "cat a; ssh -o BatchMode=yes host id"),
    (2, "scp a host:/tmp/"),
    (2, "rsync -av src/ host:dst/"),
    (2, "git fetch origin"),
    (2, "git -C repo push origin feat/x"),
    (0, "git log --grep=fetch"),
    (0, "grep -rn ssh /etc"),
    (0, "git clone https://github.com/org/repo.git"),
]:
    check(
        want,
        {"tool_input": {"command": cmd}, "cwd": str(scratch)},
        f"user sandbox on: {cmd}",
        env_extra={"HOME": str(user_on)},
    )

check(
    0,
    {"tool_input": {"command": "ssh host uptime", "dangerouslyDisableSandbox": True}, "cwd": str(scratch)},
    "dangerouslyDisableSandbox bypasses guard",
    env_extra={"HOME": str(user_on)},
)

# Project-level settings.local.json overrides user settings (both enabling and disabling)
proj_on = TMP / "proj-on"
write_json(proj_on / ".claude/settings.local.json", {"sandbox": {"enabled": True}})
check(
    2,
    {"tool_input": {"command": "ssh host uptime"}, "cwd": str(proj_on)},
    "project local enables sandbox",
    env_extra={"HOME": str(user_no_sandbox)},
)
check(
    2,
    {"tool_input": {"command": "ssh host uptime"}, "cwd": str(scratch)},
    "CLAUDE_PROJECT_DIR enables sandbox even after cd",
    env_extra={"HOME": str(user_no_sandbox), "CLAUDE_PROJECT_DIR": str(proj_on)},
)

proj_off = TMP / "proj-off"
write_json(proj_off / ".claude/settings.local.json", {"sandbox": {"enabled": False}})
check(
    0,
    {"tool_input": {"command": "ssh host uptime"}, "cwd": str(proj_off)},
    "project local disables user-enabled sandbox",
    env_extra={"HOME": str(user_on)},
)

# Subdirectory inside a git repo inherits repo root .claude/settings.local.json
repo = TMP / "repo"
sub = repo / "packages/sub"
sub.mkdir(parents=True)
subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
write_json(repo / ".claude/settings.local.json", {"sandbox": {"enabled": True}})
check(
    2,
    {"tool_input": {"command": "ssh host uptime"}, "cwd": str(sub)},
    "subdir inherits git root sandbox.enabled=true",
    env_extra={"HOME": str(user_no_sandbox)},
)
check(
    2,
    {"tool_input": {"command": "ssh host uptime"}, "cwd": str(scratch)},
    "CLAUDE_PROJECT_DIR subdir inherits git root sandbox.enabled=true",
    env_extra={"HOME": str(user_no_sandbox), "CLAUDE_PROJECT_DIR": str(sub)},
)

# Malformed project JSON does not break user-level sandbox.enabled=true
bad_proj = TMP / "bad-proj"
(bad_proj / ".claude").mkdir(parents=True)
(bad_proj / ".claude/settings.local.json").write_text("{not json")
check(
    2,
    {"tool_input": {"command": "ssh host uptime"}, "cwd": str(bad_proj)},
    "malformed project json keeps prior sandbox.enabled",
    env_extra={"HOME": str(user_on)},
)

# System /bin/bash compatibility (Bash 3.2 on macOS with set -u)
if pathlib.Path("/bin/bash").exists():
    check(
        0,
        {"tool_input": {"command": "ssh host uptime"}, "cwd": str(scratch)},
        "/bin/bash sandbox off",
        env_extra={"HOME": str(user_no_sandbox)},
        bash_bin="/bin/bash",
    )
    check(
        2,
        {"tool_input": {"command": "ssh host uptime"}, "cwd": str(proj_on)},
        "/bin/bash sandbox on",
        env_extra={"HOME": str(user_no_sandbox)},
        bash_bin="/bin/bash",
    )

if failures:
    sys.exit(1)
print("sandbox-ssh-guard: all tests passed")
