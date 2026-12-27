#!/usr/bin/env python3
"""Clear the dashpay CI runner queue for one critical PR, run or workflow.

  plan     show what would be cancelled; changes nothing
  clear    one pass: cancel queued runs in the critical CI's way, comment on their PRs
  hold     repeat clear until the critical CI has finished
  restore  rerun what was cancelled and say so on the PRs
  list     show incidents recorded on this machine
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

ORG = "dashpay"
STATUS = "https://status.testnet.networks.dash.org"
STATE = Path(os.environ.get("CRITICAL_CI_STATE", "~/.local/state/critical-ci")).expanduser()
PR_EVENTS = {"pull_request", "pull_request_target"}
BRANCH_EVENTS = {"push", "schedule", "workflow_dispatch"}
HOSTED = re.compile(r"^(ubuntu|windows|macos)-", re.I)
TAG = re.compile(r"^v?\d+\.\d+\.\d+")
SHIPS = re.compile(r"release|deploy|publish", re.I)
FORCE_AFTER = 120


class ApiError(Exception):
    pass


def gh(path, method="GET", body=None):
    cmd = ["gh", "api", "-X", method, path]
    if body is not None:
        cmd += ["--input", "-"]
    try:
        r = subprocess.run(cmd, input=None if body is None else json.dumps(body),
                           capture_output=True, text=True, timeout=60)
    except subprocess.TimeoutExpired:
        raise ApiError(f"{method} {path}: timed out")
    if r.returncode:
        raise ApiError(f"{method} {path}: {(r.stderr or r.stdout).strip()[:300]}")
    try:
        return json.loads(r.stdout) if r.stdout.strip() else {}
    except ValueError:
        raise ApiError(f"{method} {path}: reply was not JSON")


def pages(path, key=None):
    out, page = [], 1
    while True:
        data = gh(f"{path}{'&' if '?' in path else '?'}per_page=100&page={page}")
        items = data[key] if key else data
        out += items
        if len(items) < 100:
            return out
        page += 1


def status_api(path):
    req = urllib.request.Request(STATUS + path, headers={"User-Agent": "curl/8"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def pmap(fn, items):
    with ThreadPoolExecutor(8) as pool:
        return list(pool.map(fn, items))


def now():
    return datetime.now(timezone.utc)


def labelset(labels):
    return frozenset(x.lower() for x in labels)


def hosted_pool(labels):
    if len(labels) != 1 or not HOSTED.match(next(iter(labels))):
        return None
    return "macos" if next(iter(labels)).startswith("macos") else "hosted"


def competes(a, b, pools):
    """True if one runner could take a job wanting labels a and a job wanting b."""
    if not a or not b:
        return False
    ha, hb = hosted_pool(a), hosted_pool(b)
    if ha or hb:
        return ha == hb
    return a <= b or b <= a or any(a | b <= p for p in pools)


def run_jobs(repo, run_id):
    return pages(f"/repos/{repo}/actions/runs/{run_id}/jobs?filter=latest", "jobs")


# ---------------------------------------------------------------- critical CI

def parse_target(url, ref=None):
    m = re.match(r"https://github\.com/([^/]+/[^/]+)/(pull|actions/runs|actions/workflows)/([^/?#]+)", url)
    if not m or m[1].split("/")[0].lower() != ORG:
        sys.exit(f"--critical must be a {ORG} PR, actions/runs or actions/workflows URL: {url}")
    kind = {"pull": "pr", "actions/runs": "run", "actions/workflows": "workflow"}[m[2]]
    slug = re.sub(r"[^A-Za-z0-9.]+", "-", f"{m[1]}-{kind}-{m[3]}" + (f"-{ref}" if ref else ""))
    return {"url": url, "repo": m[1], "kind": kind, "id": m[3], "ref": ref, "slug": slug}


def critical_runs(t):
    repo = t["repo"]
    if t["kind"] == "run":
        return [gh(f"/repos/{repo}/actions/runs/{t['id']}")]
    if t["kind"] == "pr":
        sha = gh(f"/repos/{repo}/pulls/{t['id']}")["head"]["sha"]
        return pages(f"/repos/{repo}/actions/runs?head_sha={sha}", "workflow_runs")
    branch = f"&branch={quote(t['ref'])}" if t["ref"] else ""
    recent = gh(f"/repos/{repo}/actions/workflows/{t['id']}/runs?per_page=30{branch}")["workflow_runs"]
    return [r for r in recent if r["status"] != "completed"] or recent[:1]


@lru_cache(None)
def past_needs(repo, workflow_id, event):
    """(job name, labels) from recent successful runs: the stages a live run has not created yet."""
    past = gh(f"/repos/{repo}/actions/workflows/{workflow_id}/runs"
              f"?status=success&event={event}&per_page=3")["workflow_runs"]
    return {(j["name"], labelset(j["labels"])) for jobs in pmap(lambda r: run_jobs(repo, r["id"]), past)
            for j in jobs if j["conclusion"] != "skipped"}


def critical_need(t, runs, extra):
    """Labels the critical CI still needs, and its jobs already waiting for a runner."""
    repo = t["repo"]
    live = [r for r in runs if r["status"] != "completed"]
    need, waiting = {labelset(x.split(",")) for x in extra}, []
    for run, jobs in zip(live, pmap(lambda r: run_jobs(repo, r["id"]), live)):
        seen = set()
        for j in jobs:
            seen.add(j["name"])
            if j["status"] == "completed":
                continue
            need.add(labelset(j["labels"]))
            if j["status"] == "queued":
                waiting.append({"labels": labelset(j["labels"]), "since": j["created_at"], "name": j["name"]})
        need |= {labels for name, labels in past_needs(repo, run["workflow_id"], run["event"]) if name not in seen}
    need.discard(frozenset())
    return need, waiting


# ---------------------------------------------------------------- queue

def scan_repo(repo):
    """Run IDs with unfinished work, straight from GitHub. Old ones are GitHub's own zombies."""
    cutoff = (now() - timedelta(days=3)).isoformat()
    runs = []
    for status in ("queued", "in_progress"):
        runs += gh(f"/repos/{repo}/actions/runs?status={status}&per_page=100")["workflow_runs"]
    return [(repo, r["id"]) for r in runs if r["created_at"] > cutoff]


@lru_cache(None)
def recent_repos(private_only):
    kind = "private" if private_only else "all"
    cutoff = (now() - timedelta(days=30)).isoformat()
    return [r["full_name"] for r in pages(f"/orgs/{ORG}/repos?type={kind}")
            if not r["archived"] and r["pushed_at"] > cutoff]


@lru_cache(None)
def run_of(repo, job_id):
    return gh(f"/repos/{repo}/actions/jobs/{job_id}")["run_id"]


def queued_runs(need):
    """(repo, run id) pairs with a job queued for a runner the critical CI needs, and runner pools."""
    try:
        queue, ci = status_api("/api/ci/queue"), status_api("/api/ci")
        pools = [labelset(p["labels"]) for p in ci["pools"]]
        jobs = [j for j in queue["waiting"] if not j.get("stale")
                and any(competes(labelset(j["labels"]), n, pools) for n in need)]
    except Exception as e:
        print(f"warning: status page unavailable ({e}); scanning every active repo on GitHub")
        return {x for found in pmap(scan_repo, recent_repos(False)) for x in found}, []

    def locate(job):
        try:
            return job["repo"], run_of(job["repo"], job["id"])
        except ApiError as e:
            print(f"warning: {e}")

    found = {x for x in pmap(locate, jobs) if x}
    if not queue.get("public"):
        return found, pools
    # The public view leaves out private repos, which use the same runners.
    return found | {x for part in pmap(scan_repo, recent_repos(True)) for x in part}, pools


def find_pr(run):
    head = run.get("head_repository") or {}
    if not head:
        return None
    repo, owner = run["repository"]["full_name"], head["owner"]["login"]
    prs = gh(f"/repos/{repo}/pulls?state=all&head={quote(owner + ':' + run['head_branch'])}&per_page=20")
    prs.sort(key=lambda p: (p["head"]["sha"] != run["head_sha"], p["state"] != "open"))
    return {"number": prs[0]["number"], "open": prs[0]["state"] == "open"} if prs else None


def classify(repo, run_id, need, waiting, pools):
    run = gh(f"/repos/{repo}/actions/runs/{run_id}")
    jobs = run_jobs(repo, run_id)
    item = {"repo": repo, "id": run_id, "name": run["name"], "url": run["html_url"],
            "event": run["event"], "branch": run["head_branch"], "sha": run["head_sha"],
            "workflow_id": run["workflow_id"], "attempt": run["run_attempt"],
            "created_at": run["created_at"], "pr": None}
    queued = [(labelset(j["labels"]), j["created_at"]) for j in jobs if j["status"] == "queued"]
    blocking = [(l, at) for l, at in queued if any(competes(l, n, pools) for n in need)]
    if run["status"] == "completed" or not blocking:
        return None
    if any(j["status"] == "in_progress" for j in jobs):
        return {**item, "action": "keep", "why": "has a running job; GitHub can only cancel whole runs"}
    if run["event"] in PR_EVENTS:
        return {**item, "pr": find_pr(run), "action": "cancel", "why": "queued PR run"}
    if run["event"] not in BRANCH_EVENTS:
        return {**item, "action": "keep", "why": f"{run['event']} run"}
    if TAG.match(run["head_branch"] or "") or SHIPS.search(f"{run['path']} {run['name']}"):
        return {**item, "action": "keep", "why": "tag, release or deploy run; ask the user"}
    ahead = any(competes(l, w["labels"], pools) and at < w["since"] for l, at in blocking for w in waiting)
    if ahead:
        return {**item, "action": "cancel", "why": "branch run queued ahead of a waiting critical job"}
    return {**item, "action": "keep", "why": "branch run, not ahead of a waiting critical job"}


# ---------------------------------------------------------------- ledger

def ledger_path(slug):
    return STATE / f"{slug}.json"


def load(slug):
    p = ledger_path(slug)
    return json.loads(p.read_text()) if p.exists() else None


def save(led):
    STATE.mkdir(parents=True, exist_ok=True)
    tmp = ledger_path(led["slug"]).with_suffix(".tmp")
    tmp.write_text(json.dumps(led, indent=1))
    tmp.replace(ledger_path(led["slug"]))


def all_ledgers():
    return [json.loads(p.read_text()) for p in sorted(STATE.glob("*.json"))]


def protected_runs(slug, runs, repo):
    keep = {(repo, r["id"]) for r in runs}
    for led in all_ledgers():
        if led["slug"] != slug and not led["done"]:
            keep |= {(led["repo"], i) for i in led["critical_runs"]}
    return keep


# ---------------------------------------------------------------- commands

def survey(t, extra):
    runs = critical_runs(t)
    need, waiting = critical_need(t, runs, extra)
    print(f"critical: {t['url']}")
    for r in runs:
        if r["status"] != "completed":
            print(f"  {r['status']:<12} {r['name']}  {r['html_url']}")
    print("needs: " + ("; ".join(sorted(",".join(sorted(n)) for n in need)) or
                       "nothing known (no unfinished runs; pass --labels if it has not started)"))
    print(f"critical jobs waiting for a runner: {len(waiting)}")
    if not need:
        return runs, []
    found, pools = queued_runs(need)
    found -= protected_runs(t["slug"], runs, t["repo"])

    def one(x):
        try:
            return classify(*x, need, waiting, pools)
        except ApiError as e:
            print(f"warning: {e}")

    items = [i for i in pmap(one, sorted(found)) if i]
    if t["kind"] == "pr":
        items = [i for i in items if not (i["repo"] == t["repo"] and i["pr"]
                                          and str(i["pr"]["number"]) == t["id"])]
    items.sort(key=lambda i: (i["action"], i["repo"], i["created_at"]))
    for i in items:
        pr = f"#{i['pr']['number']}" if i["pr"] else i["branch"]
        print(f"  {i['action']:<6} {i['repo']} {pr} {i['name']}: {i['why']}  {i['url']}")
    return runs, items


def footer(a):
    return f"\n\n---\n🤖 Posted autonomously by {a.harness} ({a.model}) on behalf of pasta."


def post(led, repo, number, body):
    url = gh(f"/repos/{repo}/issues/{number}/comments", "POST", {"body": body})["html_url"]
    time.sleep(1)
    return url


def run_links(entries):
    return ", ".join(f"[{e['name']}]({e['url']})" for e in entries)


def by_pr(entries):
    out = {}
    for e in entries:
        if e["pr"] and e["confirmed"]:
            out.setdefault((e["repo"], e["pr"]["number"]), []).append(e)
    return out


def cancel(led, item):
    key = f"{item['repo']}/{item['id']}"
    old = led["runs"].get(key)
    again = old and old["attempt"] == item["attempt"] and old["confirmed"]
    if again and time.time() - old["cancelled_at"] < FORCE_AFTER:
        return
    if any(j["status"] == "in_progress" for j in run_jobs(item["repo"], item["id"])):
        print(f"  skipped {item['url']}: a job just started")
        return
    if not again:
        led["runs"][key] = {**item, "cancelled_at": time.time(), "confirmed": False, "restored": None}
        save(led)
    verb = "force-cancel" if again else "cancel"
    try:
        gh(f"/repos/{item['repo']}/actions/runs/{item['id']}/{verb}", "POST")
        led["runs"][key]["confirmed"] = True
        save(led)
        print(f"  {verb} sent: {item['url']}")
    except ApiError as e:
        print(f"  FAILED {e}")


def confirm(led):
    """A cancel request that failed on our side may still have reached GitHub."""
    for e in led["runs"].values():
        if not e["confirmed"] and not e["restored"]:
            run = gh(f"/repos/{e['repo']}/actions/runs/{e['id']}")
            e["confirmed"] = run["run_attempt"] == e["attempt"] and run["conclusion"] == "cancelled"
    save(led)


def comment_paused(led, a):
    for (repo, number), entries in by_pr(led["runs"].values()).items():
        key = f"{repo}#{number}"
        if key in led["comments"]:
            continue
        body = (f"**CI paused here: critical CI has priority**\n\n"
                f"Queued CI on this PR was cancelled to free runners for {led['what']} ({led['url']}). "
                f"Runs with a job in progress were left alone.\n\n"
                f"- **Until:** {led['until']}\n"
                f"- **Cancelled:** {run_links(entries)}\n\n"
                f"Agents: please start no more CI here (no pushes, reruns or CI-triggering comments) until then; "
                f"new queued runs may be cancelled too. The cancelled runs will be rerun afterwards, "
                f"with a note on this PR.") + footer(a)
        try:
            led["comments"][key] = post(led, repo, number, body)
            print(f"  commented: {led['comments'][key]}")
        except ApiError as e:
            print(f"  FAILED comment, will retry on the next pass: {e}")
        save(led)


def clear_once(t, a):
    runs, items = survey(t, a.labels)
    led = load(t["slug"])
    if not led or led["done"]:
        led = {**t, "runs": {}, "comments": {}, "done": False}
    led.update(what=a.what, until=a.until, critical_runs=[r["id"] for r in runs])
    save(led)
    for item in items:
        if item["action"] == "cancel":
            cancel(led, item)
    confirm(led)
    comment_paused(led, a)
    return runs


def cmd_plan(a):
    survey(parse_target(a.critical, a.ref), a.labels)


def cmd_clear(a):
    clear_once(parse_target(a.critical, a.ref), a)


def cmd_hold(a):
    t = parse_target(a.critical, a.ref)
    end = time.time() + a.minutes * 60
    while True:
        print(f"--- {now():%H:%M:%SZ}")
        try:
            runs = clear_once(t, a)
            if runs and all(r["status"] == "completed" for r in runs):
                print("critical CI finished: " + ", ".join(f"{r['name']}={r['conclusion']}" for r in runs))
                return
        except (ApiError, OSError) as e:
            print(f"warning: pass failed, retrying: {e}")
        sys.stdout.flush()
        if time.time() + a.every * 60 > end:
            print("time is up and the critical CI is still going: run hold again")
            sys.exit(3)
        time.sleep(a.every * 60)


def restore_one(e):
    repo, run = e["repo"], gh(f"/repos/{e['repo']}/actions/runs/{e['id']}")
    if run["run_attempt"] != e["attempt"]:
        return "skipped: already rerun"
    if run["status"] != "completed":
        return None if e["confirmed"] else "skipped: was never cancelled"
    if run["conclusion"] != "cancelled":
        return f"skipped: finished as {run['conclusion']}"
    if e["pr"]:
        pr = gh(f"/repos/{repo}/pulls/{e['pr']['number']}")
        if pr["state"] != "open":
            return "skipped: PR closed"
        if pr["head"]["sha"] != e["sha"]:
            return "skipped: PR has newer commits"
    # Rerunning an old run could cancel a newer one in the same concurrency group.
    newer = gh(f"/repos/{repo}/actions/workflows/{e['workflow_id']}/runs"
               f"?branch={quote(e['branch'])}&event={e['event']}&per_page=20")["workflow_runs"]
    fork = (run["head_repository"] or {}).get("id")
    if any(r["created_at"] > e["created_at"] and (r["head_repository"] or {}).get("id") == fork for r in newer):
        return "skipped: a newer run of this workflow exists"
    base = f"/repos/{repo}/actions/runs/{e['id']}"
    try:
        gh(f"{base}/rerun-failed-jobs", "POST")
    except ApiError:
        gh(f"{base}/rerun", "POST")
    return "rerun"


def cmd_restore(a):
    slug = parse_target(a.critical, a.ref)["slug"]
    led = load(slug)
    if not led:
        sys.exit(f"no incident {slug} on this machine; see `list`, or rerun from the run links in the PR comments")
    confirm(led)
    failed = False
    for e in led["runs"].values():
        if e["restored"]:
            continue
        try:
            e["restored"] = restore_one(e)
        except ApiError as err:
            print(f"  FAILED {err}")
        save(led)
        failed |= not e["restored"]
        print(f"  {e['restored'] or 'NOT RESTORED, run restore again'}: {e['url']}")
    for (repo, number), entries in by_pr(led["runs"].values()).items():
        key = f"{repo}#{number}"
        if any(not e["restored"] for e in entries) or key in led.setdefault("restore_comments", {}):
            continue
        rerun = [e for e in entries if e["restored"] == "rerun"]
        other = [e for e in entries if e["restored"] != "rerun"]
        lines = [f"**CI is open again:** {led['what']} ({led['url']}) no longer needs the runners.", ""]
        if rerun:
            lines.append(f"- **Rerun:** {run_links(rerun)}")
        lines += [f"- **Not rerun:** {run_links([e])} ({e['restored'].removeprefix('skipped: ')})" for e in other]
        try:
            led["restore_comments"][key] = post(led, repo, number, "\n".join(lines) + footer(a))
            print(f"  commented: {led['restore_comments'][key]}")
        except ApiError as err:
            failed = True
            print(f"  FAILED comment: {err}")
        save(led)
    led["done"] = not failed
    save(led)
    if failed:
        sys.exit("some steps failed; run restore again")


def cmd_list(_):
    for led in all_ledgers():
        left = sum(not e["restored"] for e in led["runs"].values())
        print(f"{'done' if led['done'] else 'OPEN'} {led['url']}{' ref ' + led['ref'] if led['ref'] else ''}: "
              f"{len(led['runs'])} runs cancelled, {left} to restore; until: {led['until']}")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("plan", "clear", "hold", "restore", "list"):
        s = sub.add_parser(name)
        s.set_defaults(fn=globals()[f"cmd_{name}"])
        if name == "list":
            continue
        s.add_argument("--critical", required=True, help="PR, actions/runs/ID or actions/workflows/FILE URL")
        s.add_argument("--ref", help="with a workflow URL: only runs on this branch or tag")
        if name != "restore":
            s.add_argument("--labels", action="append", default=[], metavar="L1,L2",
                           help="also clear this runs-on label set (repeatable)")
        if name != "plan":
            s.add_argument("--harness", required=True, help="for the comment footer, e.g. Claude")
            s.add_argument("--model", required=True, help="for the comment footer, your exact model ID")
        if name in ("clear", "hold"):
            s.add_argument("--what", required=True, help="what the critical CI is, for the PR comments")
            s.add_argument("--until", required=True, help="stop condition, for the PR comments")
        if name == "hold":
            s.add_argument("--every", type=float, default=3, help="minutes between passes")
            s.add_argument("--minutes", type=float, default=110, help="give up after this long (exit 3)")
    a = p.parse_args()
    try:
        a.fn(a)
    except ApiError as e:
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    main()
