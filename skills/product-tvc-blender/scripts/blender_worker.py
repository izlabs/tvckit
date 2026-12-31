# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender: waits for jobs in out/worker and does them one by one. Started by run_blender.py.
Each script reopens its own .blend file, so one job leaves nothing behind for the next."""
import contextlib
import json
import os
import runpy
import sys
import time
import traceback
from pathlib import Path

ROOT = Path(os.environ["TVC_PROJECT"])
D = ROOT / "out" / "worker"
HERE = Path(__file__).resolve().parent
IDLE = float(os.environ.get("TVC_WORKER_IDLE", 20 * 60))
(D / "stop").unlink(missing_ok=True)
(D / "pid").write_text(str(os.getpid()))
BASE_PATH = list(sys.path)


def forget_modules():
    """Forget the skill's and the project's modules, so the next job reads freshly edited code."""
    for name, m in list(sys.modules.items()):
        f = getattr(m, "__file__", None)
        if f and name != "__main__" and (Path(f).is_relative_to(HERE) or Path(f).is_relative_to(ROOT)):
            del sys.modules[name]


def do(job):
    sys.argv = ["blender", "--", *job["args"]]
    sys.path[:] = [str(Path(job["script"]).parent), str(HERE), *BASE_PATH]
    forget_modules()
    code = 0
    with open(job["log"], "w", encoding="utf-8") as log, contextlib.redirect_stdout(log), contextlib.redirect_stderr(log):
        try:
            runpy.run_path(job["script"], run_name="__main__")
        except SystemExit as e:
            code = e.code if isinstance(e.code, int) else (1 if e.code else 0)
            if isinstance(e.code, str):
                print(e.code)
        except BaseException:
            traceback.print_exc()
            code = 1
    return code


last = time.time()
try:
    while time.time() - last < IDLE and not (D / "stop").exists():
        jobs = sorted(p for p in D.glob("*.json") if not p.name.endswith(".done.json"))
        if not jobs:
            time.sleep(.05)
            continue
        j = json.loads(jobs[0].read_text(encoding="utf-8"))
        jobs[0].unlink()
        t = time.time()
        code = do(j)
        tmp = D / (jobs[0].stem + ".part")
        tmp.write_text(json.dumps(dict(code=code, seconds=round(time.time() - t, 2))), encoding="utf-8")
        os.replace(tmp, D / (jobs[0].stem + ".done.json"))
        last = time.time()
finally:
    (D / "pid").unlink(missing_ok=True)
    (D / "stop").unlink(missing_ok=True)
