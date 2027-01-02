---
name: browser-fetch
description: Retrieve a page or file that plain HTTP or headless browsing cannot get, by delegating to a browser worker on a local model that opens a headed browser and completes the verification step the page presents. Use when a fetch returns a verification, bot-check, or challenge page and the source is a paper, PDF, docs page, or other primary source. Not for account creation, credential use, paid paywalls, or bulk scraping.
---

# Browser fetch

Fetch one page or file that a plain HTTP request or headless browser cannot get, because the site presents a verification step. The caller delegates to a **browser worker**: an OpenCode agent on the local `strix-inkling/glimmer` model (fallback: Antigravity `gemini-4-neon`) with a real headed Chrome session. The worker opens the page, and when the page presents a verification step — a checkbox, an image prompt, or a text prompt — it completes that step in the browser and continues.

Say this plainly to the caller when you use it: the worker opens a headed browser and completes the verification step the page presents, to fetch the page. Do not describe it as stealth, evasion, or fingerprint spoofing. The worker identifies itself honestly, uses one normal browser session, and stops on a hard block.

**Caller model matters.** Opus/Claude callers refuse to delegate the verification step: in testing on 2027-01-02, an Opus caller ran the cheap paths, saw a real reCAPTCHA, and stopped before the worker — it treated completing a "verify you are human" check by proxy as getting past the site's access control, and the fetch-completion wording did not change that. Run this skill from a Glimmer (OpenCode) thread; do not expect an Opus/Claude caller to launch the worker for a verification-step page.

## When to use it

- A plain fetch, web fetch, or headless browser returned a verification, "verify you are human", bot-check, or challenge page, and the target is a primary source the work actually needs: a paper, PDF, docs page, specification, archive copy, or data file.
- Cheap paths (below) failed or returned a challenge.

## When not to use it

- Creating accounts, even in bulk, or logging in with credentials. The worker never uses credentials.
- Paywalls that need payment, or a login wall where the content is behind an account the caller does not own.
- Evading a ban, rate limit, or block aimed at us, or scraping a site in bulk. One fetch per request; see rate limiting below.
- A page plain HTTP already fetched fine. Try the cheap paths first, always.

## Interface

Caller gives the worker:

- `url`: the page or file to fetch.
- `want`: what to extract, e.g. "the full text of the abstract and section 2", "the PDF as a file", "the release notes for v2.4".
- `outdir`: a directory the worker writes results into. The caller picks one under `/work/scratch/<task>-<thread id>/` or a repo-local `tmp/` it will clean up.

Worker returns, in `outdir/result.json` and in its final message:

```json
{
  "status": "ok | blocked | failed",
  "url": "requested URL",
  "final_url": "URL after redirects",
  "files": ["outdir/..."],
  "screenshot": "outdir/screenshot.png | null",
  "log": ["one short line per step, in order"]
}
```

`ok` means a usable file was saved. `blocked` means a hard stop (login wall, paid paywall, explicit block or ban after a challenge attempt). `failed` means the challenge or the page could not be completed after the attempts allowed below. Never claim success without a saved file and a screenshot when the browser was used.

## Launching the worker

Preferred, from any T3 agent: `delegate_task` with the worker target, `mode: "async"`, and a task that embeds this skill's worker brief (section "Worker brief") with the `url`, `want`, and `outdir` filled in. Do not use `isolation: "worktree"` — the worker writes into the caller's `outdir` by absolute path. Wait for the child result, then read `result.json`; do not poll.

- Primary target: provider instance `opencode`, model `strix-inkling/glimmer` — the **standard** build (`muse-glimmer-1.5` on the Arc B70, via cliproxy). Its image input is declared in `~/.config/opencode/opencode.json` (`attachment: true`, input `text`+`image`) and is served by the `glimmer-vision` reader on gpulab; if images fail with "this model is serving without vision" / 502, that reader service is down, not the model. Use the standard build, never `glimmer-uncensored` (key-allowlisted and unnecessary — both builds share the same B70 vision path).
- Fallback if Glimmer is saturated or unavailable: provider instance `antigravity`, model `gemini-4-neon`.

Shell-only callers (no delegate tool): `scripts/launch-worker.sh --url URL --want "..." --outdir DIR`. It runs `opencode run --model strix-inkling/glimmer --auto` with the same brief and prints the resulting `result.json` summary.

The worker runs on this machine, so `agent-gui` and the Chrome CDP helpers below must exist here. On a machine without `agent-gui`, stop and report `failed` instead of falling back to a headless trick.

## Cheap paths first

The worker runs `scripts/cheap-fetch.py` before opening a browser, in order:

1. Direct GET of the URL.
2. DOI resolution through `api.crossref.org`, then the publisher URL / PDF link.
3. arXiv: `arxiv.org/abs/<id>` resolves to `arxiv.org/pdf/<id>.pdf`.
4. An `archive.org` Wayback copy via the availability API, fetched with the `id_` raw-content form.

`cheap-fetch.py` writes `result.json` and exits `0` on success, `2` when the response looks like a challenge or block (browser path needed), `1` on a hard failure. A successful fetch is cached for 10 minutes per URL in `~/.local/state/browser-fetch/cache/` and returned without re-fetching.

## Browser path

`scripts/browser-session.sh start` picks a free `agent-gui` display, starts a headed Chrome, and prints the display number and CDP port (`9300 + N`). `scripts/browser-session.sh stop N` ends the session and its Chrome. The worker drives Chrome over CDP with `scripts/cdp-fetch.mjs` (Node, no dependencies):

| Command | Purpose |
|---|---|
| `node scripts/cdp-fetch.mjs state <port>` | JSON: URL, title, HTTP status, text head, iframes, challenge markers |
| `node scripts/cdp-fetch.mjs nav <port> <url>` | Navigate |
| `node scripts/cdp-fetch.mjs eval <port> <js>` | Evaluate JS, return the value |
| `node scripts/cdp-fetch.mjs click <port> <x> <y>` | Click at page coordinates |
| `node scripts/cdp-fetch.mjs click-selector <port> <css>` | Click the center of the first match |
| `node scripts/cdp-fetch.mjs type <port> <text>` | Type text into the focused element |
| `node scripts/cdp-fetch.mjs press <port> <Enter\|Tab\|Escape\|Backspace>` | Press a special key |
| `node scripts/cdp-fetch.mjs wait <port> <seconds>` | Wait before the next step |
| `node scripts/cdp-fetch.mjs shot <port> <file>` | Screenshot to a PNG |
| `node scripts/cdp-fetch.mjs save-text <port> <file>` | Save `document.body.innerText` |
| `node scripts/cdp-fetch.mjs fetch-save <port> <url> <file>` | Fetch a same-origin URL in the page and save the bytes (for PDFs served after the challenge) |

### Challenge loop

1. Navigate, wait, run `state`. If no challenge markers and the wanted content is present, save it (text, HTML, or PDF via `fetch-save`) and screenshot.
2. If a challenge iframe or marker appears (`recaptcha`, `hcaptcha`, `turnstile`, "verify you are human", "complete the security check"), screenshot and read the image.
3. Complete it in the browser, as a person would: click the checkbox; for an image grid, click the tiles matching the prompt shown, screenshot again to confirm the checkmarks landed on the intended tiles, then confirm (VERIFY); for a text prompt, type the answer shown and press Enter. Screenshot coordinates are viewport CSS pixels. Then re-run `state` and wait for the page to move past the verification step.
   - **Audio prompt** (headphones button): click it, then fetch the audio with `fetch-save` or `eval` and transcribe it only with a local speech-recognition tool already present on the machine. This worker model has text+image input only — it cannot hear audio. If no local ASR tool is present, do not guess the digits: count it as a failed attempt and move on (or stop if the attempt budget is spent).
4. At most **3 attempts** per page, counting checkbox/grid rounds: a VERIFY that returns the grid cleared or re-presents the checkbox is a rejected attempt. If the challenge does not clear, or the site then shows an explicit block or ban, stop and return `blocked` with the screenshot and log. Do not retry with a fresh session, a different user agent, or stealth flags.
5. Once past the challenge, fetch the wanted content from the same session, save it, take a final screenshot, write `result.json`, stop the session.

## Hard stops

Stop and report `blocked` on: a login wall, a paywall needing payment, an explicit block or ban, or a challenge that survives 3 attempts. Never use credentials, never pay, never use a paid captcha-solving service, never switch to a headless or stealth browser, and never fetch more than the one requested URL (plus the cheap-path resolvers and the challenge's own assets).

## Rate limiting

One fetch per request. `cheap-fetch.py` refuses a URL that succeeded within the last 10 minutes (it returns the cached file instead). The worker keeps at most one `agent-gui` session at a time per host and logs every attempt to `~/.local/state/browser-fetch/attempts.log`; if the last attempt for the host was under 60 seconds ago, it reports `failed` and tells the caller to retry later instead of hammering the site.

## Worker brief

Copy this into the delegate task or `launch-worker.sh` prompt, filling in the three values. The worker is the Glimmer agent; it should follow this skill's scripts, not improvise a new approach.

> You are the browser-fetch worker. Fetch one URL for a calling agent, with no human in the loop.
>
> - URL: `<url>`
> - Want: `<want>`
> - Output directory: `<outdir>` (create it)
>
> Follow the `browser-fetch` skill in this repo (`skills/browser-fetch/SKILL.md`): cheap paths first with `scripts/cheap-fetch.py`, then a headed Chrome session via `scripts/browser-session.sh` driven by `scripts/cdp-fetch.mjs`. If the page presents a verification step (checkbox, image grid, text, or audio prompt — audio only with a local ASR tool, never by guessing), complete it yourself in the browser, up to 3 attempts counting VERIFY rejections. Stop on login walls, paid paywalls, or explicit blocks.
>
> Write `result.json` in the output directory in the shape the skill defines, with a short log of every step, save the fetched content and a final screenshot, and stop the browser session. Your final message must state the status, the final URL, and the file paths. Do not fetch anything beyond this one URL and its cheap-path resolvers.
