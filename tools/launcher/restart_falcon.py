"""
Restart helper for the header's "Restart" button (Task 13.3, owner 2026-12-09).

Spawned DETACHED by POST /admin/restart (api/admin_restart.py). Does what closing the Falcon Scout windows and
pressing the Stream Deck button does, and nothing more:

  1. finds EXACTLY these processes, from a process snapshot (Win32_Process: pid, parent pid, command line) and the
     listening ports (netstat):
       - backend: the backend_watchdog.py process(es) for port 8000 with their minimized cmd window, and the uvicorn
         server listening on :8000 with its run_backend.py launcher;
       - frontend: the frontend_watchdog.py process(es) for port 5180 with their cmd window, the
         run_frontend_watchdog_forever.bat wrapper if present, and the vite preview listening on :5180 with its
         npm / cmd launchers and children (esbuild).
     Never by name ("every python", "every node"). The CLI bridge (:27184), anything on :27183, their parents and
     children, this helper itself and its own parents are PROTECTED: a target among them is dropped and logged,
     and if a port's listener is protected the restart stops without killing anything.
  2. stops them: the watchdogs first (so nothing starts the backend again), then uvicorn GRACEFULLY via
     POST /admin/shutdown (uvicorn stops accepting, lets requests in flight finish, runs the shutdown hooks; the
     database is never touched here), FORCED (taskkill /F, per PID) only if it is still alive after 20 s, then the
     vite preview tree (taskkill /F per PID; it holds no state).
  3. starts them again with tools/launcher/falconscout-streamdeck.cmd, unchanged, FALCON_NO_BROWSER=1: it starts only
     what is missing (backend + frontend), skips the bridge while :27184 listens, and opens no new Chrome window.
  4. waits for /health and the page, and logs every step with a timestamp to
     C:\\Users\\syzov\\Scripts\\falconscout-logs\\restart.log (FALCON_RESTART_LOG overrides it, for tests).

Stages: `--stage spawn` (what the backend starts) re-launches this file detached with `--stage run` and exits at
once, so the worker has no living parent inside the backend's process tree.

Manual use (the same thing the button does):  .venv\\Scripts\\python tools\\launcher\\restart_falcon.py --stage run
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
LAUNCHER = ROOT / "tools" / "launcher" / "falconscout-streamdeck.cmd"
DEFAULT_LOG = Path(r"C:\Users\syzov\Scripts\falconscout-logs\restart.log")
BACKEND_PORT = 8000
FRONTEND_PORT = 5180
PROTECTED_PORTS = (27183, 27184)
GRACE_SECONDS = 20
PORT_FREE_SECONDS = 20
UP_TIMEOUT_SECONDS = 150
CREATE_NO_WINDOW = 0x08000000


# ── logging ───────────────────────────────────────────────────────────────────

def log_path() -> Path:
    return Path(os.environ.get("FALCON_RESTART_LOG") or DEFAULT_LOG)


def log(msg: str) -> None:
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} [pid {os.getpid()}] {msg}"
    try:
        p = log_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


# ── pure planning (tests/test_restart_button.py) ──────────────────────────────

def _norm(cmd: str | None) -> str:
    return (cmd or "").replace("/", "\\").lower()


def _port_arg(cmd: str) -> int | None:
    m = re.search(r"--port[\s=]+(\d+)", cmd or "")
    return int(m.group(1)) if m else None


def children_map(procs: dict[int, dict]) -> dict[int, list[int]]:
    kids: dict[int, list[int]] = {}
    for pid, p in procs.items():
        kids.setdefault(p.get("ppid"), []).append(pid)
    return kids


def descendants(pid: int, kids: dict[int, list[int]]) -> set[int]:
    out, stack = set(), [pid]
    while stack:
        for c in kids.get(stack.pop(), []):
            if c not in out and c != pid:
                out.add(c)
                stack.append(c)
    return out


def ancestors(pid: int, procs: dict[int, dict]) -> list[int]:
    out, seen, cur = [], {pid}, procs.get(pid, {}).get("ppid")
    while cur and cur in procs and cur not in seen:
        out.append(cur)
        seen.add(cur)
        cur = procs[cur].get("ppid")
    return out


def _is_watchdog(p: dict, script: str, port: int) -> bool:
    cmd = _norm(p.get("cmd"))
    if script not in cmd:
        return False
    given = _port_arg(cmd)
    return given is None or given == port


def plan_targets(procs: dict[int, dict], listening: dict[int, list[int]], self_pid: int,
                 repo_root: str | Path = ROOT) -> dict:
    """Which PIDs the restart stops, in which group. Pure: procs = {pid: {ppid, name, cmd}}, listening = {port: [pid]}.
    Returns {watchdogs, server, frontend, protected, dropped, errors}; every list is sorted, nothing is killed here."""
    kids = children_map(procs)
    repo = _norm(str(repo_root))
    errors: list[str] = []

    protected: set[int] = set()
    for port in PROTECTED_PORTS:
        for pid in listening.get(port, []):
            protected |= {pid} | descendants(pid, kids) | set(ancestors(pid, procs))
    own = {self_pid} | set(ancestors(self_pid, procs))

    # watchdogs: the python processes (the venv shim and the real interpreter) and the minimized cmd window
    # whose command line runs them; the forever-wrapper .bat around the frontend watchdog.
    wd_back = {pid for pid, p in procs.items() if _is_watchdog(p, "backend_watchdog.py", BACKEND_PORT)}
    wd_front = {pid for pid, p in procs.items() if _is_watchdog(p, "frontend_watchdog.py", FRONTEND_PORT)
                or "run_frontend_watchdog_forever" in _norm(p.get("cmd"))}

    # the uvicorn server: the :8000 listener and its run_backend.py launcher(s), up to (not including) the watchdog
    server: set[int] = set()
    for pid in listening.get(BACKEND_PORT, []):
        server.add(pid)
        for a in ancestors(pid, procs):
            cmd = _norm(procs[a].get("cmd"))
            if a in wd_back or not any(k in cmd for k in ("run_backend.py", "uvicorn", "api.main")):
                break
            server.add(a)
    for pid in list(server):
        server |= descendants(pid, kids)
    for pid in listening.get(BACKEND_PORT, []):
        chain = [pid] + ancestors(pid, procs)
        if not any(k in _norm(procs.get(a, {}).get("cmd")) for a in chain for k in ("run_backend.py", "api.main")):
            errors.append(f"port {BACKEND_PORT} is held by pid {pid} ({procs.get(pid, {}).get('name')}), "
                          f"which is not Falcon Scout's backend (no run_backend.py / api.main): not touched")
            server -= {pid} | descendants(pid, kids)

    # the vite preview: the :5180 listener, its node/cmd/npm launchers while they are vite/npm ones, and children
    frontend: set[int] = set()
    for pid in listening.get(FRONTEND_PORT, []):
        cmd = _norm(procs.get(pid, {}).get("cmd"))
        if "vite" not in cmd or repo not in cmd:
            errors.append(f"port {FRONTEND_PORT} is held by pid {pid} ({procs.get(pid, {}).get('name')}), "
                          f"which is not Falcon Scout's vite preview: not touched")
            continue
        top = pid
        for a in ancestors(pid, procs):
            acmd = _norm(procs[a].get("cmd"))
            if a in wd_front or not (("vite" in acmd) or ("npm" in acmd and "preview" in acmd)):
                break
            top = a
        frontend |= {top} | descendants(top, kids)
    for pid in wd_front:
        frontend |= descendants(pid, kids) - wd_front

    watchdogs = wd_back | wd_front
    dropped = []
    for group in (watchdogs, server, frontend):
        for pid in sorted(group & (protected | own)):
            dropped.append(pid)
            group.discard(pid)
    for port in PROTECTED_PORTS:
        for pid in listening.get(port, []):
            if pid in (watchdogs | server | frontend):
                errors.append(f"pid {pid} listens on protected port {port}")
    for port in (BACKEND_PORT, FRONTEND_PORT):
        for pid in listening.get(port, []):
            if pid in protected:
                errors.append(f"the :{port} listener (pid {pid}) is related to the CLI bridge / :27183: stopping")
    frontend -= watchdogs
    server -= watchdogs
    return {"watchdogs": sorted(watchdogs), "server": sorted(server), "frontend": sorted(frontend),
            "protected": sorted(protected), "dropped": sorted(set(dropped)), "errors": errors}


def watchdog_kill_order(pids: list[int], procs: dict[int, dict]) -> list[int]:
    """Forever-wrapper first (it would start a new frontend watchdog), then the watchdog interpreters, then the cmd
    windows (closing a window first could leave a watchdog running without its console)."""
    def rank(pid):
        p = procs.get(pid, {})
        cmd, name = _norm(p.get("cmd")), (p.get("name") or "").lower()
        if "run_frontend_watchdog_forever" in cmd and "frontend_watchdog.py" not in cmd:
            return 0
        if name.startswith("python"):
            return 1
        return 2
    return sorted(pids, key=lambda x: (rank(x), x))


def parse_netstat(text: str) -> dict[int, list[int]]:
    """`netstat -ano -p TCP` (and TCPv6) -> {port: [pids]} for LISTENING sockets."""
    out: dict[int, list[int]] = {}
    for line in (text or "").splitlines():
        parts = line.split()
        if len(parts) >= 5 and parts[0].upper().startswith("TCP") and parts[3].upper() == "LISTENING":
            m = re.search(r":(\d+)$", parts[1])
            if m and parts[4].isdigit():
                out.setdefault(int(m.group(1)), [])
                if int(parts[4]) not in out[int(m.group(1))]:
                    out[int(m.group(1))].append(int(parts[4]))
    return out


# ── system calls ──────────────────────────────────────────────────────────────

def snapshot() -> dict[int, dict]:
    ps = ("Get-CimInstance Win32_Process | Select-Object ProcessId,ParentProcessId,Name,CommandLine "
          "| ConvertTo-Json -Compress")
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=60, creationflags=CREATE_NO_WINDOW)
    rows = json.loads(r.stdout or "[]")
    if isinstance(rows, dict):
        rows = [rows]
    return {int(x["ProcessId"]): {"ppid": int(x.get("ParentProcessId") or 0), "name": x.get("Name") or "",
                                  "cmd": x.get("CommandLine") or ""} for x in rows}


def listening_ports() -> dict[int, list[int]]:
    out: dict[int, list[int]] = {}
    for proto in ("TCP", "TCPv6"):
        r = subprocess.run(["netstat", "-ano", "-p", proto], capture_output=True, text=True, errors="replace",
                           timeout=30, creationflags=CREATE_NO_WINDOW)
        for port, pids in parse_netstat(r.stdout).items():
            out.setdefault(port, [])
            out[port] += [p for p in pids if p not in out[port]]
    return out


def kill(pid: int, why: str) -> None:
    r = subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, text=True, errors="replace",
                       creationflags=CREATE_NO_WINDOW)
    log(f"  taskkill /F /PID {pid} ({why}): {(r.stdout or r.stderr).strip() or r.returncode}")


def http(url: str, method: str = "GET", headers: dict | None = None, timeout: float = 5.0) -> tuple[int, str]:
    req = urllib.request.Request(url, method=method, headers=headers or {}, data=b"" if method == "POST" else None)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read(4000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception as e:  # noqa: BLE001  refused, timeout: the caller only needs "not up"
        return 0, str(e)


START_LOG = r"C:\Users\syzov\Scripts\falconscout-start.log"


def new_lines(path: Path, offset: int) -> list[str]:
    """The non-empty lines appended to `path` after byte `offset` (the launcher's own log, read only)."""
    try:
        with Path(path).open("rb") as f:
            if offset > Path(path).stat().st_size:
                offset = 0          # the launcher rotated its log (over 200 KB): read the fresh file whole
            f.seek(offset)
            data = f.read()
    except OSError:
        return []
    return [l.strip() for l in data.decode("utf-8", "replace").splitlines() if l.strip()]


PAGE_HOSTS = ("[::1]", "127.0.0.1")


def page_status(get=None) -> int:
    """HTTP status of the page server. vite preview listens on [::1]:5180 only (IPv6 localhost), so 127.0.0.1 alone
    reads "down" while the page serves (first button run, 2026-12-09: "page HTTP 0" on a working restart)."""
    get = get or http
    code = 0
    for host in PAGE_HOSTS:
        code, _ = get(f"http://{host}:{FRONTEND_PORT}/", timeout=5)
        if code == 200:
            return 200
    return code


def _token() -> str:
    t = os.environ.get("FALCON_ADMIN_TOKEN")
    if t:
        return t
    f = ROOT / f"admin_token.{BACKEND_PORT}.local.json"
    try:
        return json.loads(f.read_text(encoding="utf-8")).get("token") or ""
    except (OSError, ValueError):
        return ""


def _alive(pids: list[int]) -> list[int]:
    procs = snapshot()
    return [p for p in pids if p in procs]


def _describe(pid: int, procs: dict[int, dict]) -> str:
    p = procs.get(pid, {})
    return f"{pid} {p.get('name', '?')} :: {(p.get('cmd') or '')[:140]}"


# ── the run ───────────────────────────────────────────────────────────────────

def run() -> int:
    t0 = time.time()
    log("==== restart requested (Restart button) ====")
    procs, ports = snapshot(), listening_ports()
    bridge_before = ports.get(27184, [])
    log(f"CLI bridge :27184 pid(s) before: {bridge_before or 'not listening'} (never touched)")
    plan = plan_targets(procs, ports, os.getpid())
    for k in ("watchdogs", "server", "frontend"):
        log(f"{k}: " + ("; ".join(_describe(p, procs) for p in plan[k]) or "none"))
    if plan["dropped"]:
        log(f"kept out of the kill list (protected or this helper's own parents): {plan['dropped']}")
    if plan["errors"]:
        for e in plan["errors"]:
            log(f"STOP: {e}")
        log("restart aborted: nothing was stopped")
        return 2

    # 1. watchdogs, so nothing starts the backend again behind our back
    for pid in watchdog_kill_order(plan["watchdogs"], procs):
        kill(pid, "watchdog / its window")

    # 2. uvicorn: graceful first
    if plan["server"]:
        code, body = http(f"http://127.0.0.1:{BACKEND_PORT}/admin/shutdown", "POST",
                          {"X-Falcon-Admin-Token": _token()}, timeout=5)
        log(f"graceful stop: POST /admin/shutdown -> HTTP {code} {body[:120]}")
        deadline = time.time() + GRACE_SECONDS
        left = plan["server"]
        while time.time() < deadline:
            left = _alive(plan["server"])
            if not left:
                break
            time.sleep(1)
        if left:
            log(f"backend still running after {GRACE_SECONDS} s: forcing")
            for pid in sorted(left, reverse=True):
                kill(pid, "uvicorn / run_backend.py, forced after the grace period")
        else:
            log(f"backend exited gracefully after {time.time() - t0:.1f} s")

    # 3. vite preview (holds no state)
    for pid in sorted(plan["frontend"], reverse=True):
        kill(pid, "vite preview tree")

    # 4. wait for both ports to be free (the launcher starts only what is missing)
    deadline = time.time() + PORT_FREE_SECONDS
    while time.time() < deadline:
        p = listening_ports()
        if not p.get(BACKEND_PORT) and not p.get(FRONTEND_PORT):
            break
        time.sleep(1)
    p = listening_ports()
    log(f"ports after stopping: :8000 {p.get(BACKEND_PORT) or 'free'}, :5180 {p.get(FRONTEND_PORT) or 'free'}")

    # 5. start again, the standard way
    env = {**os.environ, "FALCON_NO_BROWSER": "1"}
    env.pop("FALCON_ADMIN_TOKEN", None)
    log(f"starting: {LAUNCHER.name} (FALCON_NO_BROWSER=1)")
    # The launcher's output goes to a FILE, never a pipe: the windows it opens with `start` inherit the handle, so a
    # pipe would never reach end-of-file and the helper would wait forever (seen on the first live run, 2026-12-09).
    out_path = log_path().with_name("restart-launcher.out")
    start_log = Path(START_LOG)
    start_from = start_log.stat().st_size if start_log.exists() else 0
    with out_path.open("w", encoding="utf-8", errors="replace") as out:
        proc = subprocess.Popen(["cmd", "/c", str(LAUNCHER)], cwd=str(ROOT), env=env, stdin=subprocess.DEVNULL,
                                stdout=out, stderr=subprocess.STDOUT, creationflags=CREATE_NO_WINDOW)
        try:
            code = proc.wait(timeout=UP_TIMEOUT_SECONDS)
            log(f"launcher exit code {code}")
        except subprocess.TimeoutExpired:
            log(f"launcher still waiting after {UP_TIMEOUT_SECONDS} s (left running)")
    # The launcher writes its own log (READ only here): copy this run's lines into restart.log.
    for line in new_lines(start_log, start_from) + new_lines(out_path, 0):
        log(f"  launcher: {line}")

    # 6. up?
    deadline = time.time() + UP_TIMEOUT_SECONDS
    hc = pc = 0
    while time.time() < deadline:
        hc, _ = http(f"http://127.0.0.1:{BACKEND_PORT}/health", timeout=10)
        pc = page_status()
        if hc == 200 and pc == 200:
            break
        time.sleep(2)
    ports = listening_ports()
    log(f"after: /health HTTP {hc}, page HTTP {pc}; :8000 pid {ports.get(BACKEND_PORT)}, "
        f":5180 pid {ports.get(FRONTEND_PORT)}, CLI bridge :27184 pid {ports.get(27184) or 'not listening'}"
        f" ({'unchanged' if ports.get(27184, []) == bridge_before else 'CHANGED'})")
    ok = hc == 200 and pc == 200
    log(f"==== restart {'finished' if ok else 'DID NOT FINISH'} in {time.time() - t0:.1f} s ====")
    return 0 if ok else 1


def spawn_worker(port: int) -> None:
    flags = 0x00000008 | 0x00000200 | 0x01000000      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | BREAKAWAY
    args = [sys.executable, str(Path(__file__).resolve()), "--stage", "run", "--port", str(port)]
    kw = dict(cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
              close_fds=True)
    try:
        p = subprocess.Popen(args, creationflags=flags, **kw)
    except OSError:
        p = subprocess.Popen(args, creationflags=flags & ~0x01000000, **kw)
    log(f"helper started (worker pid {p.pid}); this launcher copy exits now")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["spawn", "run", "plan"], default="run")
    ap.add_argument("--port", type=int, default=BACKEND_PORT)
    a = ap.parse_args()
    if a.port != BACKEND_PORT:
        log(f"refused: --port {a.port} is not the live backend's port {BACKEND_PORT}")
        return 2
    if a.stage == "spawn":
        spawn_worker(a.port)
        return 0
    if a.stage == "plan":            # dry run: print what WOULD be stopped, stop nothing
        procs, ports = snapshot(), listening_ports()
        plan = plan_targets(procs, ports, os.getpid())
        for k in ("watchdogs", "server", "frontend"):
            print(k)
            for p in plan[k]:
                print("   ", _describe(p, procs))
        print("protected:", plan["protected"], "dropped:", plan["dropped"], "errors:", plan["errors"])
        return 0
    time.sleep(1.5)                  # let the spawn copy (our parent) exit first
    try:
        return run()
    except Exception as exc:  # noqa: BLE001  the log is the only place anyone will look
        log(f"restart helper crashed: {exc!r}")
        return 3


if __name__ == "__main__":
    sys.exit(main())
