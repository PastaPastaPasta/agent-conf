"""scheduler/boat-idle-stop against a fake boat CLI and API: only a box idle in every way is stopped."""
import datetime as dt
import http.server
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import threading

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "scheduler/boat-idle-stop"
NOW = dt.datetime.now(dt.timezone.utc)
LISTENER = {"command": "sshd: /usr/sbin/sshd -D [listener] 0 of 10-100 startups"}

FAKE_BOAT = """#!/usr/bin/env python3
import json, os, sys
d = json.load(open(os.environ["FAKE_STATE"]))
cmd, box = sys.argv[1], sys.argv[2]
if cmd == "list":
    print(json.dumps({"sandboxes": [b["box"] for b in d.values()]}))
elif cmd == "stop":
    open(os.environ["FAKE_STATE"] + ".stopped", "a").write(box + "\\n"); print("{}")
elif d[box].get("fail") == cmd:
    sys.exit(1)
elif cmd == "history":
    mode = sys.argv[sys.argv.index("--mode") + 1]
    print(json.dumps({"commands": [c for c in d[box]["history"] if c["mode"] == mode]}))
else:
    print(json.dumps(d[box][cmd]))
"""


def ago(minutes):
    return (NOW - dt.timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")


def command(ended=90, mode="sync", cid="cmd_1"):
    return {"mode": mode, "commandId": cid, "startedAt": ago(95), "finishedAt": ended and ago(ended)}


def samples(minutes=range(60, -1, -1), cpu=1.3, **at):
    peaks = {int(k[1:]): v for k, v in at.items()}
    return [{"ts": (NOW - dt.timedelta(minutes=m)).timestamp() * 1000, "cpuPct": peaks.get(m, cpu)} for m in minutes]


def box(history=None, processes=(), series=None, **extra):
    return {
        "box": {"id": "", "name": "", "labels": {}, "state": "idle", "snapshots": True, "awakeSince": ago(200), **extra.pop("meta", {})},
        "history": [command()] if history is None else history,
        "series": samples() if series is None else series,
        "ps": {"live": True, "total": 1 + len(processes), "processes": [LISTENER, *processes]},
        **extra,
    }


CASES = {
    "bx_idle": (True, box()),
    "bx_unused": (True, box(history=[])),
    "bx_ready": (True, box(meta={"state": "ready"})),
    "bx_leftover": (True, box(processes=[{"command": "npm run dev", "commandId": "cmd_1"}])),
    "bx_docker": (True, box(history=[command(ended=None, mode="process", cid="cmd_d")], processes=[{"command": "dockerd", "commandId": "cmd_d"}])),
    "bx_burst": (False, box(series=samples(m40=12))),
    "bx_resumed": (False, box(meta={"awakeSince": ago(5)})),
    "bx_asleep": (False, box(series=samples([m for m in range(60, -1, -1) if not 20 < m < 30]))),
    "bx_shortseries": (False, box(series=samples(range(40, -1, -1)))),
    "bx_nosamples": (False, box(series=[])),
    "bx_recent": (False, box(history=[command(ended=20)])),
    "bx_scp": (False, box(history=[command(ended=20, mode="process")])),
    "bx_running": (False, box(history=[command(ended=None)])),
    "bx_detached": (False, box(history=[command(ended=None, mode="detached")])),
    "bx_oldjob": (False, box(processes=[{"command": "./soak", "commandId": "cmd_old"}])),
    "bx_ssh": (False, box(processes=[{"command": "sshd: user"}])),
    "bx_sshnew": (False, box(processes=[{"command": "sshd-session: user@pts/0"}])),
    "bx_cutps": (False, box(ps={"live": True, "total": 600, "processes": [LISTENER]})),
    "bx_staleps": (False, box(ps={"live": False, "processes": [LISTENER]})),
    "bx_prompt": (False, box(meta={"state": "running"})),
    "bx_nosnap": (False, box(meta={"snapshots": False})),
    "bx_label": (False, box(meta={"labels": {"keep": "1"}})),
    "bx_listed": (False, box()),
    "bx_nohistory": (False, box(fail="history")),
    "bx_nops": (False, box(fail="ps")),
    "bx_noapi": (False, box(fail="api")),
}


class Api(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        _, state = CASES[self.path.split("/")[4].split("?")[0]]
        ok = state.get("fail") != "api" and self.headers["Authorization"] == "Bearer secret"
        body = {"series": state["series"]} if "/metrics?" in self.path else {"sandbox": state["box"]}
        self.send_response(200 if ok else 500)
        self.end_headers()
        self.wfile.write(json.dumps(body).encode())

    def log_message(self, *args):
        pass


def main():
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    want = {name for name, (stop, _) in CASES.items() if stop}
    for name, (_, state) in CASES.items():
        state["box"]["id"] = name
    failures = []
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td)
        (tmp / "state").write_text(json.dumps({n: s for n, (_, s) in CASES.items()}))
        (tmp / "allow").write_text("bx_listed  # kept\n")
        (tmp / "config").write_text(json.dumps({"api_url": f"http://127.0.0.1:{server.server_port}", "token": "secret"}))
        (tmp / "boat").write_text(FAKE_BOAT)
        (tmp / "boat").chmod(0o755)
        env = {**os.environ, "BOAT_BIN": str(tmp / "boat"), "BOAT_CONFIG": str(tmp / "config"),
               "FAKE_STATE": str(tmp / "state"), "BOAT_REAPER_ALLOWLIST": str(tmp / "allow"), "NO_PROXY": "*"}
        log = tmp / "state.stopped"
        for args, expected in ((["--dry-run"], set()), ([], want)):
            r = subprocess.run([sys.executable, "-I", str(SCRIPT), *args], env=env, text=True, capture_output=True)
            stopped = set(log.read_text().split()) if log.exists() else set()
            planned = {line.split()[3] for line in r.stdout.splitlines() if "would stop: " in line} if args else want
            if r.returncode or stopped != expected or planned != want:
                failures.append(f"{args}: rc={r.returncode} wrong: {sorted(stopped ^ expected | planned ^ want)}\n{r.stdout}{r.stderr}")
    print("\n".join(failures) or f"boat-idle-stop: {len(CASES)} boxes handled correctly")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
