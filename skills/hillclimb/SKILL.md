---
name: hillclimb
description: Iteratively improve a measurable target (eval score, benchmark time, cost, latency, pass rate) with a disciplined measure-change-measure loop using a held-out split, noise floors, one change per round, and keep/revert gates. Use when asked to hillclimb, optimize against an eval or benchmark, tune a prompt/skill/config against a score, or "make this number go up/down".
---

# Hillclimb

A loop that moves one number: run the eval, read the failures, make one
change, re-run, keep or revert, repeat until plateau or budget. The loop is
easy; the discipline is the point. **The result is the held-out delta versus
baseline.** Gains on cases you read while iterating are process, not result.

Design follows Anthropic's `claude-api` hillclimb guide
(`github.com/anthropics/skills` → `skills/claude-api/shared/evals/eval-hillclimb.md`)
and the "Automating eval design and hillclimbing" post. For a Claude-powered
app with an LLM eval, read that guide too: it has a runner scaffold, a report
builder, and cost/latency sub-guides. This skill generalizes it to any target,
including deterministic benchmarks and test suites.

Be recommendation-first: every question carries a concrete default. Ask with
`AskUserQuestion` (batch up to 4). On Grok Bot-spawned threads, follow the
global instructions instead (`t3-notify send`, no `AskUserQuestion`).

## Step 0: There must be a runnable eval

Need a command that exercises the target against a fixed case set and records
**per case**: the score (or grade dict), and where relevant the full
transcript/log, model id from the response, token usage, and wall time, all
from the same run. An aggregate alone is not enough.

- Search the repo for an existing runner first. Run it once and look at the
  output shape.
- Make sure it measures the outcome you want, not a proxy you assume
  correlates. If a cheap proxy is used per round, run the real eval on the
  winner at the end.
- Ask how retries work. Score strictly per attempt and count retry spend.
- No eval: **stop.** Hillclimbing without one is editing and hoping. Offer to
  build one (sourced from real failures/bug reports first, a few hand-written
  cases, synthetic last; cheapest grader that fits; rubric of checkable claims,
  not a 1–5 scale; judge model ≠ model under test).

## Step 0.5: Prove the eval can be climbed (hard gate)

Each of these has silently wrecked a run. Do them before round 1.

- **Noise floor vs headroom vs minimum worthwhile win.** Show all three. Noise
  floor = CI half-width of the paired difference at the current cases × reps
  (binary pass rate: ≈ `1/sqrt(n·reps)`; benchmarks: run the no-change config
  ≥3 times, interleaved). If noise exceeds headroom or the smallest win the
  user would act on, the loop can't show a real gain. Offer more reps, more
  cases, or a finer metric now.
- **Headroom.** Baseline ≥ ~95% on quality → suggest climbing cost or latency
  at parity instead.
- **Mechanism is wired.** One-off probe that the thing being tuned actually
  takes effect end to end (tool is in the tool list, flag reaches the binary,
  param propagates to subagents). Disable it: if the score barely moves, the
  eval isn't measuring it.
- **Recompute the headline from raw per-case rows** yourself. Mean-vs-sum
  bugs produce phantom breakthroughs. Too good to be true = measurement bug
  until hand-checked.
- **Spot-check grading on the worst baseline cases.** Is the grader fair and
  the expected value correct? Triage every zero as infra error vs real
  failure; exclude infra errors from the denominator. Confirm the grader reads
  the artifact the agent actually wrote and nothing outside the fixture
  (repo state, clock, leftover files) can flip it.
- **What actually ran.** Read the model id from the response, the binary
  hash/commit from the build. Silent substitution invalidates comparisons.
- **Stochastic build step** between lever and score (an index, a generated
  corpus, a compiled artifact with nondeterminism)? Rebuild the unchanged
  baseline 2–3 times and score each. That spread is the floor a change must
  clear.
- **Ground truth is structurally unreachable.** Not in the prompt, not in a
  readable file, not in a mounted fixture, not fetchable from a public mirror.
  "Don't look" in a prompt is not a defense.

## Step 1: Goal and scope

Ask first, listing the metrics the eval actually records:

- **Raise `<headline>`** (default when there's clear headroom)
- **Cut cost** holding `<headline>` within noise
- **Cut latency / runtime** holding `<headline>` within noise
- **Move to `<other model/platform>`** and recover `<headline>`

The answer fixes the target, its direction, and the guardrails (every other
recorded metric must not regress outside noise). Record it in `_state.json`.

Then scope: what is editable (system prompt, a skill/instruction file, tool
descriptions, model/effort/params, compiler flags, config, harness code, "all
of it") and what is **off-limits** (always ask; there usually is something).
Record the **harness paths** (runner, grader, fixtures). Edits to them need
user sign-off before the next run, because they change the ruler.

Prefer targets that are cheap to change and revert (text, config) and whose
effect is attributable. For a skill/instruction file, settle whether it's
injected directly (tests content) or found via real discovery (tests
triggering too).

The analyzer may be a stronger model than the one under test (see
`model-choice`). Changes needn't be prose: a script, table, or worked example
is often better.

## Step 2: Stopping condition, cadence, budget

One question covers both stopping and check-in cadence:

- **Until plateau** (default): target improves by less than δ for K ≥ 3
  consecutive rounds, or a guardrail regresses outside noise. δ must exceed
  the noise floor.
- **One round at a time**: propose, run, report, ask.
- **N rounds**, then report and ask.

If cost matters, estimate total = (rounds + 1) × reps × measured cost per
pass, from real usage and a timed real run. Get a ceiling. Never silently
subset the case set to fit; offer fewer rounds/reps, a cheaper judge, or
trimming to discriminating cases with a full-set confirm at the end.

For heavy benchmarks, check host headroom and use `cloud-compute` for
reproducible runs (fixed hardware, fixed concurrency, interleaved configs).

**Get the plan approved before touching files:** a scope table (will change /
won't touch), who applies changes (default: you apply, user reviews; offer
per-round diff approval for customer-facing, legal, or regulated content),
and a short approach paragraph with the round cap.

## Step 3: State, split, baseline

Keep everything on disk so a fresh session can resume. Reuse the user's
results layout if one exists; otherwise default to
`.hillclimb/<flow>/` (gitignored unless the user wants it committed):

```
.hillclimb/<flow>/
  _state.json      # goal, scope, split ids, reps, best round, harness paths, env fingerprint
  narrative.md     # status table + running summary; rewritten every round
  baseline/        results.jsonl  summary.json  traces/<id>_rep<k>.json
  v1/              change.md  change.patch  <artifact snapshot>  results.jsonl  traces/
  v2/ ...
```

`results.jsonl` holds one row per (case, rep), appended as each finishes:
`{case_id, rep, tags, grade, model, usage, latency_s, error?}`. `change.patch`
is cut against the real source paths so it applies to the repo directly.

**Split** (fix once, never change):

- **Default train/test.** Random, stratified by primary tag, **never by
  baseline score** (hand-picking the worst cases tunes for the tail and
  regresses to the mean). The analyzer reads train only. Test is scored every
  round and picks the winner. After baseline, check that train and test means
  agree within noise; re-draw if not.
- **Small set or cross-case metric**: no split. Score everything, lean on
  reps, and label results **directional**.
- **Large set (~150+)**: optional validation slice picks winners; test runs
  only at the end.
- **Deterministic benchmarks**: "train" is the workloads you profile and read;
  "test" is held-out workloads/inputs you only time. Overfitting is tuning to
  the benchmark's inputs.

**Baseline**: unmodified, full set, chosen reps. Record an environment
fingerprint (commit, lockfile hash, model id, hardware, flags). Re-check it
each round. A changed fingerprint means re-baseline, or run a no-change
control beside the candidate and gate against the control.

## Step 4: The loop

Each round: **analyze → apply → run → record → decide.** Two rules never
bend: only train traces are read, and the case set and budget don't change
without the user.

Run the eval as a background command, not a subagent (`run_in_background`
with a timeout that covers it, then `t3_background_wait`). Before the first
unattended round, show the exact runner command and have the user allow it.
That allowlist entry is the loop's security boundary. When a run exits,
check on disk that the row count equals cases × reps before trusting it.
Resume must be idempotent per (case, rep).

**Analyze.** Spawn one **fresh** analyzer subagent per round. Give it the
explicit train trace paths (not the traces dir), the train rows of
results, per-case history across rounds (train rows only), the current
artifact, scope/off-limits, the target metric, guardrails, and the noise
floor. The outer session sees scores only and never reads transcripts. That
separation is the isolation guarantee. Skip the analyzer when the next change
is already obvious.

Analyzer brief (adapt):

> Current `<artifact>` is below, with train rows and traces. Target:
> `<metric>` (`<higher|lower>`). Must not regress: `<guardrails>`. Off-limits:
> `<...>`. Find the worst cases on the target and a few best for contrast.
> Name the **single behavior** that costs the most, how many cases show it,
> and how much it costs in total (the cap on any fix's gain). Noise floor is
> ±X: if a full fix still lands inside it, say so instead of proposing. Else
> propose **one** root-cause change as a unified diff (it may touch several
> places, but every hunk serves that one behavior). Describe the failure
> *behavior*. Never paste case-specific nouns or phrases into the artifact.
> If you propose removing something, name the cases you expect to regress.
> Trying a different lever (param, tool description) is fine. Quote cited
> trace lines verbatim with their file paths. Never reference test cases.

**Only spend a round on a change the eval can see**: rewrite the causing
section, add the missing rule/capability/fact, or flip a parameter. Rewording
a line is not that. One hypothesis per round. No unrelated bundling.

**Apply.** De-fluff first: cut platitudes, restated defaults, and advice
with no operational content ("be careful", "think step by step"). Edit the
real files, save `vN/change.patch` and a full artifact snapshot. If a harness
path changed, stop for user sign-off.

**Pre-flight gates** (each costs one case): premise-probe config levers
(confirm the server accepts and echoes them); print resolved scope (cases ×
reps × model × est. cost) and stop if it differs from the plan; run a canary
case before an unattended or expensive pass and hold if errors or latency
look degraded.

**Run** the full set at full reps, every round, so all rounds stay comparable.
A round whose error profile differs grossly from baseline is void: rerun it.

**Record.** Update `_state.json`. Rewrite `narrative.md`: status table on top
(round, one-line change, test, train, guardrail/perf columns with ratios vs
baseline, $/run, cumulative spend summed from raw rows including failed
attempts), then one paragraph on what's winning and why. Chat gets one line:
`v3 test 0.71 → 0.74 — <change>` plus the path. Every metric that informs a
recommendation must be on disk in the rows before you recommend.

Track a **mechanism-engaged** indicator (tool called, file written, flag
hit) separately from the score. If the score moved but engagement didn't,
it's probably noise or a harness artifact.

A judge-graded jump bigger than the change can explain is **suspicious until
hand-checked**. Note it in `summary.json`.

**Decide:**

| Outcome | Action |
|---|---|
| Train ↑ and test ↑ (outside noise) | Keep |
| Train ↑, test flat | Overfit: revert, try a different angle |
| Either regresses | Revert before the next round (never stack on a regression) |
| Train ↓, test ↑ | Noise at low reps: keep only if it repeats on a re-run |
| Tie | Prefer the later round |

To tighten an interval, append reps to that variant and to baseline rather
than opening a new round. Approaching the budget with the score still
climbing: offer to extend. Plateaued: offer to retarget to the guardrail with
the most headroom (ask first) before stopping.

## Step 4.5: Stalled? Categorize instead of grinding

Two or three rounds without clearing the noise band → one round with **no
edit**. A fresh analyzer buckets every remaining train failure:

| Bucket | Tell | Do instead |
|---|---|---|
| Artifact gap | Needed fact/capability missing; model guesses | Keep looping |
| Grader disagreement | Output looks right but is marked wrong; task and rubric disagree | Fix the grader, re-grade every variant from stored outputs, compare rankings. If the ranking flipped, propose restarting from baseline |
| Harness/infra | Errored or infra-marked zeros | Fix the harness; exclude from the denominator |
| Structural | Content exists but isn't reached; one dimension lags regardless | Reorganize (consolidate, split, reroute), don't add more |
| Variance | Flips between identical runs ≈ round deltas | At the floor: report best, offer more reps or a retarget |

Write the bucket counts to `vN/change.md`. A **long tail** of many tiny
uncovered dimensions justifies one deliberate **breadth pass** (all minimal
fixes at once). That's the one sanctioned break from one-change-per-round. A
bucket that resists three rounds of correct-looking content → re-read its
rubric before round four.

## Step 5: Report and hand back

Leave the code at the **test-best** round. Final `narrative.md` and a short
companion report (PR body or markdown):

- **Headline**: baseline test → winner test, each with a CI, and the delta.
  **Within noise → say so and recommend not merging.**
- Per-round table (train and test side by side; grey out deltas inside
  noise; call out train/test divergence).
- Applied changes, each with its one-line why, tagged **[REQUIRED]** (fixes
  something broken) or **[TUNE]** (a judgment call the user can decline).
- Failure taxonomy when zeros have mixed causes (refusal / infra / timeout /
  real miss).
- If the artifact serves several models or platforms, re-run the winner on
  each and report per model.
- Two or three before/after pairs on the same case.
- What you'd try next, concretely.

For code changes, follow the global workflow (`code-review-validator`,
commits, `file-pr`). Offer to commit the eval itself; it lets the next
model or platform be re-baselined without rebuilding.

## Failure modes

- Reading or tuning on test cases, including test rows in the history.
- Ground truth reachable by the model under test, from disk or the internet.
- Trusting an implausible jump, or a gain you can't tie to a mechanism.
- Climbing an eval that skipped Step 0.5.
- Changes smaller than the noise floor, untracked bundling, accumulating fluff.
- Overgeneralizing from one vivid failure.
- Averaging refusals or infra failures into capability scores. Set the scrub
  rule before the scores exist.
- Platform, deps, or harness shifting mid-loop: pin them.
- Losing state: write it every round, not at the end.
- Editing off-limits content. Treating the budget as a wall, or ignoring it.
