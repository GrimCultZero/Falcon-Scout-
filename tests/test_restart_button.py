# -*- coding: utf-8 -*-
"""Restart button (Task 13.3, 2026-12-09): the /admin routes' security, the detached helper's process choice.

* POST /admin/restart: no token -> 403, wrong Origin -> 403, cross-site -> 403, valid -> 202 and the helper is
  spawned (the spawn is mocked), a scratch backend (not port 8000) -> 409. No CORS for /admin.
* POST /admin/shutdown: token-protected; schedules uvicorn's own graceful stop (SIGINT) after answering.
* GET /health hands the token only to the app's own origin.
* tools/launcher/restart_falcon.py plan_targets() on a process table copied from the live machine (2026-12-09):
  exactly the watchdogs, uvicorn and the vite preview; never the CLI bridge, :27183, another project's processes,
  or the helper itself.

The handlers are lifted from api/main.py (the real code) into a small app; nothing is killed, nothing is spawned,
the live database and the live token file are never opened.  Run: .venv\\Scripts\\python tests\\test_restart_button.py
"""
import ast
import os
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "api"))
sys.path.insert(0, str(ROOT / "tools" / "launcher"))

from fastapi import FastAPI, HTTPException, Request          # noqa: E402
from fastapi.middleware.cors import CORSMiddleware           # noqa: E402
from fastapi.responses import JSONResponse                   # noqa: E402
from fastapi.testclient import TestClient                    # noqa: E402

import admin_restart as admin                                # noqa: E402
import restart_falcon as helper                              # noqa: E402

bad = 0


def check(ok, msg):
    global bad
    if not ok:
        bad += 1
    print(f"{'PASS' if ok else 'FAIL'}  {msg}")


# ── the real handlers from api/main.py, in a small app with the same CORS setup ──
SRC = (ROOT / "api" / "main.py").read_text(encoding="utf-8")
tree = ast.parse(SRC)
WANT = {"_admin_guard_and_busy", "admin_restart", "admin_shutdown"}
nodes = [n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in WANT]
check({n.name for n in nodes} == WANT, f"lifted {sorted(WANT)} from api/main.py")
cors_src = SRC[SRC.index("app.add_middleware(\n    CORSMiddleware"):]
check("https://www.upwork.com" in cors_src[:1500] and 'allow_headers=["*"]' in cors_src[:1500],
      "main.py's CORS still allows upwork.com and every header (so the /admin guard below is what keeps it out)")

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5180", "http://127.0.0.1:5180", "https://www.upwork.com"],
                   allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"], allow_headers=["*"])
spawned = []
fake_admin = admin
fake_admin.spawn_helper = lambda: spawned.append(time.time()) or 4242
ns = {"app": app, "_admin": fake_admin, "Request": Request, "HTTPException": HTTPException, "_AdminJSON": JSONResponse,
      "os": os}
exec(compile(ast.Module(body=nodes, type_ignores=[]), "main_admin", "exec"), ns)
seen_in_flight = []


@app.post("/claude")
async def fake_claude():
    seen_in_flight.append(admin.in_flight["claude"])
    return {"ok": True}


T = admin.TOKEN
OWN = "http://localhost:5180"
client = TestClient(app)
os.environ["FALCON_BACKEND_PORT"] = "8000"

r = client.post("/admin/restart", headers={"Origin": OWN})
check(r.status_code == 403 and "no admin token" in r.text and not spawned, f"no token -> 403, nothing spawned ({r.status_code})")
r = client.post("/admin/restart", headers={"Origin": OWN, "X-Falcon-Admin-Token": "nope"})
check(r.status_code == 403 and not spawned, "wrong token -> 403")
r = client.post("/admin/restart", headers={"Origin": "https://evil.example", "X-Falcon-Admin-Token": T})
check(r.status_code == 403 and not spawned, "wrong Origin (another website), even with the right token -> 403")
r = client.post("/admin/restart", headers={"Origin": "https://www.upwork.com", "X-Falcon-Admin-Token": T})
check(r.status_code == 403 and not spawned, "upwork.com (allowed by CORS elsewhere for the extension) -> 403 here")
r = client.post("/admin/restart", headers={"Origin": "http://localhost:5174", "X-Falcon-Admin-Token": T})
check(r.status_code == 403 and not spawned, "another local app's page (:5174) -> 403")
r = client.post("/admin/restart", headers={"Sec-Fetch-Site": "cross-site", "X-Falcon-Admin-Token": T})
check(r.status_code == 403 and not spawned, "Sec-Fetch-Site: cross-site without an Origin -> 403")
r = client.post("/admin/restart", headers={"Origin": OWN, "X-Falcon-Admin-Token": T})
check(r.status_code == 202 and len(spawned) == 1 and r.json()["helper_pid"] == 4242 and r.json()["boot_id"] == admin.BOOT_ID,
      f"valid (own page origin + token) -> 202, the helper spawned once ({r.status_code})")
check("access-control-allow-origin" not in {k.lower() for k in r.headers}, "no CORS allow-origin header on the /admin answer")
# Task 25.6: the page retries a request that got lost; a second one within a minute joins the first restart
r = client.post("/admin/restart", headers={"Origin": OWN, "X-Falcon-Admin-Token": T})
check(r.status_code == 202 and r.json().get("already") is True and r.json()["helper_pid"] == 4242 and len(spawned) == 1, "a second request within 60 s -> 202, the helper is NOT spawned twice")
admin._restart.update(at=time.time() - 61)
check(admin.recent_restart() is None, "after 60 s a new press starts a new restart")
r = client.post("/admin/restart", headers={"Origin": "http://127.0.0.1:5180", "Sec-Fetch-Site": "same-origin", "X-Falcon-Admin-Token": T})
check(r.status_code == 202 and len(spawned) == 2, "the 127.0.0.1:5180 spelling of the page works too")
admin._restart.update(at=0.0, pid=None)
r = client.post("/admin/restart", headers={"X-Falcon-Admin-Token": T})
check(r.status_code == 202 and len(spawned) == 3, "a local tool with the token and no Origin -> 202 (the token is the gate)")
os.environ["FALCON_BACKEND_PORT"] = "8001"
r = client.post("/admin/restart", headers={"Origin": OWN, "X-Falcon-Admin-Token": T})
check(r.status_code == 409 and len(spawned) == 3 and "8001" in r.text, "a scratch backend (port 8001) refuses: 409, nothing spawned")
os.environ.pop("FALCON_BACKEND_PORT")
r = client.post("/admin/restart", headers={"Origin": OWN, "X-Falcon-Admin-Token": T})
check(r.status_code == 409 and len(spawned) == 3, "a backend not started by run_backend.py (port unknown) refuses: 409")
os.environ["FALCON_BACKEND_PORT"] = "8000"
r = client.options("/admin/restart", headers={"Origin": "https://www.upwork.com", "Access-Control-Request-Method": "POST",
                                              "Access-Control-Request-Headers": "x-falcon-admin-token"})
check(r.status_code == 403 and "access-control-allow-origin" not in {k.lower() for k in r.headers},
      "a CORS preflight for /admin from upwork.com -> 403, no allow-origin (no CORS allowance)")
r = client.options("/jobs", headers={"Origin": "https://www.upwork.com", "Access-Control-Request-Method": "POST"})
check(r.headers.get("access-control-allow-origin") == "https://www.upwork.com", "other routes keep their CORS for the extension")

# shutdown: token-protected, SIGINT scheduled after the answer
raised = []
real_raise = signal.raise_signal
signal.raise_signal = lambda s: raised.append(s)
try:
    with TestClient(app) as c:
        r = c.post("/admin/shutdown", headers={"Origin": "https://evil.example", "X-Falcon-Admin-Token": T})
        check(r.status_code == 403, "shutdown from another website -> 403")
        r = c.post("/admin/shutdown")
        check(r.status_code == 403, "shutdown without the token -> 403")
        r = c.post("/admin/shutdown", headers={"X-Falcon-Admin-Token": T})
        check(r.status_code == 202 and not raised, "shutdown with the token -> 202, answered BEFORE anything stops")
        time.sleep(1.0)
        check(raised == [signal.SIGINT], "then SIGINT is raised in-process: uvicorn's own graceful stop (should_exit)")
        before = admin.in_flight["claude"]
        c.post("/claude")
        check(seen_in_flight == [before + 1] and admin.in_flight["claude"] == before, "a /claude call is counted while it runs, and only then")
finally:
    signal.raise_signal = real_raise

# token handout and token file
check(admin.health_block({"origin": "https://www.upwork.com"}) is None and admin.health_block({"sec-fetch-site": "cross-site"}) is None,
      "GET /health gives no token to another origin")
hb = admin.health_block({"sec-fetch-site": "same-origin"})
check(hb and hb["token"] == T and hb["boot_id"] == admin.BOOT_ID and hb["live"] is True, "GET /health gives the page its token and the boot id")
check(admin.busy() == {"claude_calls": 0}, "busy() reports the calls in flight")
tmp = Path(tempfile.mkdtemp(prefix="fs_restart_"))
real_root = admin.ROOT
admin.ROOT = tmp
try:
    p = admin.write_token_file()
    check(p == tmp / "admin_token.8000.local.json" and T in p.read_text(encoding="utf-8"), "the token is stored in admin_token.<port>.local.json")
    os.environ.pop("FALCON_BACKEND_PORT")
    check(admin.write_token_file() is None, "no port (scratch / test backend): no file, so the live one is never overwritten")
    os.environ["FALCON_BACKEND_PORT"] = "8000"
finally:
    admin.ROOT = real_root
ign = subprocess.run(["git", "check-ignore", "-q", "admin_token.8000.local.json"], cwd=str(ROOT))
check(ign.returncode == 0, "admin_token.8000.local.json is gitignored (*.local.json)")

# the real spawn: detached, token in the environment, never on the command line
calls = []
real_popen = subprocess.Popen
class FakePopen:
    def __init__(self, args, **kw):
        calls.append((args, kw)); self.pid = 777
subprocess.Popen = FakePopen
try:
    import importlib
    fresh = importlib.reload(admin)
    pid = fresh.spawn_helper()
finally:
    subprocess.Popen = real_popen
args, kw = calls[0]
check(pid == 777 and args[1].endswith("restart_falcon.py") and "--stage" in args and "spawn" in args, "the backend starts restart_falcon.py --stage spawn")
check(kw["env"]["FALCON_ADMIN_TOKEN"] == fresh.TOKEN and fresh.TOKEN not in " ".join(args), "the token goes through the environment, not the command line")
check(kw["creationflags"] & 0x8 and kw["creationflags"] & 0x200, "spawned DETACHED_PROCESS + CREATE_NEW_PROCESS_GROUP (survives the backend)")

# ── the helper's process choice, on the live process table of 2026-12-09 ──
P = lambda ppid, name, cmd: {"ppid": ppid, "name": name, "cmd": cmd}
procs = {
    12612: P(1, "cmd.exe", r"cmd /c C:\Users\syzov\Scripts\falconscout-streamdeck.cmd"),
    27184: P(12612, "cmd.exe", r'cmd  /k "echo ===== Falcon Scout - Backend start >> C:\Users\syzov\Scripts\falconscout-logs\backend.log & .\.venv\Scripts\python.exe tools\launcher\backend_watchdog.py --port 8000"'),
    28848: P(27184, "python.exe", r".\.venv\Scripts\python.exe  tools\launcher\backend_watchdog.py --port 8000 "),
    28896: P(28848, "python.exe", r".\.venv\Scripts\python.exe  tools\launcher\backend_watchdog.py --port 8000 "),
    29132: P(28896, "python.exe", r"C:\Users\syzov\upwork-cockpit\.venv\Scripts\python.exe C:\Users\syzov\upwork-cockpit\run_backend.py --port 8000"),
    29144: P(29132, "python.exe", r"C:\Users\syzov\upwork-cockpit\.venv\Scripts\python.exe C:\Users\syzov\upwork-cockpit\run_backend.py --port 8000"),
    27084: P(12612, "cmd.exe", r'cmd  /k "echo ===== Falcon Scout - Frontend start >> C:\Users\syzov\Scripts\falconscout-logs\frontend.log & .\.venv\Scripts\python.exe tools\launcher\frontend_watchdog.py --port 5180"'),
    28884: P(27084, "python.exe", r".\.venv\Scripts\python.exe  tools\launcher\frontend_watchdog.py --port 5180 "),
    28928: P(28884, "python.exe", r".\.venv\Scripts\python.exe  tools\launcher\frontend_watchdog.py --port 5180 "),
    34168: P(28928, "node.exe", r'"C:\Program Files\nodejs\\node.exe"  "C:\Program Files\nodejs\\node_modules\npm\bin\npm-cli.js" run preview'),
    23416: P(34168, "cmd.exe", r"C:\WINDOWS\system32\cmd.exe /d /s /c vite preview"),
    7540: P(23416, "node.exe", r'"node"   "C:\Users\syzov\upwork-cockpit\frontend\node_modules\.bin\\..\vite\bin\vite.js" preview'),
    13888: P(7540, "esbuild.exe", r"C:\Users\syzov\upwork-cockpit\frontend\node_modules\@esbuild\win32-x64\esbuild.exe --service=0.25.12 --ping"),
    # the CLI bridge (Falcon Scout's, :27184) and its console
    24900: P(12612, "cmd.exe", r'cmd /k "node cli-bridge.js"'),
    28776: P(24900, "node.exe", "node cli-bridge.js"),
    29280: P(28776, "conhost.exe", r"\??\C:\WINDOWS\system32\conhost.exe 0x4"),
    # another project: its own bridge, its vite on 5174, something on 27183
    31084: P(1, "cmd.exe", r"cmd /k cd C:\Users\syzov\baba-leada"),
    51696: P(31084, "node.exe", "node cli-bridge.js"),
    51700: P(31084, "node.exe", r'"node" "C:\Users\syzov\baba-leada\node_modules\vite\bin\vite.js"'),
    40000: P(1, "python.exe", r"C:\other\python.exe some_watchdog_like_thing.py"),
    # this helper: spawned by uvicorn (stage spawn, already gone) -> its parent pid now dead (55555)
    60001: P(55555, "python.exe", r"C:\Users\syzov\upwork-cockpit\.venv\Scripts\python.exe tools\launcher\restart_falcon.py --stage run"),
}
listening = {8000: [29144], 5180: [7540], 27184: [28776], 27183: [51696], 5174: [51700]}
plan = helper.plan_targets(procs, listening, 60001, r"C:\Users\syzov\upwork-cockpit")
check(plan["errors"] == [], f"no errors on the normal tree ({plan['errors']})")
check(plan["watchdogs"] == [27084, 27184, 28848, 28884, 28896, 28928], f"watchdogs: both watchdog interpreters and their windows ({plan['watchdogs']})")
check(plan["server"] == [29132, 29144], f"server: uvicorn and its run_backend.py launcher ({plan['server']})")
check(plan["frontend"] == [7540, 13888, 23416, 34168], f"frontend: vite preview, its npm/cmd launchers and esbuild ({plan['frontend']})")
every = set(plan["watchdogs"]) | set(plan["server"]) | set(plan["frontend"])
check(not every & {24900, 28776, 29280}, "the CLI bridge (:27184), its window and console are never in the list")
check(not every & {31084, 51696, 51700, 40000}, "another project's bridge (:27183), its vite (:5174) and unrelated python are never in the list")
check(12612 not in every and 60001 not in every, "the Stream Deck parent and the helper itself are never in the list")
check({24900, 28776, 29280, 51696} <= set(plan["protected"]), "the bridge and :27183 trees are marked protected")

# a helper that is still a child of uvicorn (no double spawn) must never kill its own parents
procs2 = dict(procs); procs2[60001] = P(29144, "python.exe", "restart_falcon.py --stage run")
plan2 = helper.plan_targets(procs2, listening, 60001, r"C:\Users\syzov\upwork-cockpit")
check(29144 not in plan2["server"] and 29144 in plan2["dropped"] and 60001 not in plan2["server"],
      "a helper still inside uvicorn's tree drops its own parents from the list instead of killing itself")
# something else on :8000 / :5180
procs3 = dict(procs); procs3[29144] = P(1, "node.exe", "node some-other-server.js")
plan3 = helper.plan_targets(procs3, listening, 60001, r"C:\Users\syzov\upwork-cockpit")
check(any("8000" in e for e in plan3["errors"]) and 29144 not in plan3["server"], "a foreign process on :8000 is reported and not touched (the run aborts)")
procs4 = dict(procs); procs4[7540] = P(31084, "node.exe", r'"node" "C:\Users\syzov\baba-leada\node_modules\vite\bin\vite.js" preview')
plan4 = helper.plan_targets(procs4, listening, 60001, r"C:\Users\syzov\upwork-cockpit")
check(any("5180" in e for e in plan4["errors"]) and 7540 not in plan4["frontend"], "another project's vite on :5180 is reported and not touched")
listening5 = dict(listening); listening5[8000] = [28776]
plan5 = helper.plan_targets(procs, listening5, 60001, r"C:\Users\syzov\upwork-cockpit")
check(plan5["errors"] and 28776 not in plan5["server"], "if the bridge itself held :8000 the run stops (protected wins)")
# forever-wrapper
procs6 = dict(procs); procs6[26000] = P(12612, "cmd.exe", r"cmd /c tools\launcher\run_frontend_watchdog_forever.bat"); procs6[27084] = dict(procs[27084], ppid=26000)
plan6 = helper.plan_targets(procs6, listening, 60001, r"C:\Users\syzov\upwork-cockpit")
order = helper.watchdog_kill_order(plan6["watchdogs"], procs6)
check(26000 in plan6["watchdogs"] and order[0] == 26000, "the forever-wrapper is stopped, and first (it would start a new frontend watchdog)")
check(order.index(28896) < order.index(27184), "the watchdog interpreters go before their cmd windows")

sl = tmp / "start.log"
sl.write_text("old line\n", encoding="utf-8")
off = sl.stat().st_size
with sl.open("a", encoding="utf-8") as fh:
    fh.write("09.12.2026  2:05:19 started: backend frontend\n\n09.12.2026  2:05:28 RESULT: backend up, frontend up\n")
check(helper.new_lines(sl, off) == ["09.12.2026  2:05:19 started: backend frontend", "09.12.2026  2:05:28 RESULT: backend up, frontend up"],
      "the launcher's own log lines of THIS run are copied into restart.log")
check(helper.new_lines(sl, 10**9) and helper.new_lines(tmp / "missing.log", 0) == [], "a rotated log is read whole; a missing one gives nothing")
_hs = (ROOT / "tools" / "launcher" / "restart_falcon.py").read_text(encoding="utf-8")
check('START_LOG = r"C:\\Users\\syzov\\Scripts\\falconscout-start.log"' in _hs and "start_log.open(" not in _hs and 'open("w"' not in _hs.split("START_LOG")[1].split("def page_status")[0],
      "the launcher's log is only READ (nothing in C:\\Users\\syzov\\Scripts is edited)")

ns_text = """
  Proto  Local Address          Foreign Address        State           PID
  TCP    127.0.0.1:8000         0.0.0.0:0              LISTENING       29144
  TCP    127.0.0.1:27184        0.0.0.0:0              LISTENING       28776
  TCP    127.0.0.1:8000         127.0.0.1:50000        ESTABLISHED     29144
  TCP    [::1]:5180             [::]:0                 LISTENING       7540
"""
seen_urls = []
def fake_get(url, timeout=5):
    seen_urls.append(url)
    return (200, "") if url.startswith("http://[::1]") else (0, "refused")
check(helper.page_status(fake_get) == 200 and seen_urls[0].startswith("http://[::1]:5180"),
      "the page check asks [::1] too (vite preview listens on IPv6 localhost only; 127.0.0.1 alone read 'down' on a working restart)")
check(helper.page_status(lambda u, timeout=5: (0, "")) == 0, "both hosts down: not up")
check(helper.parse_netstat(ns_text) == {8000: [29144], 27184: [28776], 5180: [7540]}, "netstat: LISTENING sockets only, IPv4 and IPv6")

# source-level promises
hs = (ROOT / "tools" / "launcher" / "restart_falcon.py").read_text(encoding="utf-8")
code = "\n".join(l for l in hs.splitlines() if not l.strip().startswith("#"))
check('"FALCON_NO_BROWSER": "1"' in code and "falconscout-streamdeck.cmd" in code, "the helper restarts through the Stream Deck launcher with FALCON_NO_BROWSER=1")
check("/IM" not in code and '"/T"' not in code and "taskkill /T" not in code, "never taskkill by image name, never a /T tree kill (per PID only)")
check("/admin/shutdown" in code and "GRACE_SECONDS = 20" in code, "graceful stop first (POST /admin/shutdown), forced after 20 s")
launch = hs[hs.index("starting: {LAUNCHER.name}"):hs.index("# 6. up?")]
check("capture_output" not in launch and "subprocess.PIPE" not in launch and "stdout=out" in launch and "proc.wait(timeout=" in launch,
      "the launcher's output goes to a file, not a pipe (its windows inherit the handle: a pipe never ends; first live run hung)")
check("27184" in code and "PROTECTED_PORTS = (27183, 27184)" in code, ":27183 and :27184 are protected ports")
check(r"falconscout-logs\restart.log" in hs, "logs to C:\\Users\\syzov\\Scripts\\falconscout-logs\\restart.log")
vite = (ROOT / "frontend" / "vite.config.js").read_text(encoding="utf-8")
check("'/admin': 'http://localhost:8000'" in vite, "the Vite proxy forwards /admin (a missing entry fails silently)")
rb = (ROOT / "run_backend.py").read_text(encoding="utf-8")
check('os.environ["FALCON_BACKEND_PORT"] = str(args.port)' in rb, "run_backend.py tells the backend its port (only 8000 may restart)")

print(f"\n{bad} FAILURES" if bad else "\nall pass")
sys.exit(1 if bad else 0)
