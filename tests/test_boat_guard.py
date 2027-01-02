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
    # Blocked: --count out of [1, 2]
    (2, "boat new --from work-base --type default --ttl 3600 --count 0"),
    (2, "boat new --from work-base --type default --ttl 3600 --count 3"),
    (2, "boat new --from work-base --type large --ttl 3600 --count=4"),
    (2, "BOAT_DIRECT_OK=1 boat new --type default --ttl 3600 --count 3"),
    # Allowed: --count <= 2
    (0, "boat new --from work-base --type default --ttl 3600 --count 2"),
    (0, "boat new --from work-base --type default --ttl 3600 --count=1"),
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
        (2, ["new", "--type", "xlarge", "--ttl", "3600"], {"FBOX_INTERNAL_BOAT": "1"}),
        (2, ["new", "--from", "dwd-gates-base-1128", "--type", "large", "--no-auto-stop"], {}),
        (2, ["new", "--from", "dwd-gates-base-1128", "--type", "large", "--no-auto-stop"], {"FBOX_INTERNAL_BOAT": "1"}),
        (2, ["new", "--from", "dwd-gates-base-1128", "--ttl", "3600"], {}),
        (2, ["new", "--from", "work-base", "--type", "default", "--ttl", "3600", "--count", "0"], {}),
        (2, ["new", "--from", "work-base", "--type", "default", "--ttl", "3600", "--count", "3"], {}),
        (2, ["new", "--type", "default", "--ttl", "3600", "--count=3"], {"FBOX_INTERNAL_BOAT": "1"}),
        (2, ["new", "--type", "large", "--ttl", "3600"], {}),
        (0, ["new", "--type", "large", "--ttl", "3600"], {"FBOX_INTERNAL_BOAT": "1"}),
        (0, ["new", "--type", "large", "--ttl", "3600"], {"BOAT_DIRECT_OK": "1"}),
        (0, ["new", "--from", "dwd-gates-base-1128", "--type", "large", "--ttl", "3600"], {}),
        (0, ["new", "--from", "work-base", "--type", "default", "--ttl", "3600", "--count", "2"], {}),
        (0, ["list", "--all"], {}),
        (0, [], {}),
        (0, ["exec", "bx_12345678", "--", "true"], {}),
    ]
    import os
    base_env = {k: v for k, v in os.environ.items() if k != "T3CODE_THREAD_ID"}
    for expected, argv, extra_env in cli_cases:
        env = {**base_env, "BOAT_REAL_BIN": "/usr/bin/true", **extra_env}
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
        real_stub.write_text(
            "#!/bin/sh\n"
            "for a in \"$@\"; do\n"
            "  if [ \"$a\" = \"list\" ]; then\n"
            "    printf '{\"sandboxes\":[]}\\n'\n"
            "    exit 0\n"
            "  fi\n"
            "done\n"
            "echo REAL_BOAT_RAN \"$@\"\n"
        )
        real_stub.chmod(0o755)
        env = {k: v for k, v in base_env.items() if k != "BOAT_REAL_BIN"}
        env["HOME"] = str(fake_home)
        for invoked in (fake_home / ".local/bin/boat", fake_home / ".ascii/bin/boat"):
            r_ok = subprocess.run([str(invoked), "list", "--all"], env=env, text=True, capture_output=True)
            if r_ok.returncode != 0 or '"sandboxes":[]' not in r_ok.stdout:
                print(f"FAIL(dual-install allow): {invoked} rc={r_ok.returncode} out={r_ok.stdout!r} err={r_ok.stderr!r}")
                failed += 1
            r_blk = subprocess.run([str(invoked), "new", "--type", "large", "--ttl", "3600"], env=env, text=True, capture_output=True)
            if r_blk.returncode != 2:
                print(f"FAIL(dual-install block): {invoked} rc={r_blk.returncode} err={r_blk.stderr!r}")
                failed += 1
        # Labels: new and fork get thread, project and host; other commands are passed unchanged
        repo, work = fake_home / "myproj", fake_home / "worktrees/slug"
        git = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-C", str(repo)]
        subprocess.run(["git", "init", "-q", str(repo)], check=True)
        subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "x"], check=True)
        subprocess.run([*git, "worktree", "add", "-q", str(work)], check=True)
        lab_env = {**env, "T3CODE_THREAD_ID": "mcp:launch:ab/1", "FBOX_INTERNAL_BOAT": "1"}
        for argv, want, unwanted in [
            (["new", "--type", "large"], ["new --label thread=mcp-launch-ab-1 --label project=myproj --label host=", "--type large"], []),
            (["fork", "bx_12345678", "--type", "large"], ["fork --label thread=mcp-launch-ab-1 --label project=myproj", "bx_12345678 --type large"], []),
            (["new", "--label", "project=mine"], ["--label project=mine", "thread=mcp-launch-ab-1"], ["project=myproj"]),
            (["--json", "--org", "new", "new", "--type", "large"], ["REAL_BOAT_RAN --json --org new new --label thread=mcp-launch-ab-1 --label project=myproj"], []),
            (["new", "-e", "thread=9"], ["--label thread=mcp-launch-ab-1"], []),
            (["new", "--label", "x thread=1"], ["--label thread=mcp-launch-ab-1"], []),
            (["new", *["--label", "k=v"] * 19], ["--label thread=mcp-launch-ab-1"], ["project=myproj"]),
            (["run", "--type", "large", "--", "make"], ["REAL_BOAT_RAN run --type large -- make"], ["--label"]),
            (["exec", "bx_12345678", "--", "new"], ["REAL_BOAT_RAN exec bx_12345678 -- new"], ["--label"]),
        ]:
            r = subprocess.run([str(fake_home / ".local/bin/boat"), *argv], env=lab_env, cwd=work, text=True, capture_output=True)
            if r.returncode or any(w not in r.stdout for w in want) or any(u in r.stdout for u in unwanted):
                print(f"FAIL(labels): {argv!r} rc={r.returncode} out={r.stdout!r} err={r.stderr!r}")
                failed += 1
            total += 1
        # Anti-spoofing (including unsanitized value that sanitizes to thread_id), --keep, and 20-label overflow guard
        for argv in [
            ["new", "--label", "thread=other", "--type", "default"],
            ["new", "--label", "thread=mcp:launch:ab/1", "--type", "default"],
            ["fork", "bx_12345678", "--label=thread=other"],
            ["run", "--from", "base", "--type", "default", "--keep", "--", "true"],
            ["new", *["--label", "k=v"] * 20, "--type", "default"],
        ]:
            r = subprocess.run([str(fake_home / ".local/bin/boat"), *argv], env=lab_env, cwd=work, text=True, capture_output=True)
            if r.returncode != 2:
                print(f"FAIL(spoof/overflow): {argv!r} expected 2, got {r.returncode} out={r.stdout!r} err={r.stderr!r}")
                failed += 1
            total += 1
        # Per-thread max-2 concurrency cap + parallel race test using a stateful fake boat.real
        state_file = fake_home / "state.json"
        list_log = fake_home / "list_args.log"
        state_file.write_text(json.dumps({"sandboxes": [
            {"id": "bx_other1", "state": "idle", "labels": {"thread": "other-thread"}},
            {"id": "bx_other2", "state": "idle", "labels": {"thread": "other-thread"}},
            {"id": "bx_stopped1", "state": "stopped", "labels": {"thread": "thr-cap"}},
            {"id": "bx_stopped2", "state": "stopped", "labels": {"thread": "thr-cap"}},
        ]}))
        stateful = fake_home / "boat.stateful"
        stateful.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys, time\n"
            "sf = os.environ['FAKE_BOAT_STATE']\n"
            "args = sys.argv[1:]\n"
            "if 'list' in args:\n"
            "    if os.environ.get('FAKE_LIST_LOG'):\n"
            "        open(os.environ['FAKE_LIST_LOG'], 'a').write(' '.join(args) + '\\n')\n"
            "    if os.environ.get('FAKE_LIST_FAIL') == '1':\n"
            "        print('auth expired', file=sys.stderr)\n"
            "        sys.exit(1)\n"
            "    if os.environ.get('FAKE_LIST_NULL') == '1':\n"
            "        print(json.dumps({'sandboxes': None}))\n"
            "        sys.exit(0)\n"
            "    data = json.load(open(sf))\n"
            "    print(json.dumps(data))\n"
            "    sys.exit(0)\n"
            "time.sleep(float(os.environ.get('FAKE_SLEEP', '0.05')))\n"
            "data = json.load(open(sf))\n"
            "sub = next((a for a in args if a in ('new','fork','run','resume')), '')\n"
            "if sub in ('new','fork'):\n"
            "    tid = ''\n"
            "    for i, a in enumerate(args):\n"
            "        if a == '--label' and i+1 < len(args) and args[i+1].startswith('thread='):\n"
            "            tid = args[i+1].split('=', 1)[1]\n"
            "    cnt = 1\n"
            "    for i, a in enumerate(args):\n"
            "        if a == '--count' and i+1 < len(args):\n"
            "            cnt = int(args[i+1])\n"
            "    for _ in range(cnt):\n"
            "        bid = f'bx_{len(data[\"sandboxes\"])+1}'\n"
            "        data['sandboxes'].append({'id': bid, 'state': 'idle', 'labels': {'thread': tid}})\n"
            "    json.dump(data, open(sf, 'w'))\n"
            "elif sub == 'resume':\n"
            "    idx = args.index('resume')\n"
            "    target = args[idx + 1]\n"
            "    for s in data['sandboxes']:\n"
            "        if s['id'] == target:\n"
            "            s['state'] = 'idle'\n"
            "    json.dump(data, open(sf, 'w'))\n"
            "print('OK', sub)\n"
        )
        stateful.chmod(0o755)
        cap_env = {
            **env,
            "BOAT_REAL_BIN": str(stateful),
            "FAKE_BOAT_STATE": str(state_file),
            "FAKE_LIST_LOG": str(list_log),
            "T3CODE_THREAD_ID": "thr:cap",
            "XDG_RUNTIME_DIR": str(fake_home / "run"),
        }
        # {"sandboxes": null} response is accepted as 0 running; global opts forwarded to list
        r_null = subprocess.run(
            [str(wrapper), "--org", "myorg", "new", "--from", "base", "--type", "default", "--ttl", "3600"],
            env={**cap_env, "FAKE_LIST_NULL": "1"}, text=True, capture_output=True,
        )
        if r_null.returncode != 0 or "--org myorg list" not in list_log.read_text():
            print(f"FAIL(null/global_opts): rc={r_null.returncode} err={r_null.stderr!r} log={list_log.read_text()!r}")
            failed += 1
        total += 1
        # Now 1/2 active: --count 2 is blocked, --count 1 or resume of stopped brings to 2/2 and blocks 3rd
        r_c2 = subprocess.run([str(wrapper), "new", "--from", "base", "--type", "default", "--count", "2"], env=cap_env, text=True, capture_output=True)
        if r_c2.returncode != 2 or "1/2 running" not in r_c2.stderr:
            print(f"FAIL(1/2 + count 2): rc={r_c2.returncode} err={r_c2.stderr!r}")
            failed += 1
        r_res = subprocess.run([str(wrapper), "resume", "bx_stopped1"], env=cap_env, text=True, capture_output=True)
        if r_res.returncode != 0:
            print(f"FAIL(resume 1->2): rc={r_res.returncode} err={r_res.stderr!r}")
            failed += 1
        total += 2
        # At cap (2/2 running): new, fork, run, resume of stopped, and fbox fallback all blocked
        for argv, extra in [
            (["new", "--from", "base", "--type", "default", "--ttl", "3600"], {}),
            (["new", "--type", "default", "--ttl", "3600"], {"FBOX_INTERNAL_BOAT": "1"}),
            (["fork", "bx_base", "--type", "default"], {}),
            (["run", "--from", "base", "--type", "default", "--", "true"], {}),
            (["resume", "bx_stopped2"], {}),
        ]:
            r = subprocess.run([str(wrapper), *argv], env={**cap_env, **extra}, text=True, capture_output=True)
            if r.returncode != 2 or "2/2 running" not in r.stderr:
                print(f"FAIL(at-cap block): {argv!r} rc={r.returncode} err={r.stderr!r}")
                failed += 1
            total += 1
        # Idempotent resume of already-running box is allowed; fail-closed surfaces stderr diagnostic
        live_ids = [s["id"] for s in json.loads(state_file.read_text())["sandboxes"] if s["labels"]["thread"] == "thr-cap" and s["state"] != "stopped"]
        r_idem = subprocess.run([str(wrapper), "resume", live_ids[0]], env=cap_env, text=True, capture_output=True)
        if r_idem.returncode != 0:
            print(f"FAIL(idempotent resume): rc={r_idem.returncode} err={r_idem.stderr!r}")
            failed += 1
        r_fail = subprocess.run([str(wrapper), "fork", "bx_base"], env={**cap_env, "FAKE_LIST_FAIL": "1"}, text=True, capture_output=True)
        if r_fail.returncode != 2 or "auth expired" not in r_fail.stderr:
            print(f"FAIL(list-fail closed): rc={r_fail.returncode} err={r_fail.stderr!r}")
            failed += 1
        total += 2
        # Parallel burst: 5 concurrent forks on a fresh thread -> exactly 2 succeed, 3 blocked
        par_env = {**cap_env, "T3CODE_THREAD_ID": "thr:par"}
        procs = [
            subprocess.Popen([str(wrapper), "fork", "bx_base", "--type", "default"], env=par_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            for _ in range(5)
        ]
        rcs = sorted((p.communicate(), p.returncode)[1] for p in procs)
        if rcs != [0, 0, 2, 2, 2]:
            print(f"FAIL(parallel fork cap): expected [0, 0, 2, 2, 2], got {rcs}")
            failed += 1
        # Parallel `boat run` burst: 4 concurrent runs on a fresh thread -> exactly 2 succeed, 2 blocked
        run_env = {**cap_env, "T3CODE_THREAD_ID": "thr:run", "FAKE_SLEEP": "0.3"}
        rprocs = [
            subprocess.Popen([str(wrapper), "run", "--from", "base", "--type", "default", "--", "true"], env=run_env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            for _ in range(4)
        ]
        rrcs = sorted((p.communicate(), p.returncode)[1] for p in rprocs)
        if rrcs != [0, 0, 2, 2]:
            print(f"FAIL(parallel run cap): expected [0, 0, 2, 2], got {rrcs}")
            failed += 1
        total += 2
        # Also test version-skew guard (different bytes in ~/.ascii/bin/boat) + directory in BOAT_REAL_BIN
        (fake_home / ".ascii/bin/boat").write_text("#!/usr/bin/env bash\n# boat-cli-guard v2\necho WRONG_WRAPPER\n")
        (fake_home / ".ascii/bin/boat").chmod(0o755)
        env_dir = {**env, "BOAT_REAL_BIN": str(fake_home / ".ascii/bin")}
        r_skew = subprocess.run([str(fake_home / ".local/bin/boat"), "list"], env=env_dir, text=True, capture_output=True)
        if r_skew.returncode != 0 or '"sandboxes":[]' not in r_skew.stdout:
            print(f"FAIL(version-skew/dir): rc={r_skew.returncode} out={r_skew.stdout!r} err={r_skew.stderr!r}")
            failed += 1
        total += 5
    print(f"boat-guard: {total - failed}/{total} cases pass")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
