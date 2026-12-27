---
name: critical-ci
description: Clear the dashpay CI runner queue for one critical PR, run or workflow, then rerun what was cancelled. Use when the user (or Dob) says "critical-ci" or calls a dashpay PR, release or workflow "priority critical CI".
---

# Critical CI

Gives one dashpay PR, run or workflow the runners first. Queued runs in its way are cancelled, their PRs get a comment, and the runs are rerun when the critical work is done.

Only use this when the user or Dob names the critical CI. Your own PR being slow is not a reason; ask first. If another incident is open for different work, ask which goes first.

`scripts/critical_ci.py` (in this skill's folder) does the work. It needs Python 3 and a `gh` login with write access to the dashpay repos.

## 1. Set the terms

- **Critical URL:** a PR (`…/pull/N`), a run (`…/actions/runs/ID`) or a workflow (`…/actions/workflows/FILE.yml`, plus `--ref BRANCH_OR_TAG` when others use that workflow too). Prefer the PR or run: a workflow URL without `--ref` makes every active run of it critical.
- **`--what`:** what it is, e.g. `the v24.1.0 release build`.
- **`--until`:** a stop condition others can check, e.g. `v24.1.0 is published` or `PR #123 is merged`. Take it from the request; if it gave none, use "its CI has passed".

`--what`, `--until` and the URL go into comments on public PRs. For a private repo or an unannounced security fix, ask the user what may be said before clearing.

## 2. Plan, then hold

```bash
S=<this skill's folder>/scripts/critical_ci.py
python3 -I $S plan --critical URL
python3 -I $S hold --critical URL --what "…" --until "…" --harness Claude --model <your exact model ID>
```

Read the plan before you hold: check that `needs:` lists the right runners (later stages are guessed from the workflow's recent successful runs) and that nothing on the `cancel` lines is itself a release or another priority. `plan` changes nothing; `clear` takes the same arguments as `hold` and makes one pass.

`hold` makes a pass every 3 minutes, because new pushes and later stages of the critical CI refill the queue. It exits 0 when the critical runs finish and 3 after 110 minutes; on 3, run it again. Run it in the background in a way that survives (your harness's background task, or `systemd-run --user` on Linux) and wait for it to exit.

If the critical CI has not started, there is nothing to read runner labels from: pass them, e.g. `--labels dash-x64-build --labels self-hosted,Linux,rust-ci`.

What a pass does:

| Queued run | Action |
|---|---|
| Doesn't need a runner the critical CI needs | Left alone |
| Has a running job | Left alone. GitHub can only cancel whole runs, so a later pass takes it once nothing in it is running |
| PR run | Cancelled, even if its workflow name says release: on a PR that is a trial build |
| `develop`, `master`, `v*-dev` or other branch run (push, schedule, manual) | Cancelled only if it is queued ahead of a critical job that is waiting |
| Tag, release or deploy run | Left alone; ask the user if it blocks |
| Merge queue, comment-triggered and other events | Left alone |

GitHub-hosted runners share one org-wide limit across all Ubuntu and Windows labels, and macOS has its own smaller one, so the script treats each group as one pool. Cancelling a run also drops its queued jobs for other runners; they come back with the restore. The script checks for running jobs right before each cancel, so only a job that starts in that instant can be caught. If running jobs are what the critical CI is waiting for, tell the user and let them decide.

The queue comes from https://status.testnet.networks.dash.org (its public view hides private repos, so the script asks GitHub about those). If that page is down, it scans GitHub instead.

## 3. Restore

When `hold` exits, check the stop condition itself: green CI is not a published release. If the critical CI failed and will be fixed and rerun, fix it and `hold` again. Once the condition is met, or the user calls the work off:

```bash
python3 -I $S restore --critical URL --harness Claude --model <your exact model ID>
```

Pass the same `--critical` and `--ref`. This reruns the cancelled jobs and comments on each PR. It skips runs whose PR has closed or has newer commits, runs someone already reran, and branch runs with a newer run of the same workflow. If it says to run it again, do; a run that is still being cancelled can't be rerun yet.

**You own the restore.** Don't end the task, settle the thread or hand off while `list` shows your incident as `OPEN`. The record is in `~/.local/state/critical-ci/` on the machine that ran `hold`, so restore from there. If it is lost, rerun the runs linked in the PR comments.

## 4. Report

Say which runs were cancelled, rerun and skipped (with reasons), and anything left in the way. If a cancelled branch run was not rerun, name it: it had no PR to comment on.
