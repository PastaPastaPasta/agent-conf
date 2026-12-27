"""Cases for claude/scripts/boat-guard.sh: 2 = blocked, 0 = allowed."""
import json
import pathlib
import subprocess
import sys

GUARD = pathlib.Path(__file__).resolve().parent.parent / "claude/scripts/boat-guard.sh"

CASES = [
    # Blocked: banned xlarge on boat
    (2, "boat new --type xlarge --ttl 7200 --name foo"),
    (2, "boat new --from dwd-gates-base-1128 --type=xlarge --ttl 7200"),
    (2, "boat run --type xlarge -- make check"),
    (2, "boat fork bx_12345678 --type xlarge"),
    (2, "BOAT_DIRECT_OK=1 boat new --type xlarge --ttl 3600"),
    # Blocked: --no-auto-stop
    (2, "boat new --from dwd-gates-base-1128 --type large --no-auto-stop"),
    (2, "BOAT_DIRECT_OK=1 boat new --type large --no-auto-stop"),
    # Blocked: --from without explicit --type
    (2, "boat new --from dwd-gates-base-1128 --ttl 7200 --name test"),
    (2, "boat run --from=dwd-gates-base-1128 -- make"),
    # Blocked: direct boat new/run without --from
    (2, "boat new --type large --ttl 7200 --no-env --name rv2266"),
    (2, "cd /work && SB=$(boat new --type default --ttl 3600 --json)"),
    (2, "boat run --type large --timeout 1800 -- cargo test"),
    (2, "for r in a b; do boat new --type large --ttl 7200 --name $r; done"),
    # Blocked: fbox --cloud
    (2, "fbox new --cloud --type large --ttl 7200 --name aud"),
    (2, "fbox run --type large --cloud -- cargo test"),
    # Regression cases from code-review-validator (subshells, $(...), escaped quotes, env poisoning)
    (2, "ID=$(boat new --type xlarge)"),
    (2, "ID=$(boat new --type large --no-auto-stop)"),
    (2, "ID=$(fbox new --cloud)"),
    (2, "(boat new --type xlarge --ttl 3600)"),
    (2, 'echo "hi \\"foo\\"" && boat new --name "bar"'),
    (2, "FOO=/usr/bin/fbox boat new --type xlarge --ttl 3600"),
    (2, "boat new --name BOAT_DIRECT_OK=1 --type large --ttl 3600"),
    (2, "NOT_BOAT_DIRECT_OK=1 boat new --type large --ttl 3600"),
    (2, "sudo -E boat new --type xlarge --ttl 3600"),
    (0, "export BOAT_DIRECT_OK=1 && boat new --type large --ttl 3600"),
    (0, "export FBOX_CLOUD_OK=1\nfbox new --cloud --type large --ttl 3600"),
    # Allowed: fbox normal (including local xlarge!)
    (0, "fbox new --type xlarge --ttl 7200 --name local-xl --json"),
    (0, "fbox new --type large --ttl 3600 --no-env --name gates"),
    (0, "fbox run --type large --push . -- cargo test"),
    (0, "fbox status"),
    (0, "fbox list --all"),
    (0, "fbox delete fbx_12345678"),
    # Allowed: fbox --cloud with explicit escape hatch
    (0, "FBOX_CLOUD_OK=1 fbox new --cloud --type large --ttl 3600"),
    # Allowed: boat --from snapshot with explicit safe type and no --no-auto-stop
    (0, "boat new --from dwd-gates-base-1128 --type large --ttl 7200 --no-env --name rv2268"),
    (0, "boat new --from=grh-base --type=default --ttl 3600"),
    # Allowed: boat direct with explicit escape hatch and safe type
    (0, "BOAT_DIRECT_OK=1 boat new --type large --ttl 3600 --no-env"),
    # Allowed: boat non-create commands & help
    (0, "boat exec bx_12345678 -- cargo test"),
    (0, "boat scp ./a bx_12345678:/tmp/a"),
    (0, "boat list --all --json"),
    (0, "boat delete bx_12345678 --yes"),
    (0, "boat extend bx_12345678 --hours 2"),
    (0, "boat resume bx_12345678"),
    (0, "boat fork bx_12345678 --type large"),
    (0, "boat new --help"),
    (0, "fbox new --help"),
    # Allowed: mentioned inside strings/comments/grep
    (0, 'grep "boat new --type xlarge" README.md'),
    (0, "echo 'fbox new --cloud --type large'"),
]


def run_case(cmd):
    payload = json.dumps({"tool_input": {"command": cmd}})
    res = subprocess.run([str(GUARD)], input=payload, text=True, capture_output=True)
    return res.returncode, res.stderr.strip()


def main():
    failed = 0
    for expected, cmd in CASES:
        rc, err = run_case(cmd)
        if rc != expected:
            print(f"FAIL: expected {expected}, got {rc} for {cmd!r} (stderr={err!r})")
            failed += 1
    # Also test Codex argv array format
    for expected, argv in [
        (2, ["bash", "-lc", "boat new --type xlarge --ttl 3600"]),
        (2, ["boat", "new", "--type", "large", "--ttl", "3600"]),
        (0, ["fbox", "new", "--type", "large", "--ttl", "3600"]),
    ]:
        payload = json.dumps({"tool_input": {"command": argv}})
        res = subprocess.run([str(GUARD)], input=payload, text=True, capture_output=True)
        if res.returncode != expected:
            print(f"FAIL(argv): expected {expected}, got {res.returncode} for {argv!r}")
            failed += 1
    total = len(CASES) + 3
    # Also test CLI wrapper bin/boat-cli-guard
    wrapper = GUARD.parent.parent.parent / "bin/boat-cli-guard"
    cli_cases = [
        (2, ["new", "--type", "xlarge", "--ttl", "3600"], {}),
        (2, ["new", "--from", "dwd-gates-base-1128", "--type", "large", "--no-auto-stop"], {}),
        (2, ["new", "--from", "dwd-gates-base-1128", "--ttl", "3600"], {}),
        (2, ["new", "--type", "large", "--ttl", "3600"], {}),
        (0, ["new", "--type", "large", "--ttl", "3600"], {"FBOX_INTERNAL_BOAT": "1"}),
        (0, ["new", "--type", "large", "--ttl", "3600"], {"BOAT_DIRECT_OK": "1"}),
        (0, ["new", "--from", "dwd-gates-base-1128", "--type", "large", "--ttl", "3600"], {}),
        (0, ["list", "--all"], {}),
        (0, ["exec", "bx_12345678", "--", "true"], {}),
    ]
    import os
    for expected, argv, extra_env in cli_cases:
        env = {**os.environ, "BOAT_REAL_BIN": "/usr/bin/true", **extra_env}
        res = subprocess.run([str(wrapper), *argv], env=env, text=True, capture_output=True)
        if res.returncode != expected:
            print(f"FAIL(cli): expected {expected}, got {res.returncode} for {argv!r} env={extra_env} (stderr={res.stderr!r})")
            failed += 1
    total += len(cli_cases)
    # Test dual-install self-loop prevention (~/.local/bin/boat and ~/.ascii/bin/boat both wrapped, real at ~/.ascii/bin/boat.real)
    import shutil, tempfile
    with tempfile.TemporaryDirectory() as td:
        fake_home = pathlib.Path(td)
        (fake_home / ".local/bin").mkdir(parents=True)
        (fake_home / ".ascii/bin").mkdir(parents=True)
        shutil.copy2(wrapper, fake_home / ".local/bin/boat")
        shutil.copy2(wrapper, fake_home / ".ascii/bin/boat")
        real_stub = fake_home / ".ascii/bin/boat.real"
        real_stub.write_text("#!/bin/sh\necho REAL_BOAT_RAN \"$@\"\n")
        real_stub.chmod(0o755)
        env = {k: v for k, v in os.environ.items() if k != "BOAT_REAL_BIN"}
        env["HOME"] = str(fake_home)
        for invoked in (fake_home / ".local/bin/boat", fake_home / ".ascii/bin/boat"):
            r_ok = subprocess.run([str(invoked), "list", "--all"], env=env, text=True, capture_output=True)
            if r_ok.returncode != 0 or "REAL_BOAT_RAN list --all" not in r_ok.stdout:
                print(f"FAIL(dual-install allow): {invoked} rc={r_ok.returncode} out={r_ok.stdout!r} err={r_ok.stderr!r}")
                failed += 1
            r_blk = subprocess.run([str(invoked), "new", "--type", "large", "--ttl", "3600"], env=env, text=True, capture_output=True)
            if r_blk.returncode != 2:
                print(f"FAIL(dual-install block): {invoked} rc={r_blk.returncode} err={r_blk.stderr!r}")
                failed += 1
        # Labels: new and fork get project, thread and host; other commands are passed unchanged
        repo, work = fake_home / "myproj", fake_home / "worktrees/slug"
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-C", str(repo)]
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        subprocess.run([*git, "worktree", "add", "-q", str(work)], check=True)
        lab_env = {**env, "T3CODE_THREAD_ID": "mcp:launch:ab/1", "FBOX_INTERNAL_BOAT": "1"}
        for argv, want, unwanted in [
            (["new", "--type", "large"], ["new --label project=myproj --label thread=mcp-launch-ab-1 --label host=", "--type large"], []),
            (["fork", "bx_12345678", "--type", "large"], ["fork --label project=myproj", "bx_12345678 --type large"], []),
            (["new", "--label", "project=mine"], ["--label project=mine", "thread="], ["project=myproj"]),
            (["--json", "--org", "new", "new", "--type", "large"], ["REAL_BOAT_RAN --json --org new new --label project=myproj"], []),
            (["new", "-e", "thread=9"], ["--label thread=mcp-launch-ab-1"], []),
            (["new", *["--label", "k=v"] * 19], ["--label project=myproj"], ["thread="]),
            (["run", "--type", "large", "--", "make"], ["REAL_BOAT_RAN run --type large -- make"], ["--label"]),
            (["exec", "bx_12345678", "--", "new"], ["REAL_BOAT_RAN exec bx_12345678 -- new"], ["--label"]),
        ]:
            r = subprocess.run([str(fake_home / ".local/bin/boat"), *argv], env=lab_env, cwd=work, text=True, capture_output=True)
            if r.returncode or any(w not in r.stdout for w in want) or any(u in r.stdout for u in unwanted):
                print(f"FAIL(labels): {argv!r} rc={r.returncode} out={r.stdout!r} err={r.stderr!r}")
                failed += 1
            total += 1
        # Also test version-skew guard (different bytes in ~/.ascii/bin/boat) + directory in BOAT_REAL_BIN
        (fake_home / ".ascii/bin/boat").write_text("#!/usr/bin/env bash\n# boat-cli-guard v2\necho WRONG_WRAPPER\n")
        (fake_home / ".ascii/bin/boat").chmod(0o755)
        env_dir = {**env, "BOAT_REAL_BIN": str(fake_home / ".ascii/bin")}
        r_skew = subprocess.run([str(fake_home / ".local/bin/boat"), "list"], env=env_dir, text=True, capture_output=True)
        if r_skew.returncode != 0 or "REAL_BOAT_RAN list" not in r_skew.stdout:
            print(f"FAIL(version-skew/dir): rc={r_skew.returncode} out={r_skew.stdout!r} err={r_skew.stderr!r}")
            failed += 1
        total += 5
    print(f"boat-guard: {total - failed}/{total} cases pass")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
