# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs a script in Blender with a log, catches real failures, and allows only one Blender at a time.

    python run_blender.py match_render.py -- --photo front            open Blender, run, close
    python run_blender.py --warm match_render.py -- --photo front     use a Blender kept open in the background
    python run_blender.py --wait 30 match_render.py -- --photo front  wait up to 30 minutes while another Blender is running
    python run_blender.py --worker start|stop|status|kill            kill: closes a Blender that this project started and that outlived its call,
                                                                     for example because the call ran into somebody's time limit

Measured on an RTX 3060 6 GB with Blender 5.3.1, one 960x540 test still at 16 samples:
    20 MB file    fresh start 2.9 s per run, kept open 0.65 s
    733 MB file   fresh start 4.2 s per run, kept open 1.7 s, holding about 3.2 GB of RAM
So it saves 2 to 3 s per run: worth it while trying many stills, no help for rendering a film
(a film opens Blender only once per shot anyway). The kept-open Blender closes itself after 20 idle minutes.

A finished script must print 'RESULT: ...'. Without that line it counts as failed, even if Blender reports success."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
# leave no cache folders inside the skill, and let scripts kept in the project import scene_kit
CLEAN = ("--python-expr", f"import sys; sys.dont_write_bytecode = True; sys.path.insert(0, {str(HERE)!r})")
sys.path.insert(0, str(HERE))
from tvc_common import project_dir  # noqa: E402


def find_blender():
    """a Blender named on purpose must exist: silently using another version would change the pictures"""
    named = [("BLENDER_EXE", os.environ.get("BLENDER_EXE"))]
    try:
        named.append(('"blender" in project.json', json.loads((project_dir() / "project.json").read_text(encoding="utf-8-sig")).get("blender")))
    except SystemExit:
        pass
    for where, c in named:
        if c:
            if not Path(c).is_file():
                sys.exit(f"{where} names {c}, but there is no such file.")
            return str(c)
    cands = [shutil.which("blender")]
    if os.name == "nt":
        for d in ("C:/Program Files/Blender Foundation", "D:/Blender", "E:/Blender"):
            cands += sorted(map(str, Path(d).glob("**/blender.exe")), key=lambda q: [int(x) for x in re.findall(r"\d+", q)], reverse=True) if Path(d).exists() else []
    else:
        cands += ["/Applications/Blender.app/Contents/MacOS/Blender", "/usr/bin/blender"]
    for c in cands:
        if c and Path(c).exists():
            return str(c)
    sys.exit("Blender not found. Set BLENDER_EXE, or \"blender\" in project.json.")


def running_blenders():
    """PIDs of every Blender running on this machine."""
    if os.name == "nt":
        t = subprocess.run(["tasklist", "/FI", "IMAGENAME eq blender.exe", "/FO", "CSV", "/NH"], capture_output=True, text=True, errors="replace").stdout
        return [int(line.split('","')[1]) for line in t.splitlines() if line.lower().startswith('"blender.exe"')]
    if not shutil.which("pgrep"):
        sys.exit("The program pgrep is missing, install the package procps")
    t = subprocess.run(["pgrep", "-x", "-i", "blender"], capture_output=True, text=True).stdout
    dead = lambda x: subprocess.run(["ps", "-o", "stat=", "-p", x], capture_output=True, text=True).stdout.strip()[:1] == "Z"       # noqa: E731
    return [int(x) for x in t.split() if not dead(x)]          # one that has ended but that a container without an init process still lists is not running


def env_for(root):
    e = dict(os.environ, TVC_PROJECT=str(root), PYTHONUTF8="1", TVC_PYTHON=sys.executable)
    # a Blender config private to the project, so the user's own add-ons and settings cannot change the result
    e["BLENDER_USER_RESOURCES"] = str(root / "out" / "blender-user")
    Path(e["BLENDER_USER_RESOURCES"]).mkdir(parents=True, exist_ok=True)
    return e


def resolve(script):
    for p in (Path(script), HERE / script, project_dir() / script):
        if p.exists():
            return p.resolve()
    sys.exit(f"Script not found: {script}")


def tail_ok(log, code, quiet=False):
    text = Path(log).read_text(encoding="utf-8", errors="replace") if Path(log).exists() else ""
    lines = text.splitlines()
    done = [x for x in lines if "RESULT:" in x]        # a bake leaves its progress line open, so RESULT may not start a line
    if not quiet:
        keep = [x for x in lines if not x.startswith(("Blender ", "Read ", "Fra:", "Saved:", "Time:", "Info:")) and x.strip()]
        if len(keep) > 60:
            print(f"... {len(keep) - 60} earlier lines not shown, full log: {log}")
        print("\n".join(keep[-60:]))
    if code == 0 and done:
        return True
    if quiet:                                   # the cause, even for callers that keep the log to themselves
        print("\n".join([x for x in lines if x.strip()][-6:]))
    why = f"exit code {code}" if code else "the script printed no RESULT line, so it did not finish"
    print(f"FAILED: {why}. Full log: {log}")
    return False


# ---- the kept-open Blender
def wdir(root):
    d = root / "out" / "worker"
    d.mkdir(parents=True, exist_ok=True)
    return d


def worker_pid(root):
    f = wdir(root) / "pid"
    if f.exists():
        pid = int(f.read_text() or 0)
        if pid in running_blenders():
            return pid
        f.unlink()
    return None


def ours(pid, unknown=False):
    """was this Blender opened by this file? A number is given out again once a process has ended, so by now it may belong to the user's own window.
    unknown: the answer when the system does not tell, because PowerShell or ps is blocked"""
    c = ["powershell", "-NoProfile", "-Command", f"(Get-CimInstance Win32_Process -Filter 'ProcessId={pid}').CommandLine"] if os.name == "nt" else ["ps", "-ww", "-o", "command=", "-p", str(pid)]
    try:
        t = subprocess.run(c, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace").stdout
    except OSError:
        t = ""
    t = "".join(t.split())          # a long command line may arrive broken into several
    return "sys.dont_write_bytecode" in t if t else unknown


def started(root, pid=None, script=""):
    """the Blenders this project has started and that still run: {number: script}. With pid: remember one more"""
    f = root / "out" / "started.json"          # not in the folder of the background Blender, which takes every .json there for a job
    f.parent.mkdir(parents=True, exist_ok=True)
    try:
        had = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        had = {}
    now = running_blenders() if had else []
    had = {k: v for k, v in had.items() if int(k) in now and ours(k)} | ({str(pid): script} if pid else {})
    f.write_text(json.dumps(had), encoding="utf-8")
    return {int(k): v for k, v in had.items()}


def busy(root):
    """what to say when another Blender is in the way"""
    pids, own = running_blenders(), started(root)
    left = [p for p in pids if p in own]
    return f"Another Blender is running (PID {pids})." + (f" {', '.join(f'{p} runs {own[p]}' for p in left)}, started from this project. If nobody waits for it any more, close it: run_blender.py --worker kill" if left else " It was not started from this project and may be the user's own window with unsaved work: never close it, ask. One Blender runs at a time; --wait 30 waits for it.")


def wait_for_others(minutes, mine=()):
    """wait while another Blender runs. True when the machine is free"""
    if os.environ.get("TVC_ALLOW_PARALLEL"):
        return True
    t, told = time.time(), False
    while True:
        other = [p for p in running_blenders() if p not in mine]
        if not other:
            return True
        if time.time() - t >= minutes * 60:
            return False
        if not told:
            print(f"waiting for another Blender (PID {other}) to finish, at most {minutes:g} min", flush=True)
            told = True
        time.sleep(3)


def worker_start(root, wait=0):
    if (pid := worker_pid(root)) and ours(pid, unknown=True):
        return
    (wdir(root) / "pid").unlink(missing_ok=True)          # left behind when the computer went off, and the number belongs to another Blender by now
    other = [] if wait_for_others(wait) else running_blenders()
    if other:
        sys.exit(busy(root))
    d = wdir(root)
    for f in d.glob("*.js*"):
        f.unlink()
    flags = dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else dict(start_new_session=True)
    with open(d / "worker.log", "w", encoding="utf-8") as log:
        q = subprocess.Popen([find_blender(), "-b", *CLEAN, "--python", str(HERE / "blender_worker.py")], stdout=log, stderr=log, stdin=subprocess.DEVNULL, env=env_for(root), **flags)
    started(root, q.pid, "the background Blender (--warm)")
    for _ in range(300):
        if (d / "pid").exists():
            return
        time.sleep(.1)
    sys.exit(f"The background Blender did not start within 30 s, see {d / 'worker.log'}. Run the same command once without --warm")


def worker_stop(root):
    pid = worker_pid(root)
    if not pid or not ours(pid, unknown=True):          # an old number, by now somebody else's Blender
        return False
    (wdir(root) / "stop").write_text("")
    for _ in range(100):
        if pid not in running_blenders():
            return True
        time.sleep(.1)
    print(f"The background Blender (PID {pid}) is busy and will close when its job ends.")
    return False


def run_warm(script, args, root, timeout=3600, wait=0):
    worker_start(root, wait)
    d = wdir(root)
    name = f"{time.time():.3f}-{os.getpid()}"          # two calls in the same instant must not share a log
    done = d / f"{name}.done.json"
    tmp = d / f"{name}.tmp"
    tmp.write_text(json.dumps(dict(script=str(resolve(script)), args=args, log=str(d / f"{name}.log"))), encoding="utf-8")
    os.replace(tmp, d / f"{name}.json")
    t = time.time()
    while not done.exists():
        if time.time() - t > timeout or not worker_pid(root):
            print("FAILED: the background Blender closed or timed out. Run the same command once without --warm: that shows whether the script or the background Blender is at fault")
            return False
        time.sleep(.05)
    time.sleep(.02)
    r = json.loads(done.read_text(encoding="utf-8"))
    done.unlink()
    return tail_ok(d / f"{name}.log", r["code"])


def run(script, args, root=None, tries=1, quiet=False, wait=0, stall=0):
    """Open a fresh Blender. Returns True when the script reaches its RESULT line. wait: minutes to wait for another Blender.
    stall: seconds without a new log line after which Blender counts as hung and is closed (a driver that lost the graphics card never returns)"""
    root = root or project_dir()
    if worker_pid(root):
        worker_stop(root)
    if not os.environ.get("TVC_ALLOW_PARALLEL") and not wait_for_others(wait):
        print("FAILED: " + busy(root))
        return False
    s = resolve(script)
    exe, logs = find_blender(), root / "out" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    log = logs / f"{time.strftime('%m%d-%H%M%S')}-{s.stem}.log"
    for k in range(tries):
        with open(log, "w", encoding="utf-8") as f:
            f.write(f"{exe}\n")
            f.flush()
            q = subprocess.Popen([exe, "-b", "--python-exit-code", "1", *CLEAN, "--python", str(s), "--", *args], stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, env=env_for(root))
            started(root, q.pid, s.name)
            size, t = -1, time.time()
            while (code := q.poll()) is None:
                try:
                    q.wait(1 if stall else None)
                except subprocess.TimeoutExpired:
                    n = log.stat().st_size
                    if n != size:
                        size, t = n, time.time()
                    elif time.time() - t > stall and b"renders on the CPU" not in log.read_bytes():       # without a card there is no driver to lose, a frame may take this long
                        print(f"No sign of life from Blender for {stall:.0f} s: closing it")
                        q.kill()
        if tail_ok(log, code, quiet or k < tries - 1):
            return True
        if k < tries - 1:
            print(f"Retry {k + 2} of {tries}")
    return False


if __name__ == "__main__":
    a = sys.argv[1:]
    if not a or a[0] in ("-h", "--help"):
        print(__doc__)
        sys.exit(0)
    if a[0] == "--worker":
        root = project_dir()
        what = a[1] if len(a) > 1 else "status"
        if what == "start":
            worker_start(root)
        elif what == "stop":
            worker_stop(root)
        elif what == "kill":
            for pid, name in started(root).items():
                print(f"closing Blender {pid}, which runs {name}")
                subprocess.run(["taskkill", "/F", "/PID", str(pid)] if os.name == "nt" else ["kill", "-9", str(pid)], capture_output=True)
            time.sleep(.5)
        print("Background Blender:", worker_pid(root) or "not running")
        sys.exit(0)
    warm, wait = False, 0
    while a and a[0] in ("--warm", "--wait"):
        if a[0] == "--warm":
            warm, a = True, a[1:]
        else:
            wait, a = float(a[1]), a[2:]
    if not a:
        sys.exit("No script named")
    script, rest = a[0], a[1:]
    rest = rest[1:] if rest[:1] == ["--"] else rest
    ok = run_warm(script, rest, project_dir(), wait=wait) if warm else run(script, rest, wait=wait)
    sys.exit(0 if ok else 1)
