"""Scenario tests for critical_ci.py against an in-memory GitHub; nothing leaves the machine.
Run: python3 -I test_critical_ci.py"""
import contextlib
import importlib.util
import io
import re
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

spec = importlib.util.spec_from_file_location("critical_ci", Path(__file__).with_name("critical_ci.py"))
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)

P, D = "dashpay/platform", "dashpay/dash"
BUILD, RUST, UBUNTU, MAC = ["dash-x64-build"], ["self-hosted", "Linux", "rust-ci"], ["ubuntu-24.04"], ["macos-26"]


def at(minutes_ago):
    return (cc.now() - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


class GitHub:
    def __init__(self):
        self.runs, self.jobs, self.prs, self.writes, self.broken, self.lost = {}, {}, {}, [], set(), set()

    def pr(self, repo, number, branch, sha):
        self.prs[repo, number] = {"number": number, "state": "open", "head": {"sha": sha, "ref": branch}}

    def run(self, id, repo, branch, jobs, event="pull_request", ago=30, sha=None, path="ci.yml", wf=1):
        self.runs[id] = {
            "id": id, "name": "Tests", "html_url": f"https://github.com/{repo}/actions/runs/{id}", "event": event,
            "head_branch": branch, "head_sha": sha or f"sha-{branch}", "workflow_id": wf, "run_attempt": 1,
            "created_at": at(ago), "path": path, "repository": {"full_name": repo}, "conclusion": None,
            "head_repository": {"id": 7, "owner": {"login": "dashpay"}},
            "status": "in_progress" if any(s == "in_progress" for _, s, _ in jobs) else "queued"}
        self.jobs[id] = [{"id": id * 100 + n, "name": name, "status": s, "labels": labels, "run_id": id,
                          "conclusion": "success" if s == "completed" else None, "created_at": at(ago)}
                         for n, (name, s, labels) in enumerate(jobs)]

    def queue(self):
        return {"public": True, "waiting": [
            {"id": j["id"], "repo": self.runs[i]["repository"]["full_name"], "labels": j["labels"], "stale": False}
            for i, jobs in self.jobs.items() for j in jobs if j["status"] == "queued"]}

    def status(self, path):
        return self.queue() if path.endswith("queue") else {
            "pools": [{"labels": ["self-hosted", "Linux", "X64", "dash-x64-build"]}]}

    def gh(self, path, method="GET", body=None):
        if method == "POST":
            if any(b in path for b in self.broken):
                raise cc.ApiError("boom")
            self.writes.append((path, body))
            lost = any(b in path for b in self.lost)
            m = re.search(r"runs/(\d+)/(cancel|force-cancel|rerun)", path)
            if m:
                run = self.runs[int(m[1])]
                if m[2] == "rerun":
                    run.update(status="queued", conclusion=None, run_attempt=run["run_attempt"] + 1)
                else:
                    run.update(status="completed", conclusion="cancelled")
                    for j in self.jobs[int(m[1])]:
                        j.update(status="completed")
            if lost:
                raise cc.ApiError("timed out")
            return {"html_url": "https://comment"}
        base, _, query = path.partition("?")
        q = dict(x.split("=", 1) for x in query.split("&") if x)
        if q.get("page", "1") != "1":
            return []
        repo = "/".join(base.split("/")[2:4])
        rest = "/".join(base.split("/")[4:])
        mine = [r for r in self.runs.values() if r["repository"]["full_name"] == repo]
        if base.startswith("/orgs/"):
            return []
        if m := re.fullmatch(r"actions/runs/(\d+)/jobs", rest):
            return {"jobs": self.jobs[int(m[1])]}
        if m := re.fullmatch(r"actions/runs/(\d+)", rest):
            return dict(self.runs[int(m[1])])
        if m := re.fullmatch(r"actions/jobs/(\d+)", rest):
            return next(j for js in self.jobs.values() for j in js if j["id"] == int(m[1]))
        if rest == "actions/runs":
            return {"workflow_runs": [r for r in mine if r["head_sha"] == q["head_sha"]]}
        if m := re.fullmatch(r"actions/workflows/([^/]+)/runs", rest):
            if q.get("status") == "success":
                return {"workflow_runs": [r for r in mine if r["conclusion"] == "success"]}
            return {"workflow_runs": [r for r in mine if q.get("branch") in (None, r["head_branch"])]}
        if m := re.fullmatch(r"pulls/(\d+)", rest):
            return self.prs[repo, int(m[1])]
        if rest == "pulls":
            return [p for (r, _), p in self.prs.items() if r == repo and q["head"].endswith("%3A" + p["head"]["ref"])]
        raise AssertionError(path)


class Tests(unittest.TestCase):
    def setUp(self):
        self.g = g = GitHub()
        for cached in (cc.past_needs, cc.recent_repos, cc.run_of):
            cached.cache_clear()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for name, value in (("gh", g.gh), ("status_api", g.status), ("STATE", Path(tmp.name))):
            p = mock.patch.object(cc, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(cc.time, "sleep")
        p.start()
        self.addCleanup(p.stop)
        g.pr(P, 1, "crit", "sha-crit")
        g.run(1, P, "crit", [("rust", "queued", RUST)], ago=20)
        g.pr(P, 2, "other", "sha-other")

    def cli(self, cmd, *extra, critical=f"https://github.com/{P}/pull/1"):
        args = ["critical_ci.py", cmd]
        if cmd != "list":
            args += ["--critical", critical]
        if cmd not in ("plan", "list"):
            args += ["--harness", "Claude", "--model", "m-1"]
        if cmd in ("clear", "hold"):
            args += ["--what", "the 5.1 release", "--until", "5.1 is tagged"]
        out = io.StringIO()
        self.code = None
        with mock.patch.object(sys, "argv", args + list(extra)), contextlib.redirect_stdout(out):
            try:
                cc.main()
            except SystemExit as e:
                self.code = e.code
        return out.getvalue()

    def cancelled(self):
        return [int(re.search(r"runs/(\d+)/", p)[1]) for p, _ in self.g.writes if "cancel" in p]

    def comments(self):
        return [(p, b["body"]) for p, b in self.g.writes if "comments" in p]

    def test_competes(self):
        s = cc.labelset
        pools = [s(["self-hosted", "Linux", "X64", "dash-x64-build"])]
        self.assertTrue(cc.competes(s(UBUNTU), s(["ubuntu-latest"]), []))
        self.assertTrue(cc.competes(s(MAC), s(["macos-latest"]), []))
        self.assertFalse(cc.competes(s(UBUNTU), s(MAC), []))
        self.assertTrue(cc.competes(s(RUST), s(RUST + ["X64"]), []))
        self.assertFalse(cc.competes(s(RUST), s(UBUNTU), []))
        self.assertTrue(cc.competes(s(BUILD), s(["self-hosted", "Linux", "X64"]), pools))
        self.assertFalse(cc.competes(s(BUILD), s(RUST), pools))

    def test_plan_changes_nothing(self):
        self.g.run(2, P, "other", [("rust", "queued", RUST)])
        self.assertIn("cancel", self.cli("plan"))
        self.assertEqual(self.g.writes, [])
        self.assertEqual(cc.all_ledgers(), [])

    def test_only_blocking_idle_runs_are_cancelled(self):
        self.g.run(2, P, "other", [("lint", "completed", UBUNTU), ("rust", "queued", RUST)])
        self.g.run(3, P, "other", [("lint", "in_progress", UBUNTU), ("rust", "queued", RUST)])
        self.g.run(4, D, "x", [("build", "queued", BUILD)])
        self.g.run(5, P, "other", [("rust", "queued", RUST)], event="issue_comment")
        out = self.cli("clear")
        self.assertEqual(self.cancelled(), [2])
        self.assertIn("has a running job", out)
        (path, body), = self.comments()
        self.assertIn("/issues/2/", path)
        for text in ("5.1 is tagged", "the 5.1 release", "/pull/1", "runs/2", "by Claude (m-1) on behalf of pasta."):
            self.assertIn(text, body)

    def test_branch_runs_only_when_ahead(self):
        self.g.run(2, P, "v5.2-dev", [("rust", "queued", RUST)], event="push", ago=40)
        self.g.run(3, P, "v5.2-dev", [("rust", "queued", RUST)], event="push", ago=5)
        self.g.run(4, P, "v5.1.0", [("rust", "queued", RUST)], event="push", ago=40)
        self.g.run(5, P, "v5.2-dev", [("rust", "queued", RUST)], event="workflow_dispatch", ago=40, path="release.yml")
        self.cli("clear")
        self.assertEqual(self.cancelled(), [2])
        self.assertEqual(self.comments(), [])

    def test_job_starting_at_the_last_moment_is_spared(self):
        self.g.run(2, P, "other", [("rust", "queued", RUST)])
        real = cc.classify

        def classify(*a):
            item = real(*a)
            self.g.jobs[2][0]["status"] = "in_progress"
            return item

        with mock.patch.object(cc, "classify", classify):
            self.assertIn("just started", self.cli("clear"))
        self.assertEqual(self.cancelled(), [])

    def test_one_comment_per_pr_and_comment_retry(self):
        self.g.run(2, P, "other", [("rust", "queued", RUST)])
        self.g.broken = {"comments"}
        self.cli("clear")
        self.assertEqual(self.comments(), [])
        self.g.broken = set()
        self.g.run(3, P, "other", [("rust", "queued", RUST)])
        self.cli("clear")
        self.cli("clear")
        self.assertEqual((self.cancelled(), len(self.comments())), ([2, 3], 1))

    def test_failed_cancel_gets_no_comment_and_nothing_to_restore(self):
        self.g.run(2, P, "other", [("rust", "queued", RUST)])
        self.g.broken = {"cancel"}
        self.assertIn("FAILED", self.cli("clear"))
        self.assertEqual(self.comments(), [])
        self.assertIn("never cancelled", self.cli("restore"))
        self.assertEqual((self.code, self.g.writes), (None, []))

    def test_cancel_whose_reply_was_lost_is_still_restored(self):
        self.g.run(2, P, "other", [("rust", "queued", RUST)])
        self.g.lost = {"cancel"}
        self.assertIn("FAILED", self.cli("clear"))
        self.assertEqual(len(self.comments()), 1)
        self.cli("restore")
        self.assertEqual(self.g.runs[2]["run_attempt"], 2)

    def test_release_is_recognised_by_name(self):
        self.g.run(2, P, "v5.2-dev", [("rust", "queued", RUST)], event="workflow_dispatch", ago=40)
        self.g.runs[2]["name"] = "Release"
        self.cli("clear")
        self.assertEqual(self.cancelled(), [])

    def test_other_open_incident_is_protected(self):
        self.g.run(2, P, "other", [("rust", "queued", RUST)])
        self.g.runs[1].update(status="completed", conclusion="success")
        self.cli("clear", critical=f"https://github.com/{P}/pull/2")
        self.g.runs[1].update(status="queued", conclusion=None)
        self.cli("clear")
        self.assertEqual(self.cancelled(), [])

    def test_future_jobs_come_from_past_runs(self):
        self.g.run(9, P, "old", [("rust", "completed", RUST), ("docker", "completed", UBUNTU)])
        self.g.runs[9].update(status="completed", conclusion="success")
        self.g.run(2, P, "other", [("docker", "queued", UBUNTU)])
        self.cli("clear")
        self.assertEqual(self.cancelled(), [2])

    def test_restore(self):
        for n, branch in ((2, "other"), (3, "moved"), (4, "closed"), (5, "again")):
            self.g.pr(P, n, branch, f"sha-{branch}")
            self.g.run(n, P, branch, [("rust", "queued", RUST)])
        self.cli("clear")
        self.assertEqual(self.cancelled(), [2, 3, 4, 5])
        self.g.prs[P, 3]["head"]["sha"] = "new"
        self.g.prs[P, 4]["state"] = "closed"
        self.g.runs[5]["run_attempt"] = 2
        self.g.writes.clear()
        out = self.cli("restore")
        self.assertIsNone(self.code)
        self.assertEqual([p for p, _ in self.g.writes if "rerun" in p],
                         [f"/repos/{P}/actions/runs/2/rerun-failed-jobs"])
        self.assertIn("PR has newer commits", out)
        self.assertIn("**Rerun:** [Tests]", dict((p.split("/")[5], b) for p, b in self.comments())["2"])
        self.assertIn("done", self.cli("list"))
        self.g.writes.clear()
        self.cli("restore")
        self.assertEqual(self.g.writes, [])

    def test_restore_skips_superseded_and_resumes_after_failure(self):
        self.g.run(2, P, "v5.2-dev", [("rust", "queued", RUST)], event="push", ago=40)
        self.g.run(3, P, "other", [("rust", "queued", RUST)])
        self.cli("clear")
        self.g.run(6, P, "v5.2-dev", [("rust", "completed", RUST)], event="push", ago=1)
        self.g.broken = {"rerun"}
        out = self.cli("restore")
        self.assertIn("newer run", out)
        self.assertIn("NOT RESTORED", out)
        self.assertTrue(self.code)
        self.g.broken = set()
        self.cli("restore")
        self.assertIsNone(self.code)
        self.assertTrue(cc.all_ledgers()[0]["done"])

    def test_hold_stops_when_critical_finishes(self):
        def finish(_):
            self.g.runs[1].update(status="completed", conclusion="success")

        with mock.patch.object(cc.time, "sleep", finish):
            self.assertIn("critical CI finished: Tests=success", self.cli("hold"))
        self.assertIsNone(self.code)
        self.g.runs[1].update(status="queued", conclusion=None)
        self.cli("hold", "--minutes", "0")
        self.assertEqual(self.code, 3)

    def test_status_page_down_falls_back_to_github(self):
        self.g.run(2, P, "other", [("rust", "queued", RUST)])
        with mock.patch.object(cc, "status_api", side_effect=OSError("down")), \
                mock.patch.object(cc, "recent_repos", lambda private: [P]), \
                mock.patch.object(cc, "scan_repo", lambda repo: [(repo, 2)]):
            self.assertIn("scanning", self.cli("clear"))
        self.assertEqual(self.cancelled(), [2])

    def test_rejects_other_orgs(self):
        self.cli("plan", critical="https://github.com/bitcoin/bitcoin/pull/1")
        self.assertIn("must be a dashpay", self.code)


unittest.main()
