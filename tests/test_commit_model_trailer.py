"""End-to-end cases for claude/scripts/commit-model-trailer.py: real commits in throwaway repos, fake harness records."""
import json, os, pathlib, re, shutil, sqlite3, subprocess, sys, tempfile

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "claude/scripts/commit-model-trailer.py"
version = tuple(map(int, re.search(r"(\d+)\.(\d+)", subprocess.check_output(["git", "--version"], text=True)).groups()))
if version < (2, 54):
    sys.exit(print("skipped: config-based hooks need git 2.54"))

ROOT = pathlib.Path(tempfile.mkdtemp())
HOME = ROOT / "home"
BASE = {"HOME": str(HOME), "PATH": os.environ["PATH"], "GIT_CONFIG_NOSYSTEM": "1", "TMPDIR": str(ROOT)}
failed = ran = 0


def git(*args, repo, env=None, **kw):
    return subprocess.run(["git", "-C", str(repo), *args], env={**BASE, **(env or {})}, capture_output=True, text=True, **kw)


def repo(name, remote="https://github.com/dashpay/platform.git"):
    path = ROOT / name
    path.mkdir()
    git("init", "-q", "-b", "main", repo=path)
    if remote:
        git("remote", "add", "origin", remote, repo=path)
    return path


def commit(path, msg, env=None, *args, content=None):
    f = path / f"f{abs(hash(msg)) % 10**8}"
    f.write_text(content or msg)
    git("add", f.name, repo=path)
    p = git("commit", "-q", "-m", msg, *args, repo=path, env=env)
    return p, message(path)


def message(path, rev="HEAD"):
    return git("log", "-1", "--format=%B", rev, repo=path).stdout.strip()


def check(name, got, want):
    global failed, ran
    ran += 1
    if got != want:
        failed += 1
        print(f"FAIL {name}\n  want {want!r}\n  got  {got!r}")


def sqlite(path, *statements):
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    for sql, args in statements:
        con.execute(sql, args)
    con.commit()
    con.close()


HOME.mkdir()
(HOME / ".gitconfig").write_text(f"""[user]
	name = pasta
	email = pasta@example.org
[hook "model-trailer"]
	event = prepare-commit-msg
	command = "{SCRIPT} \\"$@\\" || :"
""")

rollout = HOME / ".codex/sessions/2026/12/29/rollout-2026-12-29T00-00-00-codex-1.jsonl"
rollout.parent.mkdir(parents=True)
rollout.write_text("\n".join(json.dumps(x) for x in [
    {"timestamp": "t", "type": "turn_context", "payload": {"model": "gpt-6.1-sol", "effort": "low"}},
    {"timestamp": "t", "type": "turn_context", "payload": {"model": "gpt-6.3-astra", "effort": "high"}},
    {"timestamp": "t", "type": "event_msg", "payload": {"text": '"type":"turn_context"'}}]) + "\n")
transcript = HOME / ".claude/projects/p/claude-1.jsonl"
transcript.parent.mkdir(parents=True)
transcript.write_text('{"message":{"model":"claude-opus-5-6"}}\n{"message":{"model":"<synthetic>"}}\n')
sqlite(HOME / ".local/share/opencode/opencode.db",
       ("create table session_v2 (id text, model text)", ()),
       ("insert into session_v2 values (?, ?)",
        ("oc-1", json.dumps({"id": "qwen4-35b-a3b", "providerID": "strix", "variant": "high"}))),
       ("insert into session_v2 values (?, ?)",
        ("oc-2", json.dumps({"id": "glm-5.4", "providerID": "zai", "variant": "default"}))))


def run_row(thread, ordinal, status, provider, model, options):
    return ("insert into orchestration_v2_projection_runs values (?, ?, ?, ?, ?)",
            (thread, ordinal, status, provider, json.dumps({"modelSelection": {
                "model": model, "options": [{"id": k, "value": v} for k, v in options.items()]}})))


sqlite(HOME / ".t3/userdata/statev2.sqlite",
       ("create table orchestration_v2_projection_runs (thread_id, ordinal, status, provider, payload_json)", ()),
       run_row("t-muse", 1, "running", "muse", "muse-wonder-full-1.0", {"reasoningEffort": "high"}),
       run_row("t-gem", 1, "completed", "antigravity", "gemini-4-carbon", {"thought_level": "low"}),
       run_row("t-gem", 2, "running", "antigravity", "gemini-4-neon", {"thought_level": "high"}),
       run_row("t-gem", 3, "queued", "antigravity", "gemini-4-carbon", {"thought_level": "low"}),
       run_row("t-gem-baked", 1, "running", "antigravity", "gemini-4-neon-high", {}),
       run_row("t-claude", 1, "running", "claudeAgent", "claude-opus-5-6", {"effort": "high"}))

CODEX = {"CODEX_THREAD_ID": "codex-1"}
CLAUDE = {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "claude-1", "CLAUDE_EFFORT": "high"}
MUSE = {"MUSE_THREAD_ID": "m", "T3CODE_THREAD_ID": "t-muse"}
GPT = "Co-Authored-By: GPT-6.3-Astra (high) <noreply@openai.com>"
OPUS = "Co-Authored-By: Claude Opus 5.6 (high) <noreply@anthropic.com>"
NO_PS = ROOT / "no-ps"
NO_PS.mkdir()
(NO_PS / "ps").write_text("#!/bin/sh\nexit 1\n")
(NO_PS / "ps").chmod(0o755)
r = repo("main")

for name, env, want in [
    ("person", {}, None),
    ("codex", CODEX, GPT),
    ("claude without its own trailer", CLAUDE, OPUS),
    ("opencode", {"OPENCODE_SESSION_ID": "oc-1"}, "Co-Authored-By: Qwen4 35b A3b (high) <noreply@model.invalid>"),
    ("opencode default variant", {"OPENCODE_SESSION_ID": "oc-2"}, "Co-Authored-By: GLM-5.4 <noreply@z.ai>"),
    ("muse", MUSE, "Co-Authored-By: Muse Wonder Full 1.0 (high) <noreply@meta.com>"),
    ("antigravity uses the running turn", {"ANTIGRAVITY_AGENT": "1", "T3CODE_THREAD_ID": "t-gem"},
     "Co-Authored-By: Gemini 4 Neon (high) <noreply@google.com>"),
    ("effort in the model id", {"ANTIGRAVITY_AGENT": "1", "T3CODE_THREAD_ID": "t-gem-baked"},
     "Co-Authored-By: Gemini 4 Neon (high) <noreply@google.com>"),
    ("person in T3 Code's terminal", {"T3CODE_THREAD_ID": "t-muse"}, None),
    ("muse started from a Claude thread", {"MUSE_THREAD_ID": "m", "T3CODE_THREAD_ID": "t-claude"},
     "Co-Authored-By: Muse Code <noreply@meta.com>"),
    ("codex record missing", {"CODEX_THREAD_ID": "nope"}, "Co-Authored-By: Codex <noreply@openai.com>"),
]:
    _, got = commit(r, f"feat: {name}", env)
    check(name, got, f"feat: {name}" + (f"\n\n{want}" if want else ""))

for name, env, body, want in [
    ("claude's own line gains the effort", CLAUDE, "Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>", OPUS),
    ("claude subagent on another model", CLAUDE, "Co-Authored-By: Claude Sonnet 5.6 <noreply@anthropic.com>",
     "Co-Authored-By: Claude Sonnet 5.6 (high) <noreply@anthropic.com>"),
    ("context note is dropped", CLAUDE, "Co-Authored-By: Claude Opus 5.6 (1M context) <noreply@anthropic.com>", OPUS),
    ("generic line is replaced", CODEX, "Co-authored-by: Codex <noreply@openai.com>", GPT),
    ("hand-written line gains the effort", CODEX, "Co-Authored-By: GPT-6.3-Astra <noreply@openai.com>", GPT),
    ("already right", CODEX, GPT, GPT),
    ("squashed message keeps other agents' lines", CLAUDE, "Co-Authored-By: Claude Sonnet 5.6 (low) <noreply@anthropic.com>",
     f"Co-Authored-By: Claude Sonnet 5.6 (low) <noreply@anthropic.com>\n{OPUS}"),
    ("hash lines are text", CODEX, "# Notes\n#123", f"# Notes\n#123\n\n{GPT}"),
    ("people stay", CODEX, "Co-Authored-By: Ann <ann@example.org>", f"Co-Authored-By: Ann <ann@example.org>\n{GPT}"),
    ("divider in the body", CODEX, "a\n---\nb", f"a\n---\nb\n\n{GPT}"),
]:
    _, got = commit(r, f"fix: {name}\n\n{body}", env)
    check(name, got, f"fix: {name}\n\n{want}")

commit(r, "chore: amend me", CODEX)
git("commit", "--amend", "--no-edit", repo=r, env=CODEX)
check("amend does not repeat the trailer", message(r), f"chore: amend me\n\n{GPT}")
git("commit", "--amend", "--no-edit", repo=r, env=CLAUDE)
check("second agent amending is added", message(r), f"chore: amend me\n\n{GPT}\n{OPUS}")
commit(r, "chore: theirs", {}, "--author=Bob <bob@example.org>")
git("commit", "--amend", "--no-edit", repo=r, env=CODEX)
check("amending someone else's commit", message(r), "chore: theirs")
git("commit", "--amend", "-m", "chore: reworded", repo=r, env=CODEX)
check("rewording someone else's commit", message(r), "chore: reworded")
_, got = commit(r, "#123 fix", CODEX)
check("subject starting with #", got, f"#123 fix\n\n{GPT}")
_, got = commit(r, "chore: nested", {**CODEX, **CLAUDE, "PATH": f"{NO_PS}:{BASE['PATH']}"})
check("ps refused", got, f"chore: nested\n\n{GPT}")
(ROOT / "nopy").mkdir()
for tool in ("git", "sh"):
    (ROOT / "nopy" / tool).symlink_to(shutil.which(tool))
p, got = commit(r, "chore: no python", {**CODEX, "PATH": str(ROOT / "nopy")})
check("a hook that can't start does not stop the commit", (p.returncode, got), (0, "chore: no python"))
_, got = commit(r, "chore: no verify", CODEX, "--no-verify")
check("--no-verify", got, f"chore: no verify\n\n{GPT}")

git("checkout", "-q", "-b", "side", repo=r)
commit(r, "feat: upstream one", {})
commit(r, "feat: upstream two", {})
git("checkout", "-q", "main", repo=r)
commit(r, "feat: move main", {})
git("cherry-pick", "side~1", repo=r, env=CODEX)
check("cherry-pick keeps the message", message(r), "feat: upstream one")
git("checkout", "-q", "side", repo=r)
git("rebase", "-q", "main", repo=r, env=CODEX)
check("rebase keeps the message", (message(r), message(r, "HEAD~1")), ("feat: upstream two", "feat: upstream one"))
git("checkout", "-q", "-b", "clash", "HEAD~1", repo=r)
(r / "clash").write_text("a")
git("add", "clash", repo=r)
git("commit", "-qm", "feat: clash", repo=r)
git("checkout", "-q", "side", repo=r)
(r / "clash").write_text("b")
git("add", "clash", repo=r)
git("commit", "-qm", "feat: other side", repo=r)
git("cherry-pick", "clash", repo=r, env=CODEX)
(r / "clash").write_text("c")
git("add", "clash", repo=r)
git("commit", "--no-edit", repo=r, env=CODEX)
check("resolved cherry-pick keeps the message", message(r).split("\n\n# Conflicts")[0], "feat: clash")

before = message(r)
p = git("commit", "--allow-empty", "-m", "", repo=r, env=CODEX)
check("empty message still aborts", (p.returncode != 0, message(r)), (True, before))

(r / "hooks").mkdir()
(r / "hooks/commit-msg").write_text('#!/bin/sh\ntouch "$(git rev-parse --git-dir)/repo-hook-ran"\n')
(r / "hooks/commit-msg").chmod(0o755)
git("config", "core.hooksPath", "hooks", repo=r)
_, got = commit(r, "feat: repo hooks", CODEX)
check("runs next to the repo's hooks", (got, (r / ".git/repo-hook-ran").exists()), (f"feat: repo hooks\n\n{GPT}", True))

for name, remote in [("base-sdk", "git@github.com:dashpay/base-sdk.git"), ("fork", "https://github.com/PastaPastaPasta/base-sdk"),
                     ("scratch", None), ("local remote", str(ROOT / "main"))]:
    _, got = commit(repo(f"skip-{name}", remote), "feat: x", CODEX)
    check(f"left alone: {name}", got, "feat: x")
_, got = commit(repo("ssh-alias", "github-agent:dashpay/platform.git"), "feat: x", CODEX)
check("ssh alias remote", got, f"feat: x\n\n{GPT}")
git("config", "agent.modelTrailer", "false", repo=r)
_, got = commit(r, "feat: opted out", CODEX)
check("agent.modelTrailer false", got, "feat: opted out")

shutil.rmtree(ROOT)
print(f"{ran - failed}/{ran} commit-model-trailer cases pass")
sys.exit(bool(failed))
