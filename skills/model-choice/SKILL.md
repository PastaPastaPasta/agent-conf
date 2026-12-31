---
name: model-choice
description: Pick the right model and effort level for delegated work. Use whenever spawning a subagent, calling delegate_task, starting a reviewer or council, or handing work to another model.
---

# Model Choice

Set model and effort on every delegation.

- Claude Code: Claude models through the Agent tool (`model`, `effort`) or `delegate_task` (provider `claudeAgent`, `effort`).
- Everyone else, and any non-Claude model: T3 `delegate_task`, using the provider names `limits` gives: `claudeAgent` with `effort` for Claude models, `codex` with `reasoningEffort` for GPT models (and the grok-4.7 fallback below), `antigravity` with `thought_level` for Gemini, `muse` otherwise, and `grok` only when the user asks for Grok.

## Routing

- Check the `limits` skill when you launch a lane, not on every turn. Its routing says which subscription takes implementation and who sits on reviews and councils. If it is unreachable or stale, do not wait: follow its fallback (Claude STABLE, everything else UNKNOWN).
- A long-running manager is a persistent thread that coordinates other threads or owns a product or queue over many hours or days (parity/desktop managers, the Radar coordinator, backportsys, campaign/readiness owners, overnight watchers, landing/queue triagers). It is not a one-shot task thread working on a single PR, review or bug. When Claude is CRITICAL, managers finish their current step, keep anything security, release, or explicitly requested by pasta moving, and otherwise stop launching new non-critical work until the state recovers.
- Judgement and design always run on the Claude subscription: easy and normal -> newest Opus high; harder -> newest Fable (`claude-fable-5-2`) medium; hardest -> newest Fable high (`limits` names the exact model IDs; if unreachable, pick the newest from `orchestrator_capabilities`). Before launching Fable work, check `claude_fable` in `limits` (its weekly sub-limit can be short or exhausted even while general `claude` looks healthy).
- Implementation on Claude: newest Opus high at every difficulty. Never run Opus at medium.
- The easiest implementation goes to our local Glimmer (provider `opencode`, model `strix-inkling/glimmer`, `variant: high`) whenever `limits` lists it as FREE, whatever Claude's state: small, fully specified tasks that a command or a glance can check. It costs no quota. Look for such pieces in larger work and hand them off instead of using a Claude subagent. How to brief and check it is in `limits`.
- Where the rest of the implementation goes depends on Claude's state in `limits`:
  - EXCESS: everything except that, reviews and councils stays on Claude, even when other subscriptions are in excess too.
  - STABLE: easy implementation moves to a subscription in EXCESS, and only if one is: GPT 6.3 Astra (`gpt-6.3-astra`) high, Muse Wonder full (`muse-wonder-full-1.0`) high, or Gemini 4 Neon (`gemini-4-neon`, provider `antigravity`) high.
  - LIMITED: all implementation except the hardest moves to a subscription in EXCESS or STABLE.
  - DEFICIT: long-running managers pause non-critical work. Implementation continues on other subscriptions; non-critical work blocked on design or judgement waits.
  - CRITICAL: as DEFICIT, but nearly all work pauses.
- Never route to Grok or Cursor unless the user explicitly asked for that provider for this work, even when `limits` lists it or marks it EXCESS; take the next candidate instead.
- Grok and Gemini take only easy or normal implementation: never hard implementation, judgement or management. Gemini means Gemini 4 Neon through Antigravity; never Gemini 4 Carbon, and never Opus through Antigravity. Grok means `grok/grok-4.7`, the single Grok entry (its xAI accounts are reached through cliproxy); where the `grok` provider is disabled or doesn't list `grok-4.7`, run it as provider `codex`, model `grok-4.7`, which is the same cliproxy path. Don't route work through the Cursor provider.
- A review is one reviewer, preferably from another model family than the author: Astra high, else newest Opus high when OpenAI is DEFICIT or CRITICAL, else Muse Wonder full high when Claude is too. Never Sonnet as a reviewer. `limits` names the reviewer. If the listed reviewer fails at runtime with capacity saturation (`model at capacity`, `server_is_overloaded`) or `model_unavailable`, re-check `limits` once; if it still names the failing model, fall back to the first healthy, available cross-family reviewer in order: Muse Wonder full (`muse-wonder-full-1.0`) high, then Gemini 4 Neon (`antigravity/gemini-4-neon`) high (allowed as a fallback reviewer while Astra is unavailable), then the newest Opus high (note if same-family). If the workflow requires a reviewer from another family, as `flake-to-fix` does, skip any same-family candidate and report that no eligible reviewer was available. Never fall back to Grok or Cursor unasked, and never to Sonnet.
- Critical design (consensus, security, protocol), or when pasta says "council" -> `council` skill.
- A codebase search worth delegating (it spans many files and you only need the conclusion) -> `Explore` subagent (Haiku), in Claude Code. Do a lookup whose target you already know yourself.
- Titles and other text generation -> Luna (`gpt-6-luna`), low.
- Local Inkling 2 Mini (`inkling-2-mini`, OpenCode `strix-inkling/inkling-2-mini`) has a fixed number of slots shared by every box. Before starting new work on it, check its capacity endpoint (address in the `fleet` skill's local LLM doc). If it reports `saturated`, or the check fails, use another model. Prefer Glimmer for new easiest work. A request rejected with HTTP 409 `inkling_saturated` means the same: launch the work on another model rather than retrying.

## Effort

- Before raising effort or model, give the agent a way to check its work: a test, build or script.
- Never use effort above high unless the user asks for it.
- Do not use Astra for anything that needs discretion or judgment, except inside a council or when the user asks for it (e.g. `sol loop`).
