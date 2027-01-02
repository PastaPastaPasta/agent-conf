---
name: paper-fetch
description: Fetch a paper, standard, or spec from a captcha-free public source — IACR ePrint, arXiv, NIST CSRC, IETF/RFC Editor, OpenAlex, Unpaywall, Semantic Scholar, Wayback, or a publisher text-mining API — given a DOI, title, arXiv id, ePrint number, or URL. Use when the source is a paper, PDF, FIPS/SP standard, RFC, or specification and a plain HTTP fetch is wanted. No browser, no captcha handling, no credentials.
---

# Paper fetch

Find and download a paper, standard, or spec from a public, captcha-free source. Try the sources below **in order**; the first one that returns a fetchable legal copy wins. Save the file and record which source and final URL produced it.

Bot-neutral throughout: one request per source, an honest user agent identifying this skill, follow redirects, and verify the result — PDF magic `%PDF` **and the expected title inside the PDF** (check the first page's text; the magic alone passes a wrong-number fetch), or the expected title in HTML/markdown. Never use credentials, never pay, never retry with a different user agent or stealth tooling.

## 1. IACR ePrint — lattice / post-quantum crypto preprints

Landing page: `https://eprint.iacr.org/{year}/{number}` · PDF: `https://eprint.iacr.org/{year}/{number}.pdf` · Short link: `https://ia.cr/{year}/{number}`

Use when the input is an ePrint number, an `eprint.iacr.org` URL, or a crypto paper with an ePrint preprint. The landing page is reliable, but the direct `.pdf` is often blocked by Cloudflare (403 challenge) — if so, do not retry: continue to step 4 (the indexes carry the same paper from repositories) and step 6 (Wayback).

## 2. arXiv — via the export API

Metadata: `https://export.arxiv.org/api/query?id_list={id}` · Title search: `https://export.arxiv.org/api/query?search_query=ti:"{title}"` · PDF: `https://arxiv.org/pdf/{id}`

Use when the input is an arXiv id (`1706.03762`, `hep-th/9901001`) or a paper likely on arXiv. Parse the Atom response for the `<link title="pdf">`, then download the PDF. Be polite: one query per paper.

## 3. Standards bodies

- **NIST CSRC (FIPS / SP):** PDF pattern `https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.{n}.pdf` (e.g. FIPS 204 ML-DSA) and `https://nvlpubs.nist.gov/nistpubs/SP/NIST.SP.800-{n}.pdf`. Use a GET — HEAD requests on nvlpubs can return 404 for a live file. Fallback: open `https://csrc.nist.gov/pubs/{fips|sp}/{n}/final` and follow its PDF link.
- **IETF / RFC Editor:** RFC plain text `https://www.rfc-editor.org/rfc/rfc{n}.txt` (PDF: `https://www.rfc-editor.org/rfc/rfc{n}.pdf`). Draft HTML: `https://datatracker.ietf.org/doc/html/{draft-name}`, draft page: `https://datatracker.ietf.org/doc/{draft-name}`.

Use when the input names a FIPS, SP, RFC, or IETF draft.

## 4. Legal open-copy indexes (DOI / title)

Query each in turn and take its open-access PDF/landing URL. If a source returns 429, move on to the next source — do not retry it immediately.

- **OpenAlex:** `https://api.openalex.org/works/https://doi.org/{doi}` · Title search: `https://api.openalex.org/works?search={title}&filter=is_oa:true`. Add `&mailto={email}` for the polite pool. Use `best_oa_location.pdf_url`.
- **Unpaywall:** `https://api.unpaywall.org/v2/{doi}?email={contact}` — the `email` parameter is required (the API returns 422 without it); use your own contact address, never a shared or invented one in shared work. Use `best_oa_location.url`.
- **Semantic Scholar:** `https://api.semanticscholar.org/graph/v1/paper/DOI:{doi}?fields=title,openAccessPdf,externalIds` · Title search: `https://api.semanticscholar.org/graph/v1/paper/search?query={title}&fields=title,openAccessPdf,externalIds`. Use `openAccessPdf.url`.

Use when the input is a DOI or a title with no preprint. Prefer a repository copy (arXiv, HAL, PMC, university IR) over the publisher's PDF when both are offered.

## 5. GitHub-hosted specs

Raw file: `https://raw.githubusercontent.com/{org}/{repo}/{branch}/{path}` (rendered page: `https://github.com/{org}/{repo}/blob/{branch}/{path}`)

Use for specs that live as Markdown in a GitHub repo — SLIPs (`satoshilabs/slips`, e.g. `slip-0027.md`), BIPs (`bitcoin/bips`), and DIPs (`dashpay/dips`). Fetch the raw file; do not scrape the rendered page.

## 6. Wayback Machine

Availability: `https://archive.org/wayback/available?url={url-encoded-original}` · Raw copy: `https://web.archive.org/web/{timestamp}id_/{original-url}`

Use as a last resort for a URL that is gone or paywalled now but was captured publicly. This is `web.archive.org` only — not archive.ph, which sits behind a verification challenge.

## 7. Publisher text-mining APIs — only if a key is configured

Never commit a key. Store one with `secret set SPRINGER_API_KEY` / `secret set ELSEVIER_API_KEY` (or export it in your shell) and read it from the environment; if the variable is unset, skip this step entirely.

- **Springer:** metadata `https://api.springer.com/meta/v2/json?q=doi:{doi}&api_key=$SPRINGER_API_KEY` · PDF `https://api.springer.com/content/pdf/{doi}?api_key=$SPRINGER_API_KEY`
- **Elsevier:** `https://api.elsevier.com/content/article/doi/{doi}?apiKey=$ELSEVIER_API_KEY&httpAccept=application/pdf`

Use last, only for publisher content the open-copy indexes did not surface.

## Stop rules

Stop and report `failed` (with what each source returned) when every source above fails, or when the only copy is a login wall or paid paywall. Do not escalate to a headed browser, a captcha-solving service, or credentialed access — this skill is deliberately captcha-free.
