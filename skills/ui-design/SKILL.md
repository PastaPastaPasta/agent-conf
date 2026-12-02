---
name: ui-design
description: Apply strict UI/UX design standards when building, redesigning, polishing, or reviewing web, desktop, or mobile interfaces. Covers zero layout shift, overlays and feedback, color and dark-mode craft, spacing and typography, flow unification, honest states, responsive ergonomics, and visual verification. Use whenever creating, editing, redesigning, polishing, or auditing any user-facing UI, layout, component, modal, form, dashboard, or site.
---

# UI Design

Recurring UI/UX standards distilled from repeated reviews across desktop, web, and mobile apps.

## Hard Rules
1. **Zero layout shift.** Never shift layout on data input, toggles, tab switches, or async loads — controls, tabs, headers, and lists must move **0 px** under the pointer.
   - Put transient outcomes (`Sent`, `Saved`, errors) in a shared toast/popup; update the triggering control in place (`Copy` → `✓ Copied`, `Send Request` → `Show Request`).
   - Open secondary panels and autocomplete suggestions in modals, sheets, or floating popovers — never inline blocks pushing content down.
   - Reserve footprints up front for show/hide reveals and conditional summaries; keep outer columns fixed and visited tabs cached (`scrollbar-gutter: stable`, viewport-tall skeletons); pin actions above late-loading sections; stream lists append-only at the bottom (never re-sort visible rows while loading).
2. **System Light + Dark parity everywhere** (apps, sites, builders, embeds, editors), with manual override where helpful and zero dark-inside-light bleed or hardcoded black/white tokens.
3. **Zero horizontal overflow or clipping** at mobile (`390 px`, no pinch-zoom-out), narrow desktop (`768–1100 px`, min window), and wide (`1440 px`); use `min-width: 0`, clean grid stacking, and viewport-clamped popovers.
4. **No "agent-isms."** Never ship protocol internals (`credits`, hex bitmasks, raw IDs, `[object Object]`, `"in the last 100"`), AI-sounding em-dash marketing prose, or verbose edge-case caveats.
5. **Never silently lose user input.** Guard unsaved form edits against accidental navigation, mid-draft redirects, or modal dismissal.
6. **Visual proof & no regressions vs. live.** Verify UI changes with sharp (`≥2x`) light + dark, desktop + mobile screenshots (`capture-visual-evidence`), compared side-by-side against live before shipping.

## Hierarchy, Color & Layout
- **Radical simplicity & progressive disclosure:** Lead with one verdict or primary CTA (filled primary, optional outlined secondary, collapsed `Other ways` / `Advanced` for raw keys, recovery phrases, CLI fallbacks, proofs, and footnotes — never equal-weight card walls or prose essays). On data pages, lead with a 5-second visual summary (verdict chip + progress/stacked/pie/log charts) over raw tables or walls of text.
- **Dark-mode craft & restrained warning colors:** Avoid pitch-black canvases and flat muddy dark grey where page, card, and sunken tracks collapse together — use stepped surface elevation with crisp border and icon/control contrast (`≥3:1`). Reserve red for real errors and destructive confirmations, not neutral categories, fake-error warnings, or per-row `Remove` button spam.
- **Spacing, alignment & typography:** Use one consistent spacing, radius, and title scale across sections and sheets (zero 0 px collisions or double-stacked margins); uniform sibling input sizes; symmetric dropdown chevron padding; single-line action/footer rows; balanced grids without blank holes; centered comfortable max-widths on wide/iPad/macOS screens; legible `≥13–14 px` labels with clear section separation.
- **Long IDs & copyability:** Single-line middle truncation (`184696c2…f7e8be4`) + tooltip + full copy (except send-confirm recipient and own receive addresses, which stay full); never trap copyable fields inside chunked HTML blobs.

## Flows, Modals & Feedback
- **Unify split backend flows & cut redundant chrome:** Combine provider/source seams behind one user intent (unified catalog, `"Pay to"` contacts + addresses + URIs, `"Sending from"` pool selector, one smart QR scanner). Merge duplicate header switchers and repeated buttons; avoid redundant clicks or manual dismissal of intermediate `"Sent"` modals in multi-step flows; use one-question-per-step wizards (`Step N of M`, sticky footer) for complex setup.
- **Obvious next steps, no dead ends:** Turn recoverable shortfalls into inline prefilled top-up/move steps or pre-check prerequisites early; give disabled controls readable contrast and explain *why*; auto-resolve uncertain background state instead of nagging users to click `"Check again"`; skip forced optional setup wizards. Prefer infinite scroll (with URL state) over `"Next"` / `"Load more"`, make interactive-looking pills/rows drill down or filter, and cache Back navigation.
- **Modals & sheets:** Elevate dark-mode sheets clearly above the parent canvas (never black-on-black); self-size compact bottom sheets without double-wrapping; keep padding and full-width CTAs consistent across every modal sub-view; never trap toasts behind modals or cover confirm sheets with alerts.
- **Live progress, scoped state & honest numbers:** Show real multi-stage step ticks and smooth async progress instead of static-then-`"Done"`, advancing as soon as authoritative local state confirms receipt. Close broadcasts calmly (`"Sent"` toast + subtle Activity marker) instead of lecturing pending modals. Scope banners/alerts to item/wallet ID; show concrete human errors instead of raw SDK strings or catch-alls; only show warnings when checks confirm they apply (never `"Unverified"` while pending). Never mislabel failed fetches as empty states, mismatch displayed balance vs. `Max`, silently truncate small balances (`0.0099` → `0.00`), show contradictory counts/impossible dates, or claim `"Synced"` while a tab blocks. Use human units (`DASH`, not `credits`) and display names, hiding mainnet recovery-phrase entry under `Advanced` at login only.

## Input, Performance & Assets
- **Input ergonomics:** Support standard keyboard flows (`⌘↵`/`Ctrl+↵` save, `Enter` dismiss on finished non-spend result sheets, hardware keyboard on numeric/PIN screens) and drag-and-drop on upload/import/send targets.
- **Progressive, non-blocking UX:** Keep heavy work off the UI thread, render sections progressively with content-sized skeletons, avoid cold-load request storms, and put timeouts/retries on remote reads.
- **Asset fidelity:** Ship crisp SVGs or `@3x` assets sized to their container (never upscaled blurry icons), minimal high-contrast favicons, and proven component/QR libraries over hand-rolled encoders.
