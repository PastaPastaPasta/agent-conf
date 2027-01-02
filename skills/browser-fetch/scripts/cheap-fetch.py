#!/usr/bin/env python3
"""Cheap fetch paths for the browser-fetch skill.

Usage: cheap-fetch.py URL --want "..." --outdir DIR

Tries, in order: direct GET, DOI resolution via Crossref, arXiv PDF,
and an archive.org Wayback copy. Writes DIR/result.json.

Exit codes: 0 ok (file saved), 2 challenge/block seen (browser path),
1 hard failure. A URL that succeeded within 10 minutes is served from
~/.local/state/browser-fetch/cache/ without re-fetching.
"""
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

UA = "browser-fetch/1.0 (headed-browser fetch worker; PastaPastaPasta/agent-conf)"
STATE = os.path.expanduser("~/.local/state/browser-fetch")
CACHE_TTL = 600


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def slug(url):
    return re.sub(r"[^a-zA-Z0-9]+", "-", urllib.parse.urlparse(url).netloc + "-" +
                  urllib.parse.urlparse(url).path.strip("/"))[:80].strip("-") or "page"


def ext_for(content_type, url):
    if "pdf" in content_type:
        return "pdf"
    if "json" in content_type:
        return "json"
    if "html" in content_type:
        return "html"
    path = urllib.parse.urlparse(url).path
    m = re.search(r"\.([a-z0-9]{2,5})$", path, re.I)
    return m.group(1).lower() if m else "bin"


CHALLENGE = re.compile(
    r"recaptcha|hcaptcha|turnstile|verify you are human|complete the security check|"
    r"one more step|just a moment|are you a robot|prove you are human|bot.?detect|"
    r"access denied|request blocked|temporarily unavailable", re.I)
HARD = re.compile(r"sign in to continue|log in to continue|subscription required|"
                  r"paywall|403 forbidden", re.I)


def get(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.geturl(), resp.headers.get_content_type() or "", resp.read()


def main(argv):
    if len(argv) < 2 or not argv[1].startswith(("http://", "https://")):
        print(__doc__, file=sys.stderr)
        return 1
    url = argv[1]
    want, outdir = "", os.getcwd()
    i = 2
    while i < len(argv):
        if argv[i] == "--want" and i + 1 < len(argv):
            want, i = argv[i + 1], i + 2
        elif argv[i] == "--outdir" and i + 1 < len(argv):
            outdir, i = argv[i + 1], i + 2
        else:
            i += 1
    os.makedirs(outdir, exist_ok=True)
    log = []
    def note(step, detail=""):
        line = f"{now()} {step}" + (f" {detail}" if detail else "")
        log.append(line)
        print(line)
    result = {"status": "failed", "url": url, "final_url": None,
              "files": [], "screenshot": None, "log": log}
    def finish(status, code, final_url=None):
        result["status"] = status
        result["final_url"] = final_url
        with open(os.path.join(outdir, "result.json"), "w") as f:
            json.dump(result, f, indent=1)
        return code

    # Cache: same URL succeeded <10 min ago -> return cached file.
    key = hashlib.sha256(url.encode()).hexdigest()
    cache_path = os.path.join(STATE, "cache", key + ".json")
    if os.path.exists(cache_path) and time.time() - os.path.getmtime(cache_path) < CACHE_TTL:
        try:
            cached = json.load(open(cache_path))
            if cached.get("status") == "ok" and cached.get("files"):
                note("cache", f"hit, {cached['files'][0]}")
                result.update(cached)
                result["log"] = log
                return finish("ok", 0, cached.get("final_url"))
        except (OSError, ValueError, KeyError):
            pass

    if recently_attempted(url):
        note("rate-limit", "host attempted <60 s ago, retry later")
        return finish("failed", 1)
    record(url, "run")

    def save(data, final_url, content_type):
        path = os.path.join(outdir, f"{slug(final_url)}.{ext_for(content_type, final_url)}")
        with open(path, "wb") as f:
            f.write(data)
        result["files"] = [os.path.abspath(path)]
        code = finish("ok", 0, final_url)
        os.makedirs(os.path.join(STATE, "cache"), exist_ok=True)
        with open(os.path.join(STATE, "cache", key + ".json"), "w") as f:
            json.dump(result, f, indent=1)
        return code

    def looks_challenge(status, body, content_type):
        if status in (401, 403, 429, 503) and "text" in content_type:
            return True
        return bool(CHALLENGE.search(body[:60000].decode("utf-8", "ignore"))) and len(body) < 200000

    def try_get(label, u):
        try:
            status, final_url, ctype, body = get(u)
        except urllib.error.HTTPError as e:
            note(label, f"HTTP {e.code}")
            return ("challenge", e.code) if e.code in (401, 403, 429, 503) else ("failed", e.code)
        except Exception as e:  # noqa: BLE001 - log and move to next path
            note(label, f"{type(e).__name__}: {e}")
            return ("failed", None)
        note(label, f"HTTP {status} {ctype} {len(body)} bytes")
        if looks_challenge(status, body, ctype):
            return ("challenge", status)
        if HARD.search(body[:20000].decode("utf-8", "ignore")) and "text" in ctype:
            note(label, "hard stop marker (login/paywall)")
            return ("hard", status)
        return save(body, final_url, ctype)

    outcome = try_get("direct", url)
    if isinstance(outcome, int):
        record(url, "ok")
        return outcome
    if outcome[0] == "hard":
        return finish("blocked", 1)

    # DOI -> Crossref publisher URL / PDF link.
    m = re.search(r"doi\.org/(10\.\S+)", url)
    if m and outcome[0] != "challenge":
        doi = m.group(1).rstrip(").,;")
        try:
            _, _, _, body = get(f"https://api.crossref.org/works/{urllib.parse.quote(doi)}")
            meta = json.loads(body)["message"]
            pdf = next((l["URL"] for l in meta.get("link", []) if l.get("content-type") == "application/pdf"), None)
            cand = pdf or meta.get("URL")
            if cand:
                note("doi", f"{doi} -> {cand}")
                r = try_get("doi", cand)
                if isinstance(r, int):
                    record(url, "ok")
                    return r
        except Exception as e:  # noqa: BLE001
            note("doi", f"{type(e).__name__}: {e}")

    # arXiv abstract -> PDF.
    m = re.search(r"arxiv\.org/(?:abs|pdf)/([^\s?#]+)", url)
    if m:
        pdf_url = f"https://arxiv.org/pdf/{m.group(1)}.pdf"
        if pdf_url != url:
            note("arxiv", pdf_url)
            r = try_get("arxiv", pdf_url)
            if isinstance(r, int):
                record(url, "ok")
                return r

    # archive.org Wayback copy (raw content).
    try:
        _, _, _, body = get("https://archive.org/wayback/available?url=" +
                            urllib.parse.quote(url, safe=""))
        snap = json.loads(body).get("archived_snapshots", {}).get("closest", {})
        if snap.get("available"):
            raw = f"https://web.archive.org/web/{snap['timestamp']}id_/{snap['url']}"
            note("wayback", raw)
            r = try_get("wayback", raw)
            if isinstance(r, int):
                record(url, "ok")
                return r
        else:
            note("wayback", "no snapshot")
    except Exception as e:  # noqa: BLE001
        note("wayback", f"{type(e).__name__}: {e}")

    # Only statuses try_get classifies as a challenge (401/403/429/503) route
    # to the browser path; a 404 or other error is a plain failure.
    if outcome[0] == "challenge" or any(f"HTTP {c} " in l or l.endswith(f"HTTP {c}")
                                        for c in (401, 403, 429, 503) for l in log):
        note("result", "challenge or block seen, browser path needed")
        return finish("failed", 2)
    note("result", "all cheap paths failed")
    return finish("failed", 1)


def record(url, outcome):
    os.makedirs(STATE, exist_ok=True)
    with open(os.path.join(STATE, "attempts.log"), "a") as f:
        f.write(f"{now()} {outcome} {url}\n")


def recently_attempted(url):
    """True if this host was attempted less than 60 s ago (one fetch per request)."""
    path = os.path.join(STATE, "attempts.log")
    if not os.path.exists(path):
        return False
    host = urllib.parse.urlparse(url).netloc
    try:
        for line in reversed(open(path).read().splitlines()[-50:]):
            parts = line.split()
            if len(parts) >= 3 and urllib.parse.urlparse(parts[-1]).netloc == host:
                return (time.time() - datetime.fromisoformat(parts[0]).timestamp()) < 60
    except (OSError, ValueError):
        pass
    return False


if __name__ == "__main__":
    sys.exit(main(sys.argv))
