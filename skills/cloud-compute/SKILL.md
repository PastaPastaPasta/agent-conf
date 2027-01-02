---
name: cloud-compute
description: Choose between local compute, Boat.dev sandboxes, and DigitalOcean droplets, and run short-lived Linux cloud jobs safely. Use before CPU-, memory-, or disk-heavy work when checking local headroom, when a local host is saturated or RAM-constrained, for burst Linux compute (fuzzing, sanitizers, heavy builds, Docker/Playwright), for reproducible benchmarks, or when a job exceeds local or Boat.dev limits.
---

# Cloud Compute (Local vs. Boat.dev vs. DigitalOcean)

**Default to the minimal necessary compute.** Use `boat.dev` **only when blocked on local compute** (`fbox` local fleet first), use the smallest machine size that fits, keep **at most 2 concurrent `boat.dev` sandboxes per thread** (enforced by `boat-cli-guard`), and **confirm shutdown** (`boat delete` + `boat list --all`) as soon as each sandbox finishes.

Do not spin up multi-box cloud fanouts for mutation testing ("deliberately broken variants"), redundant pre-push full-CI runs on every edit, or shard pools left idle waiting on another task. Run targeted tests locally or on 1–2 boxes and let CI run the full matrix.

## 1. Check local headroom first

Run a quick metrics check before starting CPU-, memory-, or disk-heavy work (full builds, big test suites, fuzzers, Docker/Playwright, benchmarks):

```bash
uptime
nproc 2>/dev/null || sysctl -n hw.ncpu
free -h 2>/dev/null || vm_stat
df -h .
# Linux: sustained disk I/O wait (%wa) and container memory ceiling
vmstat 1 2 2>/dev/null | tail -1 || true
cat /sys/fs/cgroup/memory.current /sys/fs/cgroup/memory.max 2>/dev/null || true
```

Treat the local host as **bottlenecked** when any of these hold:

- **CPU:** 15-minute load average > `1.0 × nproc` (or 5-minute load > `1.5 × nproc`).
- **Disk I/O:** sustained `iowait` (`wa` in `vmstat`) ≥ 20%, or heavy macOS swap activity.
- **Memory:** under ~25% of host RAM (or cgroup `memory.max`) available, or the job's peak working set won't fit safely alongside active threads.
- **Disk space:** tight free space on the working volume.

Local fleet reference (always trust live metrics over this table):

| Box | OS / CPU / RAM | Typical constraint |
| --- | --- | --- |
| `laptop` | macOS arm64, 14 cores, 48 GB | Interactive workstation; macOS/iOS work |
| `studio` | macOS arm64, 16 cores, 64 GB | Shared with CI runners, Xcode builds, and disk/CPU pressure |
| `agentbox` | Ubuntu x86_64 VM, 48 vCPU, 128–200 GiB (balloons) | Often runs at high load (50–190) from concurrent threads; `/tmp` is RAM-quotaed |
| `strixbox` | Ubuntu x86_64 container, 32 Zen 5 threads | Shared RAM with GPU/host (`memory.max` cgroup cap, may drop during GPU runs); `cpu.weight=80` (yields to desktop/GPU/CI) |

## 2. Pick the right target

| Target | Use it for | Do NOT use it for |
| --- | --- | --- |
| **Local host** | Routine edits, fast incremental compiles, targeted tests/linters, macOS/Xcode/iOS Simulator, local GPU work — whenever headroom is healthy. | Heavy jobs when the host is already bottlenecked; reproducible wall-clock/disk benchmarks on noisy shared boxes. |
| **Local fleet (`fbox` CLI)** | **Default for ALL overflow/burst compute (Linux, Windows, macOS):** routes automatically to the fastest local host with headroom (`strix` → `mac-studio` → `r730` → `ripper` WoL), borrows the host RAM CI isn't using, allows local `xlarge` (16 vCPU / 32 GB) for free, and **falls back to `boat.dev` (capped at `large`) automatically** only when every compatible local host is saturated. | Reproducible wall-clock/disk benchmarks (use a dedicated-CPU DO droplet). |
| **Boat.dev (`boat` CLI direct)** | Automatic overflow behind `fbox` **only when blocked on local compute** (or explicit `--cloud` when off-LAN isolation is strictly required). Fast boot, auto-expiring `--ttl`, **max 2 concurrent running sandboxes per thread**. | **Never exceed 2 concurrent Boat.dev sandboxes per thread** (`new`, `fork`, `run`, `resume`, and `fbox` fallback are all capped at 2 by `boat-cli-guard`); **never use `xlarge`** (`$0.20/h`, banned); never fan out parallel mutation tests or pre-push CI suites; never use `boat` directly before checking `fbox status` / trying `fbox`; macOS/Windows; reproducible benchmarks. |
| **DigitalOcean droplet** (`doctl`) | **1. Reproducible benchmarks** (short-lived dedicated-CPU Premium NVMe droplets).<br>**2. Heavy Linux jobs exceeding local headroom and Boat's `large` (8 vCPU / 16 GB) ceiling.**<br>**3. Always-on / public services** (only with explicit user approval). | Routine burst builds/fuzzers that fit on `fbox` or Boat.dev. |

---

## 2.5. Local fleet workflow (`fbox` CLI — try this BEFORE `boat.dev`)

`fbox` lives at `~/.local/bin/fbox` (its endpoint is configured in `~/.config/fbox/config.toml`). It uses effective-speed placement across `strix`, `mac-studio`, `r730` (Linux + on-demand Windows 11), and `ripper` (WoL), and automatically falls back to `boat.dev` (`large` max) only if every compatible local host is full.

```bash
# Check live fleet capacity, scores, and active CI/sandboxes
fbox status

# One-shot self-cleaning job (local fleet first, automatic boat.dev fallback)
fbox run --type large --push . --timeout 1800 -- make -j8 check

# Multi-step sandbox (local xlarge = 16c/32G is free; fallback auto-caps at boat large)
SANDBOX_ID="$(fbox new --type xlarge --ttl 3600 --name "work-<task>" --json | jq -r '.id')"
fbox scp ./repo "$SANDBOX_ID":/home/runner/work
fbox exec --cwd /home/runner/work --timeout 600 "$SANDBOX_ID" -- cargo test   # options go BEFORE the id
fbox scp "$SANDBOX_ID":/home/runner/work/out.tgz ./out   # download: dst is a directory; file lands at ./out/out.tgz
fbox snapshot "$SANDBOX_ID" warm-base   # save CoW snapshot for warm --from reuse
fbox delete "$SANDBOX_ID"

# On-demand Windows 11 (R730 VM 251 @clean-base) or macOS / arm64 Linux (Mac Studio Tart)
fbox new --os windows --type large --ttl 3600
fbox new --os macos --type large --ttl 3600
```

- **CI comes first.** When CI jobs are queued and a host is short of memory, its longest-running Linux sandboxes are stopped after 10 to 16 minutes' notice, and their files are lost. `fbox list`, `fbox status` and every `fbox exec` reply show the notice. A blocking `fbox exec` shows it only when it returns, so run long jobs with `--detach`, poll with `--status`, and copy results out as you go.
- A local sandbox lasts at most 4 h in total, extensions included. Split longer work, or save it with `fbox snapshot` and start again with `--from`.
- `fbox` snapshots are a cache, not storage. Hosts may delete one that goes unused for a few days, or sooner when their disk runs short, so be able to rebuild it. Reuse one name instead of numbering them: each is a full disk image of 10 to 30 GB.
- `--ttl` is in seconds on every backend. The boat.dev fallback caps it at 1 h; use `fbox extend <id> --hours N`, or set `FBOX_BOAT_TTL_OK=1` when creating.
- Pass `--arch x86_64` for Node, Playwright and Docker jobs. Without it a job can land on the arm64 Mac Studio, whose image has no Node.
- Read the LOAD column of `fbox status` before a browser suite. Hosts take sandboxes up to twice their CPU count in load, where Playwright times out for reasons that have nothing to do with your change.
- Don't put `rm -rf` in an `fbox exec` command: the harness's delete check refuses the whole command. Use a new directory for each run and let `fbox delete` clean up.
- A blocking `fbox exec` that answers 504 can leave the job running. Check for it before starting it again.
- Don't let corepack pick pnpm: 12.30.1 has hung on install. Run `npm i --prefix ~/pn pnpm@<version>` with the version from `packageManager` or the repo's CI, and put `~/pn/node_modules/.bin` first on `PATH`.
- Playwright 1.52 hangs without output in ES-module projects on Node 24.21 and later. Run it on Node 22 (`npx -y node@22 node_modules/@playwright/test/cli.js test`) or upgrade it.
- A box that fell back to boat.dev has the home `/home/user`, not `/home/runner`. Its `stable` Rust can be old, and a `rust-toolchain.toml` that says `stable` selects it: install the version you need and export `RUSTUP_TOOLCHAIN=<version>`.
- A fresh Linux sandbox is a bare Ubuntu: check `cargo`, `clang` and `protoc --version` first. Install Rust with rustup and `build-essential clang` with apt. Dash Rust builds can't parse apt's protoc 3.21; use an upstream release (29 or later), or the repo's own install script.
- For Docker bind mounts, create nested mount points such as `node_modules` first, or Docker creates them owned by root.
- When a task explicitly requires boat.dev, use `FBOX_CLOUD_OK=1 fbox new --cloud …` (still capped at `large`).
- `fbox exec`, `fbox scp`, `fbox extend`, `fbox snapshot`, `fbox list --all`, and `fbox delete` transparently handle **both** local (`fbx_*`) and Boat.dev (`bx_*`) IDs.
- Pass `--local-only` to fail instead of spilling to `boat.dev`.
- Always tear down sandboxes (`fbox delete <id>`) when finished so RAM/slots return immediately to CI and other agents.

---

## 3. Boat.dev workflow (`boat` CLI)

### Preflight

The `boat` binary lives at `~/.local/bin/boat` (symlinked to `~/.ascii/bin/boat`). Always check auth, limits, and existing sandboxes first:

```bash
boat status --check
boat limits --all
boat list --all
```

- If `boat limits --all` reports creation is blocked (`subscription_required`, exhausted limits, etc.), stop and tell the user rather than retrying.
- The Boat wallet tops itself up automatically — a low or falling balance is not a reason to stop or hold back runs. Act only when `boat limits --all` actually reports creation blocked.
- Check `boat list --all` first so you don't spawn duplicates or miss a sandbox you can `boat resume`.

### Sizes and billing

Billed per second while running. A stopped sandbox stops compute billing but keeps its disk and snapshot, and still counts as a sandbox on the account until someone runs `boat delete`:

| `--type` | vCPU | RAM | Disk | Rate | Notes |
| --- | --- | --- | --- | --- | --- |
| `small` | 2 | 4 GB | 51 GB | $0.018/h | Light isolation / repros |
| `default` | 4 | 8 GB | 51 GB | $0.036/h | General builds / tests / PR reviews / Playwright |
| `large` | 8 | 16 GB | 111 GB | $0.072/h | **Maximum allowed size**; heavy C++/Rust builds / fuzzing / Docker |
| `xlarge` | 16 | 32 GB | 251 GB | $0.20/h | **Never use (banned).** 2.78× the cost of `large`; use `large`, a local box with headroom, or a DO droplet instead |

- **Max 2 concurrent Boat.dev sandboxes per thread (hard limit).** `boat-cli-guard` enforces at most 2 running/pending Boat.dev sandboxes per T3 thread across `new`, `fork`, `run`, `resume`, `--from`, and `fbox` fallback, and blocks `--count > 2`. Shut down and confirm deletion of a finished box before creating another.
- **Never use `--type xlarge`.** Cap all Boat sandboxes at `--type large` (8 vCPU / 16 GB). Even though `boat limits --all` lists `xlarge` as available, never create or fork `xlarge` boxes — and when creating `--from <snapshot>`, always pass `--type small|default|large` explicitly so an older `xlarge` snapshot does not inherit `xlarge`.
- **Use the smallest size that fits:** start with `small` (light repros/scripts) or `default` (frontend, Playwright, lint, light builds); reserve `large` strictly for heavy Rust/C++ compiles or Docker stacks that genuinely need 8 vCPU / 16 GB.
- Reuse a saved snapshot (`--from <name>`) rather than cold-rebuilding large C++/Rust trees across repeated runs.
- Always pass explicit sandbox IDs (`bx_...`); do not rely on the `current` alias.

### One-shot self-cleaning job (preferred when no artifacts are needed back)

```bash
boat run --type large --push . --timeout 1800 --no-env -- make -j8 check
```

Add `--from <saved-snapshot>` for a pre-warmed environment. Pass `--keep` only if you need up to 15 minutes after exit to pull files.

### Multi-step burst job (fuzzing, iterative runs, artifact retrieval)

Create with an explicit `--ttl` (auto-stop defaults to 1 hour; avoid `--no-auto-stop`). The TTL only caps runaway compute: when it fires the box is **stopped, not deleted**, and you still owe the teardown below. Pass `--no-env` whenever running fuzzers or untrusted code:

```bash
SANDBOX_ID="$(boat new --type large --ttl 3600 --no-env --name "work-<task>" --json \
  | jq -r 'select(.event == "ready") | .id')"
```

Upload code and run commands (`boat exec` is faster than `boat ssh`; default timeout 30 s, max 600 s sync, `0` = unlimited streaming):

```bash
boat scp --recursive ./repo "$SANDBOX_ID":/home/user/repo
boat exec "$SANDBOX_ID" --cwd repo --timeout 600 --stream -- cargo build --release
```

For anything longer than a few minutes, run detached. A `nohup … &` inside a plain `boat exec` dies with the session:

```bash
boat exec "$SANDBOX_ID" --cwd repo --detach -- ./fuzz-target -max_total_time=1800 corpus/
boat exec "$SANDBOX_ID" --status <pid>
boat exec "$SANDBOX_ID" --attach <pid>
boat exec "$SANDBOX_ID" --kill <pid>
```

Avoid broad `pkill -f` patterns: they can hit Boat's own agent and make the box unreachable. A box found `stopped` early comes back with `boat resume`.

Auto-stop is **not** an idle timer (`boat exec`/SSH do not push it back). Extend explicitly if needed:

```bash
boat extend "$SANDBOX_ID" --hours 2
```

Pull artifacts and tear down immediately when finished:

```bash
boat scp --recursive "$SANDBOX_ID":/home/user/repo/artifacts ./artifacts
boat delete "$SANDBOX_ID" --yes
for i in 1 2 3 4 5 6; do boat list --all --json | jq -e --arg id "$SANDBOX_ID" 'all(.sandboxes[]; .id != $id)' >/dev/null && break; sleep 10; done
```

### Teardown rule (mandatory confirmed shutdown)

- **Shut down every sandbox the moment its work finishes** — never leave finished boxes running while waiting on another task, review, CI job, or block height, and never keep boxes alive with polling commands (`docker ps`, `test -f *.done`).
- **Confirm shutdown before finishing or reporting ready:** teardown is complete only after `boat delete <id> --yes` succeeds **and** `boat list --all` confirms the sandbox ID is gone (deletion is asynchronous; allow up to a minute). Explicitly confirm in your reply/status that your sandboxes are shut down and deleted.
- **Auto-stop is not cleanup.** A stopped box (TTL fired, `boat stop`) keeps its disk and snapshot, and Boat's 14-day retention cannot be relied on to delete it (boxes have been seen lingering). Stopping is only for a box you will `boat resume` soon.
- Plain `boat list` shows running boxes only, so it hides stopped ones. Always verify with `boat list --all`.
- `boat run` deletes its sandbox when the command exits, so it needs no teardown; prefer it whenever you don't need the box afterwards. With `--keep`, delete the box yourself once you have pulled files.
- An idle box bills like a busy one. A job on agentbox stops boxes that show no command, SSH connection or CPU use for an hour. That includes a quiet devnet or soak test nobody polls. `boat resume` brings one back without its processes, until the reaper deletes it 48 h later. If a box must wait quietly, add it to agentbox's `~/.config/boat-reaper/allowlist`, or create it with `boat new --label keep=1` (idle stop only; forks don't inherit it).
- `boat new` and `boat fork` label each box with its `thread`, `project`, and `host` automatically, for per-thread concurrency enforcement and cost attribution (`GET /usage?groupBy=label:thread`). `boat run` can't carry labels.
- To keep an environment past the job, save a named snapshot (`boat snapshot <id> <name>`), then delete the box. A named snapshot survives `boat delete`.
- A periodic reaper deletes boxes stopped for over 48 hours unless they are allowlisted. It is a backstop, not your teardown.

### Bounded reuse (max 2 Boat.dev boxes per thread)

Prefer **1 box** (or at most **2 concurrent Boat.dev boxes** per thread) and run independent shards sequentially or via CI rather than fanning out. Build once, save a snapshot (10 snapshots included per $20 plan; extras $0.056/day), reuse at most 2 workers, and delete both workers and temporary snapshots (`boat snapshot rm <name>`) as soon as each finishes:

```bash
boat stop "$SANDBOX_ID"
boat snapshot "$SANDBOX_ID" work-base
boat delete "$SANDBOX_ID" --yes
boat new --from work-base --type default --ttl 3600 --no-env --count 2 --json
```

### Boat auth & security

- Pass `--no-env` for fuzzers or untrusted code so account secrets aren't injected into the sandbox.
- Do not copy `~/.secrets/*`, private SSH keys, or personal credentials into a sandbox unless the task explicitly needs them.
- Never print, log, or commit API keys or Boat's `config.json`.
- If `boat status --check` reports signed out on cluster boxes, re-auth via `boat login --key-stdin < ~/.secrets/boat/api-key` (or `boat login` on laptop).
- Full CLI docs: `https://docs.boat.dev/llms.txt` or `https://docs.boat.dev/cli-reference.md`.

---

## 4. DigitalOcean droplet workflow (`doctl`)

Check the `fleet` skill (`services/cloud.md`) for exact `doctl` contexts, account guardrails, and existing infrastructure before creating or touching any droplet.

### Guardrails

- **Always pass `--context <name>` explicitly** (`doctl --context default` is often unconfigured).
- **Never touch droplets or firewalls you did not create** (especially production or `owner:infra` / `management:terraform` droplets).
- **Name and tag every temporary droplet** so it is obviously owned and disposable (e.g. `--tag-names "management:agent,owner:pasta,project:<proj>"`).
- **Capture and delete by exact ID**, never by name/wildcard. Clean up both the droplet and any temporary SSH key you uploaded to DO.

### Choosing a size

- **Reproducible benchmarks (wall-clock / disk timing):** use **dedicated-CPU Premium NVMe** sizes (`c-8-intel`, `g-8vcpu-32gb-intel`, `so-4vcpu-32gb-intel`, `so-8vcpu-64gb-intel`). Avoid shared-CPU (`s-*`) droplets and avoid putting measured paths on attached network block volumes.
- **Heavy non-timing builds/tests (>16 GB RAM):** general/CPU-optimized sizes sized to fit the job (`c-16`, `g-8vcpu-32gb`, `s-8vcpu-16gb`, etc.).

### Short-lived droplet lifecycle

```bash
# 1. Create a throwaway SSH key for this run and register it
ssh-keygen -t ed25519 -N "" -f /tmp/do-run-key -C "ephemeral-run"
KEY_ID="$(doctl --context <ctx> compute ssh-key import "ephemeral-<task>" \
  --public-key-file /tmp/do-run-key.pub --format ID --no-header)"

# 2. Create droplet and capture its numeric ID cleanly (--format ID --no-header strips progress noise)
DROPLET_ID="$(doctl --context <ctx> compute droplet create "<proj>-<task>" \
  --region nyc3 --image ubuntu-24-04-x64 --size c-8-intel \
  --ssh-keys "$KEY_ID" --tag-names "management:agent,owner:pasta,project:<proj>" \
  --wait --format ID --no-header)"
IP="$(doctl --context <ctx> compute droplet get "$DROPLET_ID" --format PublicIPv4 --no-header)"

# 3. Wait for cloud-init; for benchmarks, stop background apt timers and keep the box quiet during measurement
ssh -i /tmp/do-run-key -o StrictHostKeyChecking=accept-new "root@$IP" \
  'cloud-init status --wait && systemctl stop apt-daily.timer apt-daily-upgrade.timer unattended-upgrades 2>/dev/null || true'
```

### Benchmark hygiene on droplets

- Upload every input before measurement starts and avoid touching the droplet while timed runs execute.
- Alternate baseline and candidate runs on the same droplet (and drop page cache between runs when measuring cold I/O) so host jitter doesn't skew comparisons.
- Record the droplet size, CPU model (`lscpu`), kernel, and a quick `fdatasync`/disk baseline alongside results.
- Note: if launching detached scripts via `systemd-run --unit`, export `HOME=/root USER=root` explicitly (systemd units may lack `HOME`).

### Mandatory teardown

Delete both the droplet and the temporary SSH key immediately after pulling results, then verify they are gone:

```bash
doctl --context <ctx> compute droplet delete "$DROPLET_ID" --force
doctl --context <ctx> compute ssh-key delete "$KEY_ID" --force
rm -f /tmp/do-run-key /tmp/do-run-key.pub
doctl --context <ctx> compute droplet list --tag-name "project:<proj>" --format ID,Name,Status
```
