---
name: ui-design
description: Apply strict UI/UX design standards when building, redesigning, polishing, or reviewing web, desktop, or mobile interfaces. Covers zero layout shift, overlays and feedback, color and dark-mode craft, spacing and typography, flow unification, honest states, responsive ergonomics, and visual verification. Use whenever creating, editing, redesigning, polishing, or auditing any user-facing UI, layout, component, modal, form, dashboard, or site.
---

# UI Design

Distilled from repeated real-world UI reviews across desktop, web, and mobile apps. Treat the **Hard Rules** as non-negotiable defects; treat the remaining sections as default craft standards unless a product explicitly asks otherwise.

## 1. Hard Rules (Never Violate)

1. **Zero layout shift on data input, toggles, or async loads.** Layouts must never shift. Controls, tabs, headers, and lists must move **0 px** under the pointer.
   - Route transient outcomes (`Sent`, `Saved`, `Request sent`, errors) to a **shared toast or popup**, never an inline message block inserted above tabs, inputs, or lists.
   - Update the triggering control **in place** (`Copy` → `✓ Copied`, `Send Request` → `Show Request`) instead of inserting extra lines.
   - Open secondary panels (account managers, pickers, autocomplete suggestions) in **modals, sheets, or floating popovers** — never expand an inline block that pushes grids or forms down.
   - For show/hide reveals (blurred media, QR toggles, pending balance breakdowns), **reserve the final footprint up front** so toggling changes visibility/opacity rather than box geometry.
   - On tab switches, keep outer columns fixed (swap inner content instead of hiding whole columns), keep visited tabs mounted/cached so revisiting does not flash skeletons or fade-bounce, and prevent scrollbar-width sideways jiggle with `scrollbar-gutter: stable` and viewport-tall skeletons.
   - Pin interactive actions (e.g., `More`, primary buttons) **above** late-loading async sections so arriving metadata never shoves a button out from under a click.
   - Stream and paginate lists **append-only at the bottom** in deterministic order; never dynamically re-sort visible rows while fetching.
   - Prevent overlay self-shift: reserve toast slot height beside persistent alerts so a toast cannot nudge an alert's Dismiss button, and restore focus without triggering scroll jumps (`scroll-margin-block-end` on content items rather than `scroll-padding` on a container holding a sticky tray).
2. **Never use AI-purple / violet palettes.** Purple/violet reads as generic AI slop. Default to blue, cyan, amber, and neutral slate unless an established product brand requires another color.
3. **Support system Light and Dark themes everywhere.** Apps, sites, builders, embeds, and editors must respond to system theme automatically (plus a manual toggle where appropriate) with zero dark-inside-light bleed or hardcoded black/white text tokens.
4. **No horizontal overflow or clipping at any supported width.** Verify mobile (`390 px`, zero pinch-zoom-out), narrow/intermediate desktop (`768–1100 px`, min window width), and wide desktop (`1440 px`). Use `min-width: 0` and clean grid stacking.
5. **No "agent-isms" in user-facing UI.** Never ship raw protocol internals (`credits`, hex bitmasks, contract IDs, `DAPI`, `[object Object]`, `"in the last 100"`), AI-sounding em-dash marketing prose, or verbose edge-case caveats that no real consumer product would show.
6. **Never silently lose user input.** Block navigation away from dirty forms and prompt to save first; never navigate a user off-page mid-draft to fix a prerequisite.
7. **Always QR, always button.** Never hide deep-link buttons on desktop or QR codes on mobile based on User-Agent or viewport guesses — desktop users run desktop wallets and mobile users scan from a second device.
8. **Never ship visual regressions vs. the live baseline.** Verify every UI change with sharp (`≥2x`) light + dark, desktop + mobile screenshots (see `capture-visual-evidence`), and judge redesigns side-by-side against the current live UI.

## 2. Simplicity, Hierarchy & Restraint

- **Show only what the user needs to act on.** During development, agents tend to dump every field, caveat, verification step, and diagnostic onto the primary view. Do a deliberate simplification pass: lead with one clear verdict or primary action, and tuck proofs, formulas, footnotes, and power tools behind a single aggregate check (`Details`, `More info`, tooltips, or `Advanced`).
- **One unmistakable visual hierarchy per screen or dialog.** Use one filled primary CTA for the happy path, one outlined secondary CTA if genuinely needed, and a collapsed disclosure (`Other ways…` / `Advanced`) for legacy/dev/power options (raw keys, recovery phrases, CLI fallbacks, import/export). Never stack 4–5 equal-weight boxed cards or competing buttons.
- **Lead data pages with a 5-second visual summary.** Prefer a verdict chip + progress bar, stacked share bar, pie chart, or log-scale chart over paragraphs of explanatory prose or raw lifetime totals.
- **Respect the 8/10 restraint rule.** Benchmark consumer surfaces side-by-side against best-in-class peers (e.g., X/Bluesky for social, native wallets for finance). For each element, ask *"could this be clearly and unequivocally better?"* — if it is already ~8/10, leave it alone.
- **Craft beats forced cross-app "unity."** Share structural tokens (surfaces, contrast floors, spacing scale, primary CTA blue), but keep product icons distinct and never force an app into a generic shell that degrades its UX.

## 3. Color, Surfaces & Dark Mode

- **Reserve saturated primary blue strictly for primary CTAs.** Do not paint active tabs, filter chips, stat values, row left-borders, progress bars, or decorative arrows in saturated CTA blue.
- **Dark mode is neither pitch-black nor muddy flat grey.** Avoid overbearing near-black canvases (`#050A16` / `#08090D`) and flat slate themes where page, card, and sunken tracks collapse into dark holes. Use clear stepped elevation (e.g., deep navy-slate canvas → card → raised surface), crisp edge contrast (`≥1.5:1` dark, `≥1.6:1` light), and `≥3:1` non-text contrast for icons and controls. Keep categorical distinctions (filled vs. outlined cards) clear in dark mode.
- **Strict semantic status color + invariant-state rule:**
  - Never use red for neutral categories or decorative warnings, and do not scatter bright-red `Remove` buttons on every list row (tuck destructive row actions into a quiet overflow menu + confirmation).
  - Never use green as a generic brand/accent/metric color (borders, ID chips, reserve numbers, live dots); reserve semantic green strictly for true passing/positive-threshold states (e.g., passing proposals).
  - **Invariant-state rule:** Never color a status indicator that has the same value on every row (`Answering`, `Verified`, `Success`); reserve status color for exceptions and deltas.

## 4. Spacing, Alignment, Grids & Typography

- **One consistent spacing and radius token scale.** Apply uniform vertical stack gaps, horizontal insets, card corner radii, and card-title styles across sections, lists, and modal sheets. Never leave 0 px collisions (warnings touching notes/buttons) or double-stacked shell + page margins.
- **Uniform control sizing & symmetric padding.** Sibling inputs must share nominal widths and heights; select dropdown chevrons must have the same right inset as text has on the left; compact action rows and footer bars stay on one line instead of wrapping awkwardly.
- **Balanced grids & sensible column widths.** Avoid jagged multi-column grids leaving large blank holes (e.g., 1-row cards next to 10-row lists, or 4+2 when 2×3 fits); hide or merge sparse panels. Center content relative to the main column (not main + right rail combined). On wide/iPad/macOS viewports, constrain forms, keypads, and reading columns to centered comfortable max-widths without collapsing pages into narrow ~270 px strips or dead-space single columns.
- **Header & landmark consistency.** Place page header actions in one right-aligned group (never floating mid-header). Keep global landmark slots consistent across pages, and anchor floating action rails to their content column so they never overlap side cards.
- **Legible typography & clear section separation.** Keep UI labels `≥13–14 px` with crisp secondary contrast; never pair huge hero numbers with tiny washed-out captions. Clearly separate distinct sections (e.g., ballot vs. discussion).
- **Single-line middle truncation + full copy for long IDs/hashes.** Display long hashes/IDs on one line (`184696c2…f7e8be4`) with full value in tooltip/aria-label and a copy button that copies the raw string — **except** recipient addresses on send confirmation and own receive addresses, which must stay full to prevent look-alike swaps. Never dump copyable fields into one chunked HTML blob that injects spaces on drag-copy.

## 5. Flows, Navigation & Friction Removal

- **Unify backend seams into one user flow.** Never split one user intent across tabs or screens because the backend differs (multiple providers → one catalog auto-selecting best terms; contacts vs. addresses vs. URIs → one `"Pay to"` field + Contacts button; multiple balance pools → one `"Sending from"` selector with smart default; multiple QR scanners → one smart scanner routing anywhere).
- **Eliminate redundant chrome and extra clicks.** Merge duplicate header identity/wallet controls into one switcher; remove duplicate action buttons routing to the same screen; never make users click Sign In twice or manually dismiss an intermediate `"Sent"` dialog inside an ongoing multi-step flow.
- **Use one-question-per-step wizards for complex setup.** Never dump intro prose, forms, file pickers, and terms tables into one modal. Use a stepped shell (`Step N of M`, sticky footer, radio cards with 1-line descriptions) revealing inputs only on the step that needs them.
- **Make the next step obvious — zero dead ends or disabled puzzles:**
  - Turn recoverable shortfalls into inline prefilled top-up/move steps that auto-resume the original action.
  - Pre-check prerequisites (like balance) before making users fill out doomed steps.
  - Give disabled controls readable contrast and explain *why* they are disabled.
  - Auto-resolve uncertain background state instead of nagging users to click `"Check again"` on `"maybes"`.
  - Allow editing/previewing before login when possible, deferring auth to final save/publish.
  - Never gate one-tap auth (Passkey) behind typing a username; infer lookupable fields; skip forced optional onboarding wizards when sensible defaults exist.
- **Infinite scroll & drill-down by default.** Prefer seamless infinite scroll (with URL state and jump-to-top) over `"Next"` / `"Load more"` buttons (keep manual retry only on error). Make every metric, status pill, sync bar, row, and date that looks clickable actually drill down or filter, and cache Back navigation. Surface the user's own active items and actionable listings first.
- **Platform-fit primary chrome & cross-network empathy.** Match primary entry points to the platform (e.g., no phone-only Scan QR button on a desktop home bar; no stretched-phone layout on iPad/macOS; no web-handoff stubs in native apps). When an ID isn't found on testnet, check mainnet (and vice versa) and offer a one-click `"Exists on <network>"` switch instead of `"Doesn't exist"`. Never silently break bookmarked deep links or stored client state on live/mainnet apps.

## 6. Modals, Sheets & Overlays

- **Distinct surfaces & content-aware sizing.** In dark mode, elevate sheets above the parent canvas (`secondaryBackground` + subtle border/dimming scrim) — never pure black over pure black. Size compact bottom sheets to their content (self-sizing detents); reserve medium/large detents for tall flows. Never double-wrap a detented sheet inside another sheet shell (double grabbers/close buttons).
- **Uniform craft across all sub-views.** Every modal step and secondary sub-view must share the same padding, vertical rhythm, and full-width button polish as the primary view. Never flash a previous step for 1 frame after submit.
- **No `window.confirm` / `alert`, no animated `backdrop-filter` blur, no permanent `overflow: hidden`.** Replace native browser prompts with styled modals; avoid `backdrop-filter: blur(...)` on opacity-fading overlays (triggers 1-frame Chromium flashes); remove `overflow: hidden` after expand animations so focus rings and helper text aren't clipped.
- **Safe dismissal, layering & destructive safety.** Backdrop dismiss requires both `mousedown` and `mouseup` on the backdrop (dragging text selection outside an input must never close a dialog). Never let destructive warnings scroll out of view while the destructive button remains visible. Never trap toasts behind native modals or let persistent alerts cover open confirm sheets.
- **Viewport clamping & clean accessibility.** Clamp popovers/dropdowns inside the viewport edges. Trap Tab/Shift+Tab inside open dialogs, `inert` + scroll-lock the background, close on `Escape`, and restore focus to the opener — without bolting ugly permanent keyboard-hint footers (`↓ · Esc Close`) onto clean UIs.

## 7. Feedback, Progress, Copy & Honest States

- **Live, honest progress.** Multi-stage operations emit real step events showing current/completed/failed steps (never hang on Step 1 then jump to Done). Async external fulfillments use a smooth progress curve (e.g., ~90% by ~7 s easing to ~30 s) with fast polling before surfacing fallback/support UI. Advance to Done as soon as authoritative local state confirms receipt rather than waiting on a lagging external API.
- **Calm pending states; unmistakable high-stakes confirmations.** Close broadcast modals cleanly with a short `"Sent"` toast and subtle pending marker in Activity rather than holding open `"Not confirmed yet — Do not send again"` lectures. Make high-stakes user actions (e.g., accepted vote, incoming payment received) unmistakably clear and rewarding.
- **Scoped banners & actionable errors.** Scope success/status banners and persistent alerts to the active item or wallet ID so they never leak across items/wallets. Show concrete, human errors (exact max spendable amount, why funds are immature, clean reconnect notice on expired session) instead of raw SDK strings or generic catch-alls. Only show risk warnings when checks confirm they apply; never show `"Unverified"` while a normal check is still pending.
- **Honest states & self-consistent numbers.** Never let failed fetches masquerade as empty states (`"No replies yet"`) or empty states as errors. Sync displayed balance, `Max`, and validation to the exact same spendable number. Never silently truncate balances (`0.0099` → `0.00`), show contradictory counts (`4` vs `0`), headline impossible past/unreachable dates, or claim `"Synced"` globally while a tab blocks on syncing.
- **Human units, accurate labels & mainnet safety.** Show human currency (`DASH`, never `credits`), accurate labels (`Claim code` + `Copy code` when delivered in-app, not `PIN` / external `Redeem`), and human names (custom name → username → fallback). Keep raw recovery-phrase entry out of normal mainnet user flows (hide under `Advanced` at sign-in only).

## 8. Input Ergonomics, Performance, Maps & Media

- **Keyboard, drag-and-drop & form polish.** Support `⌘↵` / `Ctrl+↵` to save forms, `Enter`/`Return` to dismiss finished single-action result sheets (autofocused — **never** letting `Enter` confirm a spend), hardware keyboard input on amount/PIN screens, drag-and-drop on upload/import/send dropzones, and typed commas as decimal separators (`1,0` → `1.0`). Show character counters only near the limit (including hidden overhead like attachment URLs); pre-populate pickers instead of blank search walls; keep inline widgets at feature parity with standalone screens.
- **Mobile touch & scroll discipline.** Enforce `≥44 px` touch targets, a single scroll container (`min-h-0`, pinned headers/composers, never force-scrolling users back to the bottom after they scroll up), bottom-nav dismissal while typing in chat, send-without-blur, and 60 fps transform-based bottom sheets with proper `touch-action`. Test mobile UX on **real WebKit**, not just Chromium emulation.
- **No unprompted OS dialogs & no UI-thread freezes.** Trigger clipboard reads and location requests strictly on explicit visible user intent. Keep heavy FFI/DB/network work off the UI thread; avoid cold-load request storms; add timeouts/retries to every remote read; render independent page sections progressively with content-sized skeletons.
- **Maps & visual assets.** Center maps on the *visible unobscured viewport* (accounting for bottom sheets), populate nearby pins even on `"All"` tabs, pick nearest locations first, and avoid top clipping or cluttered marker overlap. Use crisp SVGs or `@3x` assets sized to their container (never upscale small rasters), minimal 1–2 color favicons legible at 16 px on light and dark, and proven QR/UI libraries instead of hand-rolled encoders. Never leak personal emails/domains in mock data; get approval before generating brand artwork.

## Quick Reference

| Area | DO | DON'T |
|---|---|---|
| **Layout** | Reserve fixed slots; update controls in place; `scrollbar-gutter: stable`; popovers/modals for panels; append-only lists | Shift layout on input/toggles/loads; hide columns on tab switch; re-sort visible rows while loading; move buttons under pointer |
| **Color & Theme** | System Light + Dark; stepped dark surfaces (`≥1.5:1` edges, `≥3:1` controls); saturated blue for primary CTA only | AI-purple/violet palettes; pitch-black or flat muddy dark mode; decorative green; coloring invariant states on every row |
| **Hierarchy & Copy** | 1 primary CTA; 5-second verdict + visuals; collapse proofs/advanced into `Details`; plain human language & units (`DASH`) | Equal-weight card walls; prose essays; "agent-isms" / `credits` / `[object Object]`; visible `↓ Esc` a11y footers |
| **Flows & Modals** | Unify split backend flows; stepped wizards; inline shortfall recovery; infinite scroll; always QR + always button; content-sized elevated sheets | Split flows by provider/source; force dismissing intermediate `"Sent"` modals; `window.confirm`; animated `backdrop-blur`; black-on-black sheets |
| **States & QA** | Live step ticks; honest empty vs. error; scoped banners; `⌘↵` save & dirty-form guard; `≥2x` light/dark/mobile before/after proof | Lecturing pending modals; `"Unverified"` while pending; contradictory counts; unverified dark mode; visual regressions vs. live |
