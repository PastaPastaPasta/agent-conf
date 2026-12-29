#!/usr/bin/env -S python3 -I
"""git prepare-commit-msg hook: end every agent commit with a trailer naming its model and thinking level, e.g.

  Co-Authored-By: GPT-6.3-Astra (high) <noreply@openai.com>

Registered per machine as a config-based hook (git 2.54+), which runs next to a repo's own hooks; see README.md.
It does nothing for people (no agent in the environment), for cherry-picks and rebases (the original message stays),
for commits authored by someone else, in throwaway test repos, and in repos that ban AI trailers: base-sdk, or any
clone with `git config agent.modelTrailer false`. It never fails a commit. A message typed in an editor is not seen.

Model and effort come from the harness's own record: Codex rollouts, OpenCode's database, Claude Code's environment
and transcript, otherwise (Muse, Antigravity, Cursor) the T3 Code thread. Python 3.9+, stdlib only.
"""
import glob, json, os, re, sqlite3, subprocess, sys, tempfile
from pathlib import Path

HOME = Path.home()
ENV = os.environ
BANNED_REPOS = re.compile(r"[:/](dashpay|pastapastapasta)/base-sdk(\.git)?/?$", re.I)
EFFORTS = "minimal|low|medium|high|xhigh|max|ultra|persistent"
EFFORT_OPTIONS = ("effort", "reasoningEffort", "thought_level", "variant")
VENDORS = (  # model id prefix, address
    ("claude", "noreply@anthropic.com"), ("gpt", "noreply@openai.com"), ("codex", "noreply@openai.com"),
    ("gemini", "noreply@google.com"), ("muse", "noreply@meta.com"), ("grok", "noreply@x.ai"),
    ("glm", "noreply@z.ai"), ("kimi", "noreply@moonshot.ai"), ("deepseek", "noreply@deepseek.com"),
)
HARNESSES = {  # name: (environment marker, executable, trailer when the model can't be read)
    "opencode": ("OPENCODE_SESSION_ID", r"opencode", "OpenCode <noreply@opencode.ai>"),
    "codex": ("CODEX_THREAD_ID", r"codex", "Codex <noreply@openai.com>"),
    "muse": ("MUSE_THREAD_ID", r"muse(-bin[^/]*)?", "Muse Code <noreply@meta.com>"),
    "antigravity": ("ANTIGRAVITY_AGENT", r"antigravity|agy", "Antigravity <noreply@google.com>"),
    "cursor": ("CURSOR_AGENT", r"cursor-agent", "Cursor <cursoragent@cursor.com>"),
    "claude": ("CLAUDECODE", r"claude", "Claude Code <noreply@anthropic.com>"),
}
GENERIC = {"claude", "claudecode", "codex", "gemini", "antigravity", "muse", "musecode", "opencode", "cursor"}
AI_ADDRESSES = {a for _, a in VENDORS} | {"cursoragent@cursor.com", "noreply@opencode.ai", "noreply@model.invalid"}
TRAILER = re.compile(r"^co-authored-by:\s*(?P<name>[^<]*?)\s*<(?P<email>[^>]+)>\s*$", re.I)


def run(*cmd):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip()


def query(db, sql, *args):
    if not Path(db).is_file():
        return None
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True, timeout=2)
    try:
        return con.execute(sql, args).fetchone()
    except sqlite3.Error:
        return None
    finally:
        con.close()


def last_match(path, pattern):
    """Last regex match in a possibly huge JSONL file: try its tail first."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        for start in (max(0, size - (4 << 20)), 0):
            f.seek(start)
            found = None
            for found in re.finditer(pattern, f.read()):
                pass
            if found or start == 0:
                return found


def find_harness():
    """The harness running this commit. Environment markers are inherited by nested harnesses, so when there are
    several the nearest ancestor process decides."""
    present = [h for h, (marker, _, _) in HARNESSES.items() if ENV.get(marker)]
    pid = os.getppid() if len(present) > 1 else 0
    for _ in range(12):
        if pid <= 1:
            break
        try:
            ppid, exe = run("ps", "-o", "ppid=,args=", "-p", str(pid)).split()[:2]
        except (OSError, ValueError, subprocess.TimeoutExpired):  # macOS sandboxes refuse ps
            break
        for h in present:
            if re.search(rf"(^|/)({HARNESSES[h][1]})(/|$)", exe):
                return h
        pid = int(ppid)
    return present[0] if present else None  # T3CODE_THREAD_ID alone may be a person in T3 Code's terminal


def codex_model():
    homes = [ENV.get("CODEX_HOME"), HOME / ".codex"]
    for home in filter(None, homes):
        for path in glob.glob(f"{glob.escape(str(home))}/sessions/*/*/*/rollout-*{ENV['CODEX_THREAD_ID']}.jsonl"):
            m = last_match(path, rb'(?m)^\{[^\n]{0,200}"type":\s*"turn_context"[^\n]*')
            if m:
                turn = json.loads(m.group(0))["payload"]
                return turn.get("model"), turn.get("effort")
    return None, None


def opencode_model():
    data = Path(ENV.get("XDG_DATA_HOME") or HOME / ".local/share") / "opencode"
    for table in ("session_v2", "session"):
        row = query(data / "opencode.db", f"select model from {table} where id = ?", ENV["OPENCODE_SESSION_ID"])
        if row and row[0]:
            model = json.loads(row[0])
            return model.get("id"), model.get("variant")
    return None, None


def claude_model():
    session = ENV.get("CLAUDE_CODE_SESSION_ID")
    config = ENV.get("CLAUDE_CONFIG_DIR") or HOME / ".claude"
    for path in glob.glob(f"{glob.escape(str(config))}/projects/*/{session}.jsonl") if session else []:
        m = last_match(path, rb'"message":\{"model":"([^"<]+)"')
        if m:
            return m.group(1).decode(), ENV.get("CLAUDE_EFFORT")
    return None, ENV.get("CLAUDE_EFFORT")


def t3_model(harness):
    """The running turn's model in T3 Code, unless the thread belongs to another harness that started this one."""
    thread = ENV.get("T3CODE_THREAD_ID")
    for home in filter(None, (ENV.get("T3CODE_HOME"), HOME / ".t3", HOME / ".t3-studio")) if thread else ():
        row = query(Path(home) / "userdata/statev2.sqlite",
                    "select provider, json_extract(payload_json, '$.modelSelection') from orchestration_v2_projection_runs "
                    "where thread_id = ? and status <> 'queued' order by ordinal desc limit 1", thread)
        if row and row[1] and row[0].startswith(harness):
            selection = json.loads(row[1])
            options = {o["id"]: o["value"] for o in selection.get("options") or []}
            return selection.get("model"), next((options[k] for k in EFFORT_OPTIONS if options.get(k)), None)
    return None, None


def read_model(harness):
    own = {"codex": codex_model, "opencode": opencode_model, "claude": claude_model}.get(harness)
    model, effort = own() if own else (None, None)
    if not model:
        t3, t3_effort = t3_model(harness)
        model, effort = t3, effort or t3_effort
    if effort and not re.fullmatch(EFFORTS, str(effort)):
        effort = None
    return model, effort


def pretty(model):
    """(display name, address, effort baked into the id)"""
    model = model.split("[")[0].rsplit("/", 1)[-1]
    if "-dd-" in model:  # CLIProxyAPI's Claude-shaped aliases carry the real id reversed
        model = model.split("-dd-", 1)[1][::-1]
    effort = None
    m = re.fullmatch(rf"(.+)-({EFFORTS})", model)
    if m and not model.startswith("gpt"):
        model, effort = m.groups()
    address = next((a for prefix, a in VENDORS if model.lower().startswith(prefix)), "noreply@model.invalid")
    model = re.sub(r"-20\d{6}$", "", model)
    if model.startswith("claude-"):
        model = re.sub(r"(\d)-(\d)", r"\1.\2", model)
    words = [w[:1].upper() + w[1:] for w in model.split("-")]
    if words[0].lower() in ("gpt", "glm"):
        return "-".join([words[0].upper(), *words[1:]]), address, effort
    return " ".join(words), address, effort


def norm(name):
    return re.sub(r"[^a-z0-9]", "", name.split(" (")[0].lower())


def add_trailer(text, harness, model, effort, source):
    """(message with the agent's existing trailer corrected, trailer still to add or None)"""
    if model:
        name, address, baked = pretty(model)
        effort = effort or baked
    else:
        name, address = re.fullmatch(r"(.+) <(.+)>", HARNESSES[harness][2]).groups()
    lines = text.split("\n")
    ours = [(i, m) for i, m in ((i, TRAILER.match(line)) for i, line in enumerate(lines))
            if m and m["email"].lower() in AI_ADDRESSES]
    ours = [(i, m) for i, m in ours if not re.search(rf"\(({EFFORTS})\)$", m["name"])]  # complete lines stay as they are
    # Claude Code's own line names the model from the agent's system prompt, so it is right for subagents too.
    told = [m["name"].split(" (")[0] for _, m in ours if norm(m["name"]) not in GENERIC and norm(m["name"]).startswith("claude")]
    if harness == "claude" and source != "commit" and told and norm(name) not in map(norm, told):
        name, address = told[-1], "noreply@anthropic.com"
    if norm(name) in GENERIC and any(TRAILER.match(line) and TRAILER.match(line)["email"].lower() in AI_ADDRESSES for line in lines):
        return text, None
    trailer = f"Co-Authored-By: {name}{f' ({effort})' if effort else ''} <{address}>"
    same = [i for i, m in ours if norm(m["name"]) == norm(name) or
            (norm(m["name"]) in GENERIC and m["email"].lower() == address)]
    if not same or trailer in lines:
        return text, (None if trailer in lines else trailer)
    lines[same[0]] = trailer
    return "\n".join(line for i, line in enumerate(lines) if i not in same[1:]), None


def wanted():
    git_dir = Path(run("git", "rev-parse", "--absolute-git-dir"))
    if any((git_dir / s).exists() for s in ("CHERRY_PICK_HEAD", "rebase-merge", "rebase-apply", "sequencer")):
        return False
    if run("git", "config", "--type=bool", "agent.modelTrailer") == "false":
        return False
    remotes = [line.split(" ", 1)[1] for line in
               run("git", "config", "--get-regexp", r"^remote\..*\.(push)?url$").splitlines()]
    if any(BANNED_REPOS.search(url) for url in remotes):
        return False
    temp = {os.path.realpath(d) for d in (tempfile.gettempdir(), "/tmp", "/var/tmp", "/var/folders", "/work/tmp")}
    if not any(re.match(r"[a-z+]+://(?!/)|[^/]+:", url) and not url.startswith("file:") for url in remotes) and \
            any(os.path.realpath(git_dir).startswith(d + os.sep) for d in temp):
        return False
    author = ENV.get("GIT_AUTHOR_EMAIL")  # git sets it for the hook, also when amending
    return not author or f"<{author}>" in run("git", "var", "GIT_COMMITTER_IDENT")


def main():
    path, source = (sys.argv[1:] + [""])[:2]
    harness = find_harness()
    if not harness or not wanted():
        return
    text = Path(path).read_text(encoding="utf-8")
    comments = ENV.get("GIT_EDITOR") != ":"  # git's sign that no editor follows, so # lines are part of the message
    written = re.split(r"(?m)^# -+ >8 -+$", text)[0] if comments else text
    if not any(line.strip() and not (comments and line.startswith("#")) for line in written.split("\n")):
        return  # an empty message must still abort the commit
    new, trailer = add_trailer(text, harness, *read_model(harness), source)
    if new != text:
        Path(path).write_text(new, encoding="utf-8")
    if trailer:
        run("git", *([] if comments else ["-c", "core.commentString=\x01"]), "interpret-trailers", "--in-place", "--no-divider", "--if-exists", "addIfDifferent",
            "--trailer", trailer, path)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"commit-model-trailer: no model trailer added ({type(e).__name__}: {e})", file=sys.stderr)
