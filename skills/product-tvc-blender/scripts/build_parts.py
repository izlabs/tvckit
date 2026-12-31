# SPDX-License-Identifier: GPL-3.0-or-later
"""Build the product's parts, rebuilding only what really changed.
python build_parts.py [--force cap,body] [--list]

Each real component is one file, parts/<name>.py:

    DEPENDS = ["body"]                    # parts built first, when this one needs their rim or shape
    FILES = ["cameras.json"]              # data this part reads; changing the file rebuilds the part
    def build(ctx):                       # ctx.part("body") returns exactly what body.build returned
        ...                               # ctx.share(rim=...) lets other parts use the very same edge line
        return {"cap": mesh_tools.lathe(...), ...}      # object name -> mesh, mm

A part is rebuilt when its file changes, when data in FILES changes, or when the RESULT of a part it depends on changes.
Everything else comes from out/cache. parts/_*.py are shared helpers: changing one rebuilds every part that imports it."""
import argparse
import hashlib
import importlib.util
import pickle
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from mesh_tools import check_mesh  # noqa: E402
from tvc_common import load_project, result, write_whole  # noqa: E402


def digest(*items):
    h = hashlib.sha1()

    def add(x):
        if isinstance(x, np.ndarray):
            h.update(str((x.shape, x.dtype)).encode() + np.ascontiguousarray(x).tobytes())
        elif isinstance(x, dict):
            for k in sorted(x, key=str):
                h.update(str(k).encode())
                add(x[k])
        elif isinstance(x, (list, tuple)):
            h.update(f"[{len(x)}".encode())
            for q in x:
                add(q)
        elif isinstance(x, bytes):
            h.update(x)
        else:
            h.update(repr(x).encode())
    for i in items:
        add(i)
    return h.hexdigest()[:16]


class Ctx:
    def __init__(s, name, cfg, done, mod):
        s.name, s.cfg, s.root, s._done, s.shared, s._mod = name, cfg, cfg["root"], done, {}, mod

    def _declared(s, name, var):
        if name not in getattr(s._mod, var, []):
            sys.exit(f'parts/{s.name}.py reads "{name}" but does not list it: add "{name}" to {var}, otherwise the part keeps an outdated shape')

    def part(s, name):
        s._declared(name, "DEPENDS")
        return s._done[name]["objects"]

    def get(s, name, key):
        s._declared(name, "DEPENDS")
        return s._done[name]["shared"][key]

    def share(s, **k):
        s.shared.update(k)

    def cameras(s, file="cameras.json"):
        s._declared(file, "FILES")
        import camera_math
        return camera_math.load(s.root / file)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--force", default="")
    p.add_argument("--list", action="store_true")
    a = p.parse_args()
    cfg = load_project()
    root = cfg["root"]
    src = root / "parts"
    sys.path.insert(0, str(src))
    cache = root / "out" / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    files = {f.stem: f for f in sorted(src.glob("*.py")) if not f.stem.startswith("_")}
    if not files:
        sys.exit(f"No parts in {src} yet")
    force = set(filter(None, a.force.split(",")))
    if force - set(files):
        sys.exit(f"No such part: {', '.join(sorted(force - set(files)))}. Available: {', '.join(files)}")
    helpers = {f.stem: f.read_bytes() for f in src.glob("_*.py")}
    text = {n: f.read_bytes() for n, f in files.items()}
    for n in files:
        for d in files:
            if d != n and re.search(rb"(?m)^\s*(?:import|from)\s+" + re.escape(d.encode()) + rb"\b", text[n]):
                sys.exit(f"parts/{n}.py imports parts/{d}.py: list it in DEPENDS and use ctx.part or ctx.get, or move the shared code to parts/_name.py")

    def uses(code, seen=()):
        """every shared file the code imports, directly or through another"""
        out = set()
        for h in helpers:
            if h not in seen and re.search(rb"\b" + h.encode() + rb"\b", code):
                out |= {h} | uses(helpers[h], (*seen, h))
        return out

    mods, order = {}, []
    for n, f in files.items():
        spec = importlib.util.spec_from_file_location(f"part_{n}", f)
        mods[n] = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mods[n])

    def visit(n, path=()):
        if n in path:
            sys.exit("Parts depend on each other in a circle: " + " > ".join((*path, n)))
        if n in order:
            return
        for d in getattr(mods[n], "DEPENDS", []):
            if d not in files:
                sys.exit(f"{n} needs part {d} but there is no parts/{d}.py")
            visit(d, (*path, n))
        order.append(n)

    for n in files:
        visit(n)
    done, built, kept, warn = {}, [], [], []
    for n in order:
        m = mods[n]
        data = [(root / f).read_bytes() for f in getattr(m, "FILES", [])]
        key = digest(text[n], [helpers[h] for h in sorted(uses(text[n]))], data, [done[d]["out_key"] for d in getattr(m, "DEPENDS", [])])
        f = cache / f"{n}.pkl"
        try:
            old = pickle.loads(f.read_bytes()) if f.exists() else None
        except Exception:                       # half written when the last build was stopped: build it again
            old = None
        if old and old["key"] == key and n not in force:
            done[n] = old
            kept.append(n)
            warn += old.get("warn", [])
            continue
        if a.list:
            print(f"needs rebuilding: {n}")
            done[n] = old or dict(out_key="?", objects={}, shared={})
            built.append(n)
            continue
        t = time.time()
        ctx = Ctx(n, cfg, done, m)
        obj, mine = m.build(ctx), []
        if not obj:
            sys.exit(f"{n}.build returned no objects")
        for k, q in obj.items():
            if q.get("mi") is not None and (len(q["mi"]) != sum(map(len, q["f"])) or max(q["mi"]) >= len(q["mat"])):
                sys.exit(f"{n}.{k}: mi needs one material number per face, smaller than the number of materials")
            if not np.isfinite(q["v"]).all() or not len(q["v"]):
                sys.exit(f"{n}.{k}: empty mesh or broken coordinates")
            c = check_mesh(q)
            if c["nonmanifold"] or c["flipped"]:
                mine.append(f"{n}.{k}: {c['nonmanifold']} edges with more than two faces, {c['flipped']} edges whose two faces point opposite ways")
            if c["inside_out"]:
                mine.append(f"{n}.{k}: a closed solid whose faces all point inward; for lathe give the profile bottom to top along the outside, otherwise use flip")
        warn += mine
        done[n] = dict(key=key, out_key=digest(obj, ctx.shared), objects=obj, shared=ctx.shared, warn=mine)
        write_whole(f, pickle.dumps(done[n], 5))
        built.append(n)
        lo, hi = (np.array([fn(q["v"], axis=0) for q in obj.values()]) for fn in (np.min, np.max))
        print(f"built {n}: {time.time() - t:.1f} s, {sum(len(q['v']) for q in obj.values())} vertices, size {' x '.join(f'{x:.1f}' for x in hi.max(0) - lo.min(0))} mm")
    for w in warn:
        print("WARNING:", w)
    if a.list:
        result(f"{len(built)} parts need rebuilding, {len(kept)} unchanged")
        return
    gone = [f for f in cache.glob("*.pkl") if f.stem not in files]
    for f in gone:
        f.unlink()
    result(f"built {len(built)} part(s) ({', '.join(built) or 'none'}), kept {len(kept)} from before, {len(warn)} warnings. Next: run_blender.py assemble.py")


if __name__ == "__main__":
    main()
