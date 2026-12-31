# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender: builds one shot from shots.py and renders its frames, skipping finished ones.
Usually called by render_film.py. By hand:
python run_blender.py [--warm] render_shots.py -- --shot A --frames 0,24,47 --mode still

The project's shots.py:
    from scene_kit import *
    SHOTS = {"A": (0, 47), "B": (48, 95)}          # first and last frame, numbered through the whole film
    GLASS = {"B"}                                  # shots with gems, glass or liquid: 8 bounces, noise .02
    SAMPLES = {"B": 48}                            # optional: shots whose close-up needs more than 20, for stills, estimate and final
    def build(shot, product):                      # room, lights, camera and keyframes of one shot
        ...                                        # product is the collection holding every part of the product
    def frame(shot, f):                            # optional: work to redo on each frame (images that change per frame...)
        ...

--out out/tryout: a folder of its own; frames that are finished there and still up to date are kept, --again renders them once more. Two versions to compare
need two folders.
--mode look: Workbench, the whole shot in seconds: composition, movement, crops, lettering, before any light is set.
--crop 900,300,1300,700: only that piece, at the final size and quality, in a fraction of the time (a 400 px square is 8% of a Full HD frame).
Pixels of the full frame; add --scale 3 to look three times closer. --frames 60-67 with a crop shows whether a glossy spot shimmers.
--cycles seed=1,use_light_tree=0 and --lock-camera: one change for one test, into out/test, to find out where a flicker comes from.
HOLD = {"D": (330, 359)} in shots.py: nothing at all moves in these frames. The first, middle and last are rendered; only if they are the same picture
is it kept for the frames between. Grain from finish.py keeps such a hold alive.
--timing 60 measures for render_film.py estimate instead of making the film: the card works for 60 s first, because a laptop card slows down once it is
hot, then the first, middle and last frame count, and more between two that differ.
Between two frames of a film out/pause is looked for (render_film.py pause), so that a test render can go first.
Every folder of frames gets a used-<shot>.json: fingerprints of all files the shot was made from, so nobody has to remember what is outdated."""
import argparse
import importlib.util
import json
import os
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scene_kit as K  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from tvc_common import approved, box, interlaced, parse_frames, pause_left, png_complete, result, script_args, sha, stale, write_whole  # noqa: E402

_read = set()


def _watch(event, args):
    """remember every file Python opens for reading: shots.py may load curves, simulations, tables"""
    if event == "open" and isinstance(args[0], (str, os.PathLike)) and not set(str(args[1] or "r")) & set("wax"):
        _read.add(str(args[0]))


sys.addaudithook(_watch)

# frame size relative to project.json, samples. still and full share settings, so an approved still is what the film looks like.
MODES = dict(look=(.5, 1), preview=(.5, 16), still=(1.0, 20), full=(1.0, 20))
_mod = _shot = None


def film():
    global _mod
    if _mod is None:
        f = K.CFG["root"] / "shots.py"
        if not f.exists():
            sys.exit("The project has no shots.py yet")
        sys.path.insert(0, str(K.CFG["root"]))
        spec = importlib.util.spec_from_file_location("project_shots", f)
        _mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(_mod)
    return _mod


def bake(sc):
    """frames are rendered out of order, so an unbaked simulation would never move"""
    caches = [q.point_cache for o in sc.objects for q in (*(q for q in o.modifiers if q.type in ("CLOTH", "SOFT_BODY")), *o.particle_systems)]
    caches += [sc.rigidbody_world.point_cache] if sc.rigidbody_world else []
    for c in caches:
        if not c.is_baked and (c.frame_start, c.frame_end) == (1, 250):     # untouched default: use the shot's own frames
            c.frame_start, c.frame_end = sc.frame_start, sc.frame_end
    if any(not c.is_baked for c in caches):
        bpy.ops.ptcache.bake_all(bake=True)


def prepare(shot, samples=20, scale=1.0, grey=False):
    global _shot
    m = film()
    if shot not in m.SHOTS:
        sys.exit(f"No shot {shot}. Available: {', '.join(m.SHOTS)}")
    _shot = shot
    product = K.open_product()
    glass = shot in getattr(m, "GLASS", ())
    w, h = (2 * round(q * scale / 2) for q in K.CFG["size"])        # video needs even sizes
    K.setup_render(samples, w, h, bounces=8 if glass else 4, noise=.02 if glass else .06)
    sc = bpy.context.scene
    sc.frame_start, sc.frame_end = m.SHOTS[shot]
    m.build(shot, product)
    K.pad_motion(*m.SHOTS[shot])
    sc.render.motion_blur_shutter = getattr(m, "SHUTTER", {}).get(shot, .5)         # .2 where lettering must stay readable through a jolt
    if sc.camera is None:
        sys.exit(f"build('{shot}') did not set a camera")
    if grey:
        K.override_all(K.clay(), keep_glow=True)
    bake(sc)
    miss = [i.name for i in bpy.data.images if i.source == "FILE" and not i.packed_file and not Path(bpy.path.abspath(i.filepath)).exists()]
    if miss:
        sys.exit(f"Missing image files, stopping before the render: {', '.join(miss)}")
    return m


def sources(out):
    """the files this shot is made of: the project's and the skill's modules, everything read so far, textures, and the product"""
    root, here, S = K.CFG["root"].resolve(), Path(__file__).resolve().parent, {}
    F = {root / "shots.py", root / "project.json", root / "out" / "product-key.json"} | {Path(p) for p in _read if Path(p).name != "pause"}
    F |= {Path(m.__file__) for m in list(sys.modules.values()) if getattr(m, "__file__", None)}
    F |= {Path(bpy.path.abspath(i.filepath)) for i in bpy.data.images if i.source == "FILE" and not i.packed_file}
    runs = {p.resolve().parent for p in F if p.name == "about.json"}
    for p in F:
        try:
            p = p.resolve()
            if p.is_relative_to(here):
                n = "skill/" + p.name if p.name in ("scene_kit.py", "motion_kit.py") else None
            elif p.is_relative_to(root) and p.is_file():
                n = p.relative_to(root).as_posix()
                if p.suffix == ".npy" and p.parent in runs:          # a simulation is hundreds of large files, written in one go: about.json stands for them all
                    n = None
                elif p.is_relative_to(out) or n.startswith(("out/logs", "out/worker", "out/started")) or n.startswith("out/") and p.suffix == ".png":
                    n = None
            else:
                n = None
        except (OSError, ValueError):
            continue
        if n:
            S[n] = p
    return S


def twins(p, q):
    """are two rendered frames the same picture, down to rounding"""
    A = []
    for x in (p, q):
        im = bpy.data.images.load(str(x), check_existing=False)
        im.colorspace_settings.name = "Non-Color"
        v = np.empty(len(im.pixels), np.float32)
        im.pixels.foreach_get(v)
        A.append(v)
        bpy.data.images.remove(im)
    return A[0].shape == A[1].shape and np.abs(A[0] - A[1]).max() < 2 / 255


def timing(first, last, extra, warm, shoot):
    """shoot(f) renders frame f and returns its seconds. Returns seconds of loading, {frame: seconds}, and how much slower the card became while it got hot"""
    ends = sorted({first, (first + last) // 2, last})
    load, T, cold, k, begun = shoot(first), {}, {}, 0, time.time()
    while k < len(ends) or time.time() - begun < warm:
        f = ends[(k + 1) % len(ends)]           # never the same frame twice in a row: that would leave out the work of moving on to the next
        T[f] = shoot(f)
        cold.setdefault(f, T[f])
        k += 1
    for f in sorted(set(extra) - set(T)):
        T[f] = shoot(f)
    while len(T) < 9:
        F = sorted(T)
        gap = [(max(T[a], T[b]) / min(T[a], T[b]), a, b) for a, b in zip(F, F[1:]) if b - a > 1]
        if not gap or max(gap)[0] < 1.25:
            break
        f = sum(max(gap)[1:]) // 2
        T[f] = shoot(f)
    return max(load - T[first], 0), T, sum(T[f] for f in ends) / sum(cold[f] for f in ends)


def set_frame(f):
    bpy.context.scene.frame_set(f)
    if hasattr(film(), "frame"):
        film().frame(_shot, f)
        bpy.context.view_layer.update()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--shot", required=True)
    p.add_argument("--frames", help="60 or 60-67 or 48-95:8 or 60,72,95; all, or left out: the whole shot")
    p.add_argument("--mode", choices=MODES, default="still")
    p.add_argument("--samples", type=int)
    p.add_argument("--scale", type=float, help="frame size relative to project.json")
    p.add_argument("--out", help="default: out/<mode>")
    p.add_argument("--grey", action="store_true", help="everything in grey, for placing lights")
    p.add_argument("--again", action="store_true", help="also re-render finished frames")
    p.add_argument("--crop", help="x0,y0,x1,y1 in pixels of the full frame; stills only")
    p.add_argument("--cycles", help="name=value,... settings of scene.cycles for one test")
    p.add_argument("--lock-camera", action="store_true", help="the camera stays where it is on the first frame asked for: does it still flicker?")
    p.add_argument("--timing", type=float, metavar="SECONDS", help="measure seconds per frame across the shot, after so many seconds of warming up; --frames: these as well")
    p.add_argument("--save-blend", help="save the shot to a .blend for collision checks or viewing, without rendering")
    a = p.parse_args(script_args())
    if (a.crop or a.cycles or a.lock_camera) and a.mode != "still":
        sys.exit("--crop, --cycles and --lock-camera are for stills; every shot of a film is rendered the same way")
    scale, samples = MODES[a.mode]
    if a.mode in ("still", "full"):
        samples = getattr(film(), "SAMPLES", {}).get(a.shot, samples)
        if a.samples and a.samples != samples:
            print(f"note: {a.samples} samples, but this shot has {samples} everywhere else. A number to keep goes into SAMPLES in shots.py", flush=True)
    scale, samples = a.scale or scale, a.samples or samples
    m = prepare(a.shot, samples, scale, a.grey)
    if a.save_blend:
        f = K.CFG["root"] / a.save_blend
        f.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(f), copy=True)
        result(f"saved shot {a.shot} to {a.save_blend}, nothing rendered")
        return
    first, last = m.SHOTS[a.shot]
    fr = parse_frames(a.frames) if a.frames and a.frames != "all" else list(range(first, last + 1))
    if min(fr) < first or max(fr) > last:
        sys.exit(f"Shot {a.shot} only has frames {first}-{last}")
    out = K.CFG["root"] / (a.out or ("out/test" if a.cycles or a.lock_camera else f"out/{a.mode}{'-grey' if a.grey else ''}{'-crop' if a.crop else ''}"))
    out.mkdir(parents=True, exist_ok=True)
    r = bpy.context.scene.render
    if a.mode == "look":
        K.draft_look()
    if a.lock_camera:
        set_frame(fr[0])
        cam = bpy.context.scene.camera
        M = cam.matrix_world.copy()
        for o in (cam, cam.data):
            o.animation_data_clear()
        cam.parent = None
        cam.constraints.clear()
        cam.matrix_world = M
    if a.crop:
        W, H = r.resolution_x, r.resolution_y
        x0, y0, x1, y1 = (round(q * scale) for q in box(a.crop))
        if x1 > W or y1 > H:
            sys.exit(f"--crop reaches outside the frame, which is {W}x{H}")
        r.use_border = r.use_crop_to_border = True      # a quarter pixel in, so that rounding cannot move the edge by one
        r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = (x0 + .25) / W, (x1 + .25) / W, (H - y1 + .25) / H, (H - y0 + .25) / H
    for kv in filter(None, (a.cycles or "").split(",")):
        k, _, v = kv.partition("=")
        old = getattr(bpy.context.scene.cycles, k)
        setattr(bpy.context.scene.cycles, k, type(old)(float(v)) if isinstance(old, (bool, int, float)) else v)
    # stills, look and grey images are always re-rendered because they are being adjusted; preview, full and whatever has a folder of its own (--out) go on where they stopped
    goes_on = a.mode in ("preview", "full") or a.mode == "still" and a.out and not (a.crop or a.cycles or a.lock_camera or a.grey)
    again = a.again or not goes_on
    new = stale(K.CFG["root"], out / f"used-{a.shot}.json") if goes_on else None
    film_folder, may_pause = (out.resolve() in [(K.CFG["root"] / "out" / q).resolve() for q in Q] for Q in (("preview", "full"), ("preview", "full", "sheet", "clip", "probe")))
    mine, known = set(), {}                             # in a folder for trying things: the frames that show the project of today, at this size and quality. Its record lists
    if goes_on and new == []:                           # them, because pictures from before an edit, a test with --cycles or a crop may lie there under the same numbers
        try:
            was = json.loads((out / f"used-{a.shot}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            was = {}
        if was.get("scale") == scale and was.get("samples") == samples:
            mine, known = set() if film_folder else set(was.get("frames", ())), was.get("files", {})
    seen = approved(K.CFG["root"], m.SHOTS)[0]
    todo = [f for f in sorted(interlaced(fr), key=lambda f: f not in seen) if again or not (film_folder or f in mine) or not png_complete(out / f"{f:04d}.png")]      # approved frames first
    rest = [f for f in range(first, last + 1) if f not in todo and png_complete(out / f"{f:04d}.png")]
    if new and rest and film_folder:            # one record per shot and folder: old and new frames must not share it
        sys.exit(f"{', '.join(new[:4])} changed since frames {rest[0]}-{rest[-1]} in out/{out.name} were rendered. The film itself is rendered with render_film.py, which compares first; to try something give another folder: --out out/test")
    old = [f for f in rest if goes_on and not film_folder and f not in mine]
    if old:
        print(f"note: frames {', '.join(map(str, old[:12]))}{' ...' if len(old) > 12 else ''} in {out.name} were made before {', '.join(new[:4]) + ' changed' if new else 'this, in another way or at another size'}. Do not compare them with these", flush=True)
    T, stamp, copied = [], dict(known), 0               # what only the finished frames have read stays in the record
    ha, hb = getattr(m, "HOLD", {}).get(a.shot, (0, -1)) if a.mode in ("preview", "full") else (0, -1)
    proof = [ha, (ha + hb) // 2, hb]
    proof = proof if hb - ha > 2 and set(proof) <= set(fr) else []
    todo = [f for f in todo if f in proof] + [f for f in todo if f not in proof]

    def note():
        for n, q in sources(out).items():       # the fingerprint from when the file was first used, also if it is edited meanwhile
            stamp.setdefault(n, sha(q))
        write_whole(out / f"used-{a.shot}.json", json.dumps(dict(files=stamp, samples=samples, scale=scale) | (dict(frames=sorted(mine)) if goes_on and not film_folder else {}), indent=0, sort_keys=True))

    def shoot(f):
        t = time.time()
        set_frame(f)
        if not T:
            note()
        tmp = out / f"tmp_{f:04d}.png"
        bpy.context.scene.render.filepath = str(tmp)
        bpy.ops.render.render(write_still=True)
        if not png_complete(tmp):
            sys.exit(f"Frame {f} was not written completely")
        os.replace(tmp, out / f"{f:04d}.png")
        if out.resolve() == (K.CFG["root"] / "out" / "still").resolve():
            try:
                at = json.loads((out / "where.json").read_text(encoding="utf-8"))
            except OSError:
                at = {}
            except ValueError:
                at = {}
                print("note: out/still/where.json could not be read and begins anew: older stills count as the film frame they are named after", flush=True)
            write_whole(out / "where.json", json.dumps(at | {str(f): [a.shot, f - first]}))
        T.append(time.time() - t)
        print(f"frame {f} {T[-1]:.2f} s", flush=True)
        if film_folder and len(T) > 1:                  # the first one contains loading the scene
            with open(out / "times.txt", "a") as q:
                q.write(f"{time.time():.0f} {a.shot} {f - first} {T[-1]:.2f}\n")
        if goes_on and not film_folder:
            mine.add(f)
            note()
        return T[-1]
    if a.timing is not None:
        load, each, heat = timing(first, last, parse_frames(a.frames) if a.frames else (), a.timing, shoot)
        note()
        print("TIMING " + json.dumps(dict(load=load, frames=each, heat=heat)), flush=True)
        result(f"shot {a.shot}: {min(each.values()):.1f} to {max(each.values()):.1f} s per frame, timed on {len(each)} frames, {samples} samples, {load:.0f} s of loading")
        return
    for f in todo:
        if may_pause and T and pause_left(K.CFG["root"]):
            note()
            result(f"shot {a.shot}: PAUSED after {len(T)} frames, render_film.py goes on when the pause is over")
            return
        if proof and ha < f < hb and f not in proof:
            if copied == 0:
                a0, *rest = (out / f"{q:04d}.png" for q in proof)
                copied = 1 if all(twins(a0, q) for q in rest) else -1
                print(f"HOLD frames {ha}-{hb}: " + ("first, middle and last are the same picture, it is kept for the frames between" if copied > 0 else "something moves, every frame is rendered"), flush=True)
            if copied > 0:
                shutil.copyfile(out / f"{ha:04d}.png", out / f"tmp_{f:04d}.png")
                os.replace(out / f"tmp_{f:04d}.png", out / f"{f:04d}.png")
                copied += 1
                mine.add(f)
                if f == todo[-1] and (T or not film_folder):          # only copies were left over from an interrupted run
                    note()
                continue
        shoot(f)
        if len(T) % 50 == 1 or f == todo[-1]:
            note()
    kept = max(copied - 1, 0)
    each = sorted(T[1:] or T)[len(T[1:] or T) // 2] if T else 0
    result(f"shot {a.shot}: rendered {len(T)}, {f'held {kept}, ' if kept else ''}skipped {len(fr) - len(todo)} finished frames, {each:.2f} s per frame, {samples} samples, in {out.name}")


if __name__ == "__main__":
    main()
