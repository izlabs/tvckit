# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests the toolset on this machine. Run it once at the start, and again after changing the machine or the Blender version.
python self_test.py [--quick] [--keep some/folder]

Builds a made-up sample bottle (nobody's product), runs it through every tool, and plants faults on purpose to see whether the tools report them.
--quick skips the parts that need Blender. --keep keeps the test folder so the images can be viewed.
A line that starts with SKIP names something that was not tested, and why, for example a package that is not installed. It is no fault."""
import argparse
import json
import os
import re
import shutil
import subprocess
import symtable
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.environ.setdefault("PYTHONDONTWRITEBYTECODE", "1")
os.environ.pop("TVC_PROJECT", None)          # the test works in its own folder, never in the project this variable names
sys.dont_write_bytecode = True
from importlib.util import find_spec  # noqa: E402

MISS = [m for m in ("numpy", "scipy", "cv2", "PIL") if find_spec(m) is None]
if MISS:          # said here, because the imports below would end in a traceback
    print(f"FAIL  Python packages: missing {MISS}, install: {sys.executable} -m pip install numpy scipy opencv-python pillow shapely")
    sys.exit("RESULT: packages missing, nothing more could be tested")
import numpy as np  # noqa: E402
from camera_math import Cam, look  # noqa: E402
from tvc_common import imread, png_complete, result  # noqa: E402

BODY = '''FILES = []
import numpy as np
from mesh_tools import lathe, smooth_curve
R = {r}
def build(ctx):
    out = smooth_curve([(R-2, 0), (R, 3), (R, 60), (R-3, 80), (14, 95), (13, 104)], 120)
    ins = out[::-1] - [1.6, 0]; ins[:, 1] = np.maximum(ins[:, 1], 2)
    ctx.share(rim=out[-1])
    return dict(body=lathe(np.vstack([[0, 0], out, ins, [0, 2]]), "plastic", 96), )
'''
CAP = '''DEPENDS = ["body"]
import _shared
from mesh_tools import lathe
def build(ctx):
    r, z = ctx.get("body", "rim")
    return dict(cap=lathe([(0, z+.3), (r+2, z+.3), (r+2, z+16), (0, z+16)], "metal", 96, sharp=40, bevel=(.5, 3)))
'''
RING = '''import numpy as np
from mesh_tools import tube
def build(ctx):
    a = np.linspace(0, 2*np.pi, 80, endpoint=False)
    return dict(ring=tube(np.c_[{x}+9*np.cos(a), 0*a, 70+9*np.sin(a)], 1.2, "metal", 16, closed=True))
'''
MATS = '''from scene_kit import CFG, bpy, material, srgb
def make(n):
    if n == "plastic":
        m = material(n, srgb("#3f6f64"), .45, vary=.08); t = m.node_tree.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(str(CFG["root"] / "textures/label.png"))
        m.node_tree.links.new(t.outputs[0], m.node_tree.nodes["Principled BSDF"].inputs["Base Color"]); return m
    if n == "metal": return material(n, srgb("#c9c4b8"), .22, 1.0, vary=.05)
'''
SHOTS = '''from scene_kit import *
SHOTS = {"A": (0, 7), "B": (8, 15)}
LATER = {"A-B"}
REAL = {"A": ["photos/front.png", "photos/angled.png"], "B": "none: a test"}
def build(shot, product):
    ctr, rad, lo, hi = bounds(product.objects)
    p = backdrop(material("backdrop", srgb("#8d8478"), .8, vary=.05), floor=lo.z)
    area("key", ctr + Vector((-.3, -.2, .4)), ctr, .3, 6, (1, .95, .9)); area("rim", ctr + Vector((.35, .3, .2)), ctr, .15, 3)
    world((.5, .6, .8), .05); cam = Camera(85, 11); a, b = SHOTS[shot]
    if shot == "A": cam.orbit(a, ctr, 0, 6, cam.dist_for(.3)); cam.orbit(b, ctr, 14, 8, cam.dist_for(.26))
    else:
        cam.orbit(a, ctr, 50, 12, cam.dist_for(.2)); cam.orbit(b, ctr, 44, 12, cam.dist_for(.2))
        n = product.objects["cap"]; z = n.location.copy(); key(n, a, z + Vector((0, 0, .03))); key(n, b, z - Vector((0, 0, mm({sink}))))
'''
FINISH = '''from finish_kit import *
def post(a, f, total):
    a = grain(vignette(glow(a)), f)
    return line(a, f, "Thử", "{font}", 60, .3, .2, 0, 15, fade=4, role="small", final=True)
'''
MUSIC = '''from music_kit import *
m = Mix(16/24, 120)
m.add(pad((50, 57, 65), .6, .1, .2), 0, .3, wet=.4); m.add(thud(60), m.frame(8), .6); m.write("out/music.wav", room=.5, fade=.1)
'''
KIT2 = '''import json
import bpy
from motion_kit import *
from scene_kit import *
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
bpy.ops.mesh.primitive_cube_add(size=.02); o = bpy.context.object
key(o, 10, loc=(0, 0, 0)); key(o, 20, loc=(.1, 0, 0))
at = lambda f: next(c for c in fcurves()).evaluate(f)
a = [at(f) for f in (10, 13, 17, 20)]; n = pad_motion(10, 20); b = [at(f) for f in (10, 13, 17, 20)]
pad = [at(10) - at(9), at(21) - at(20), max(abs(x - y) for x, y in zip(a, b))]
bpy.data.objects.remove(o)
print("KIT2", json.dumps(pad))
'''
KIT3 = '''import json
import bpy
from scene_kit import *
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
setup_render(64, 64, 64, view="Standard")
bpy.ops.mesh.primitive_plane_add(size=4); p = bpy.context.object; p.data.materials.append(material("grey", (.18, .18, .18, 1), 1.0, Specular_IOR_Level=0))
area("key", (0, 0, 1.3), (0, 0, 0), .4)
c = bpy.data.cameras.new("c"); c.lens = 400; c = link(bpy.data.objects.new("c", c)); c.location = (0, .9, 3); c.rotation_euler = aim((0, .9, 3), (0, 0, 0)).to_euler(); sc.camera = c
sc.render.filepath = str(CFG["root"] / "out/grey.png"); bpy.ops.render.render(write_still=True)
q = Quaternion((0, 0, 1), 2.0); key(p, 1, quat=q); key(p, 9, quat=-q); sc.frame_set(5); turn = p.matrix_world.to_quaternion().rotation_difference(q).angle
bpy.ops.mesh.primitive_grid_add(x_subdivisions=20, y_subdivisions=20, size=1); g = bpy.context.object
w = g.modifiers.new("wave", "WAVE"); w.height, w.time_offset = .2, -40
at = lambda: np.array([v.co.z for v in g.evaluated_get(bpy.context.evaluated_depsgraph_get()).data.vertices])
save_motion(g, "data/wave.pc2", 0, 8); sc.frame_set(3, subframe=.5); a = at()
g.modifiers.clear(); play_motion(g, "data/wave.pc2", 0); sc.frame_set(3, subframe=.5); b = at()
print("KIT3", json.dumps([turn, float(np.ptp(a)), float(abs(a - b).max())]))
print("RESULT: ok")
'''
BOXPART = '''import json
import numpy as np
from mesh_tools import carton, lathe
FILES = ["box.json"]
def build(ctx):
    nut = lambda a: lathe([(0, -a), (6, -a*.8), (8, 0), (6, a*.8), (0, a)], "nut", 24, library=True, attr={"depth": np.linspace(0, 1, 120)})
    return carton(json.loads((ctx.root / "box.json").read_text())) | {"nut_a": nut(6), "nut_b": nut(8), "nut_c": nut(10), "nut_d": nut(7)}
'''
BOXMATS = '''from scene_kit import material, printed, srgb
def make(n):
    if n == "carton_front": return printed("front")
    if n == "nut": return material(n, srgb("#b5793c"), .5)
    return material(n, srgb("#f0eee8"), .5)
'''
BOXSHOTS = '''from scene_kit import *
SHOTS = {"A": (0, 11)}
def build(shot, product):
    global H, C
    C = empty("carrier")
    for o in list(product.objects): o.parent = C
    H = pile_up(parent=C)
    backdrop(material("backdrop", srgb("#5a6b7a"), .8)); area("key", (-.3, -.4, .5), (0, 0, .05), .3, 8); world((.6, .7, .8), .2)
    cam = Camera(85, 11); cam.orbit(0, (0, 0, .05), 20, 25, cam.dist_for(.2)); cam.orbit(11, (0, 0, .05), 26, 25, cam.dist_for(.2))
    key(C, 0, loc=(0, 0, 0)); key(C, 5, loc=(0, 0, .02)); key(C, 11, loc=(0, 0, 0))
    if {fault}:
        H["objects"][0].parent = None; o = H["objects"][1]; z = o.location.copy()
        for f in range(12): key(o, f, loc=z + Vector((.03 * (f >= 8), 0, 0)))
'''
GRAINS = '''import bpy
import numpy as np
from scene_kit import link, mm
def cloud(name, n, material, size):
    me = bpy.data.meshes.new(name); me.vertices.add(n)
    for k, kind in (("rad", "FLOAT"), ("velocity", "FLOAT_VECTOR")): me.attributes.new(k, kind, "POINT")
    me.attributes["rad"].data.foreach_set("value", np.full(n, size[0] * mm(1), np.float32)); return link(bpy.data.objects.new(name, me))
def set_cloud(o, p, v=None):
    o.data.vertices.foreach_set("co", (np.asarray(p) * mm(1)).astype(np.float32).ravel()); o.data.update()
def loose(xy, r, t, lift, keep):
    u = np.clip((np.asarray(t) * 24 - 8) / 8, 0, 1)[:, None]
    return np.stack([xy[:, 0] + 5 * u, xy[:, 1] + 0 * u, r + 40 * u * (1 - u)], -1), np.tile([1.0, 0, 0, 0], (len(u), len(xy), 1))
'''
CRUMBS = '''from scene_kit import *
from motion_kit import *
from grains import *
SHOTS = {"A": (0, 23), "B": (24, 35)}
FAULT = {fault}
beat = lambda t: 6 * float(np.exp(-t / .06) * np.sin(2 * np.pi * 9 * t)) if t > 0 else 0.0
rng = np.random.default_rng(5); a = rng.uniform(0, 6.28, 60); XY = np.c_[np.cos(a), np.sin(a)] * rng.uniform(75, 120, 60)[:, None]; R = np.r_[np.full(10, 4.0), np.full(50, 2.5)]
T = np.arange(37) / 24; P, Q = loose(XY, R, T, lambda t: beat(t - 8 / 24), keep=lambda x, y: np.hypot(x, y) > 66)
if FAULT: P[9:, :, :2] = P[0, :, :2] + [20, 0]; P[:, :, 2] = R; P[24:, :, 1] += 31
def build(shot, product):
    backdrop(material("backdrop", srgb("#5a6b7a"), .8)); area("key", (-.3, -.4, .5), (0, 0, .05), .3, 8); world((.6, .7, .8), .2); m = material("crumb", srgb("#c08040"))
    for i in range(10):
        bpy.ops.mesh.primitive_cube_add(size=mm(8)); o = bpy.context.object; o.name = f"crumb_{i}"; o.data.materials.append(m)
        for f in range(37): key(o, f, loc=Vector(P[f, i]) * mm(1), quat=Quaternion(Q[f, i]))
    cloud("grains", 50, m, size=(2.5, 2.5)); cam = Camera(85, 11); f0, f1 = SHOTS[shot]; far = {"A": .5, "B": .3}[shot]
    cam.orbit(f0, (0, 0, .03), 20, 30, cam.dist_for(far)); cam.orbit(f1, (0, 0, .03), 26, 30, cam.dist_for(far))
def frame(shot, f):
    set_cloud(bpy.data.objects["grains"], P[f, 10:], (P[f + 1, 10:] - P[f, 10:]) * 24)
'''
KIT = '''import json
import bpy
import check_collisions as C
import render_shots
from scene_kit import *
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
cam = Camera(85, 11); cam.orbit(0, (0, 0, 0), 0, 0, 1); cam.orbit(20, (0, 0, 0), 120, 0, 1)
R = []
for f in range(21):
    sc.frame_set(f); R.append(cam.o.matrix_world.translation.length)
sc.render.resolution_x, sc.render.resolution_y = 1080, 1920
wide = 2 * max(abs(c.x / c.z) for c in cam.d.view_frame(scene=sc)) * cam.dist_for(.3)
floor = backdrop(material("b"))
def solid(z):
    bpy.ops.mesh.primitive_cylinder_add(radius=.03, depth=.1, location=(0, 0, .05 + z)); return bpy.context.object
low, up, fall = solid(-.005), solid(.001), solid(.6)
dg = bpy.context.evaluated_depsgraph_get(); G = [C.Geo(o, dg) for o in (low, up, floor)]
sunk, clear = C.cross(G[0], G[2]), C.cross(G[1], G[2])
bpy.context.view_layer.objects.active = fall; bpy.ops.rigidbody.world_add(); bpy.ops.rigidbody.object_add()
sc.frame_start, sc.frame_end = 24, 40; render_shots.bake(sc)
sc.frame_set(40); drop = .65 - fall.matrix_world.translation.z
print("KIT", json.dumps([min(R), max(R), wide, (sunk or 0) * 1000, (clear or 0) * 1000, drop]))
print("RESULT: ok")
'''
CANPART = '''from mesh_tools import lathe
def build(ctx):
    return dict(can=lathe([(0, 0), (30, 0), (30, 120), (0, 120)], "print", 96, sharp=40))
'''
CANMATS = '''from scene_kit import matte_print, material, srgb
def make(n):
    if n == "print": return matte_print(n, srgb("#b01018"))
    if n == "stone": return material(n, srgb("#8a8580"), .6)
'''
CANSHOTS = '''from scene_kit import *
SHOTS = {"A": (0, 23), "B": (24, 35)}
POP = {pop}
def build(shot, product):
    bpy.ops.mesh.primitive_cube_add(size=mm(300), location=(0, 0, -mm(150))); s = bpy.context.object; s.name = "stone"; s.data.materials.append(stored("stone"))
    area("key", (-.3, -.4, .5), (0, 0, .05), .3, 8); world((.6, .7, .8), .3)
    if POP and shot == "A":
        bpy.ops.mesh.primitive_uv_sphere_add(radius=mm(18), location=(mm(70), -mm(20), mm(40))); o = bpy.context.object; o.name = "lemon"
        for f, h in ((0, True), (11, True), (12, False)): o.hide_render = h; o.keyframe_insert("hide_render", frame=f)
    cam = Camera(85, 11); cam.orbit(0, (0, 0, .07), 10, 12, cam.dist_for(.3)); cam.orbit(35, (0, 0, .07), 16, 12, cam.dist_for(.3))
'''
WISP = '''import json
from pathlib import Path
import numpy as np
from tvc_common import imwrite
y, x = np.mgrid[:320, :180]
def wisp(shot, frames=range(12)):
    for q in Path("out").glob("steam/*.png"): q.unlink()
    for f in frames: imwrite(f"out/steam/{shot}-{f:04d}.png", (np.exp(-((x - 128) ** 2 + (y - 160) ** 2) / 200) * 30000).astype(np.uint16))
    Path(f"out/steam/{shot}.json").write_text(json.dumps(json.loads(Path(f"out/view/{shot}.json").read_text()) | dict(first=0, last=11, trial=len(frames) < 12)))
'''
ok_all, T0 = [], time.time()


def step(name, good, info=""):
    ok_all.append(bool(good))
    print(f"{'PASS' if good else 'FAIL'}  {name}{': ' + str(info) if info else ''}   [{time.time() - T0:.0f} s]", flush=True)
    return good


def grains(project):
    """writes the loose grains that the test shots use"""
    (project / "grains.py").write_text(GRAINS, encoding="utf-8")


def py(script, *args, cwd=None, fail=False):
    p = subprocess.run([sys.executable, "-X", "utf8", str(HERE / script), *map(str, args)], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONPATH=str(HERE)))
    good = p.returncode == 0 and "RESULT" in p.stdout
    if good == fail:
        print(p.stdout[-1500:], p.stderr[-1500:])
    return good, p.stdout + p.stderr


def any_font(names=("segoeui.ttf", "Arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf", "NotoSans-Regular.ttf")):
    """a clean typeface with Vietnamese letters that this computer has"""
    from finish_kit import font_path
    for n in names:
        try:
            font_path(n)
            return n
        except SystemExit:
            pass
    sys.exit("No typeface found to test with. Install DejaVu Sans, or put a .ttf file into your fonts folder")


def bl(script, *args, cwd=None, warm=False, fail=False):
    return py("run_blender.py", *(["--warm"] if warm else []), script, "--", *args, cwd=cwd, fail=fail)


def last(t):
    return next((x for x in reversed(t.splitlines()) if x.startswith("RESULT")), "")


def cameras():
    """5 fake photos of points with known positions, clicked with a random error below 1 pixel"""
    rng = np.random.default_rng(3)
    X = rng.uniform([-40, -25, 0], [40, 25, 120], (20, 3))
    X[:3] = (-31, -20, 0), (31, -20, 0), (0, 0, 118)
    ph, pts = {}, {f"p{i}": {} for i in range(20)}
    for n, az, el, ro, mm, model in (("a", 0, 5, 0, 85, "persp"), ("b", 42, 22, 3, 70, "persp"), ("c", -60, 30, -8, 100, "persp"), ("d", 180, 8, 0, 85, "ortho"), ("e", 15, 80, 0, 85, "persp")):
        R = look(az, el, ro)
        f = 6.0 if model == "ortho" else mm / 36 * 1200
        c = Cam(dict(R=R, t=R @ -np.array([0, 0, 60.0]) + [0, 0, f * 150 / 900], f=f, center=[600, 600], size=[1200, 1200], model=model))
        for i in range(20):
            if i < 3 and n in "ab" or rng.random() < .8:
                pts[f"p{i}"][n] = (c.proj(X[i]) + rng.normal(0, .6, 2)).tolist()
        ph[n] = dict(size=[1200, 1200], az=az + 12, el=el - 8, roll=ro + 4, model=model)
    return X, dict(photos=ph, points={k: v for k, v in pts.items() if len(v) > 1}, constraints=dict(distance=[["p0", "p1", 62.0]]), check_distance=[["p0", "p2", float(np.linalg.norm(X[0] - X[2]))]])


def test_round(d):
    """a bottle drawn as plain grey silhouettes: circles and outlines alone must give back its cameras and its profile"""
    import cv2
    from fit_profile import shape_line
    from tvc_common import imwrite
    z = np.array([0, .6, 2, 5, 30, 60, 78, 86, 92, 97, 101, 110, 120.0])
    r = np.array([26, 28.2, 29.6, 30, 30, 30, 29.6, 27, 22, 16.5, 14, 13, 13.0])
    q = d / "round"
    (q / "photos").mkdir(parents=True)
    (q / "project.json").write_text("{}")
    rng = np.random.default_rng(5)
    a = np.linspace(0, 2 * np.pi, 13)[:-1]
    ring = lambda R, h: np.c_[R * np.cos(a), R * np.sin(a), 0 * a + h]
    marks = {"label_a": (-18, -24, 30), "label_b": (18, -24, 30), "label_c": (18, -24, 62), "label_d": (-18, -24, 62), "side": (30, 0, 45)}
    ph, pts, rim, true = {}, {k: {} for k in marks}, {}, {}
    for n, az, el, mm in (("front", 0, 5, 85), ("right", 50, 12, 70), ("left", -40, 25, 85), ("back", 172, 8, 100)):
        R = look(az, el)
        c = Cam(dict(R=R, t=R @ -np.array([0, 0, 60.0]) + [0, 0, mm * 5.6], f=mm / 36 * 1200, center=[600, 600], size=[1200, 1200], model="persp"))
        im = np.full((1200, 1200, 3), 255, np.uint8)
        cv2.drawContours(im, shape_line(c, r, z, c.size), -1, (120, 130, 140), -1)
        imwrite(q / "photos" / f"{n}.png", cv2.GaussianBlur(im, (0, 0), .7))
        true[n], ph[n] = c, dict(file=f"photos/{n}.png", az=az + 9 * (-1) ** len(ph), el=el + 6)
        rim[n] = (c.proj(ring(13, 120))[[0, 2, 4, 6, 8, 10]] + rng.normal(0, .5, (6, 2))).tolist()
        for k, X in marks.items():
            if (np.array(X[:2]) @ (c.C[:2])) > 0:
                pts[k][n] = (c.proj(np.array(X, float)) + rng.normal(0, .5, 2)).tolist()
    (q / "landmarks.json").write_text(json.dumps(dict(photos=ph, points=pts, circles=dict(rim=dict(diameter=26, top=120, clicks=rim)))))
    good, _ = py("solve_cameras.py", cwd=q)
    good2, t = py("fit_profile.py", "--bottom", "0", "--top", "119", "--hold-bottom", cwd=q) if good else (False, "")
    if not good2:
        return step("round products: cameras and profile from outlines", False, last(t))
    P = np.array(json.loads((q / "profile.json").read_text())["profile"])
    m = (P[:, 1] > 5) & (P[:, 1] < 115)
    e = np.abs(P[m, 0] - np.interp(P[m, 1], z, r))
    from camera_math import load
    got, _ = load(q / "cameras.json")
    X = np.vstack([ring(30, 5), ring(13, 115)])
    turn = [np.array([[np.cos(w), -np.sin(w), 0], [np.sin(w), np.cos(w), 0], [0, 0, 1]]) for w in np.radians(np.arange(-15, 15, .25))]
    off = min(np.median([np.linalg.norm(true[n].proj(X) - got[n].proj(X @ Z.T), axis=1) for n in true]) for Z in turn)
    step("round products: cameras and profile from outlines", np.median(e) < .4 and off < 4, f"radius off by a median of {np.median(e):.2f} mm, views by {off:.1f} px")


def fake_carton(q):
    """two photos of a tapered printed carton, drawn from known cameras: uneven light, and a sticker over the print in one of them"""
    import cv2
    from fit_box import corners
    from tvc_common import imwrite
    b = dict(width_top=70.0, width_base=54.0, depth_top=62.0, depth_base=48.0, height=110.0, dip=0.0, bulge=0.0)
    (q / "photos").mkdir(parents=True)
    (q / "project.json").write_text("{}")
    C, L = corners(b), float(np.hypot(110, 7))
    art = np.full((round(L * 10), 700, 3), 245, np.uint8)
    cv2.putText(art, "Nuts", (120, 420), cv2.FONT_HERSHEY_DUPLEX, 5.2, (30, 26, 24), 34, cv2.LINE_AA)
    cv2.circle(art, (350, 700), 120, (40, 30, 205), -1, cv2.LINE_AA)
    cv2.circle(art, (350, 700), 55, (245, 245, 245), -1, cv2.LINE_AA)
    flat = np.float32([[0, 0], [700, 0], [620, L * 10], [80, L * 10]])
    ph, rng = {}, np.random.default_rng(2)
    for n, az, el, mm in (("angled", -28, 20, 85), ("front", 3, 6, 85)):
        R, f = look(az, el), mm / 36 * 1400
        c = Cam(dict(R=R, t=R @ -np.array([0, 0, 55.0]) + [0, 0, f * 110 / 900], f=f, center=[700, 700], size=[1400, 1400], model="persp"))
        im = np.full((1400, 1400, 3), 120, np.uint8)
        side = np.float32([c.proj(C[k]) for k in (("FTR", "BTR", "BBR", "FBR") if c.C[0] > 0 else ("BTL", "FTL", "FBL", "BBL"))])
        cv2.fillConvexPoly(im, np.int32(np.round(side)), (60, 50, 190), cv2.LINE_AA)
        at = np.float32([c.proj(C[k]) for k in ("FTL", "FTR", "FBR", "FBL")])
        M = cv2.getPerspectiveTransform(flat, at)
        on = cv2.warpPerspective(np.full(art.shape[:2], 255, np.uint8), M, (1400, 1400))
        on = cv2.bitwise_and(on, cv2.fillConvexPoly(np.zeros((1400, 1400), np.uint8), np.int32(np.round(at)), 255))
        im = np.where(on[..., None] > 127, cv2.warpPerspective(art, M, (1400, 1400), flags=cv2.INTER_AREA), im).astype(np.float32)
        im *= np.linspace(.62, 1.0, 1400)[None, :, None] if n == "front" else np.linspace(1.0, .7, 1400)[:, None, None]
        if n == "front":
            cv2.circle(im, tuple(int(v) for v in c.proj(np.array([-24.0, -28.5, 74.0]))), 60, (20, 170, 40), -1, cv2.LINE_AA)
        imwrite(q / "photos" / f"{n}.png", np.clip(cv2.GaussianBlur(im, (0, 0), .8) + rng.normal(0, 1.5, im.shape), 0, 255).astype(np.uint8))
        keep = [k for k in C if k != "FTM" and (k[0] == "F" or (k[2] == "R") == (c.C[0] > 0)) and not (k[0] == "B" and n == "front")]
        ph[n] = dict(file=f"photos/{n}.png", az=az + 9, el=el - 5, points={k: (c.proj(C[k]) + rng.normal(0, .5, 2)).tolist() for k in keep})
    (q / "box_clicks.json").write_text(json.dumps(dict(known=dict(height=110), photos=ph)))
    return b, art


def test_carton(d):
    import cv2
    from tvc_common import imwrite
    q = d / "carton"
    b, art = fake_carton(q)
    g, t = py("fit_box.py", cwd=q)
    e = max(abs(json.loads((q / "box.json").read_text())[k] - b[k]) for k in list(b)[:5]) if g else 99
    step("finds the size of a tapered carton from clicked corners", e < 2.0, f"off by at most {e:.1f} mm on a 110 mm carton")
    g, t = py("flatten_label.py", "front", "--box", "front", "--inks", "black:#181a1e,red:#cd1e28", "--hide", "front:3,12,24,52", "--px-per-mm", 10, cwd=q) if g else (False, "")
    if not g:
        return step("takes printing off two photos", False, last(t))
    A = imread(q / "tex/front_ink.png")
    want = [cv2.resize((np.abs(art.astype(int) - c).sum(-1) < 160).astype(np.uint8), (A.shape[1], A.shape[0])) > 0 for c in ((30, 26, 24), (40, 30, 205))]
    got = [A[..., 2] > 127, A[..., 1] > 127]
    r = []
    for w, x in zip(want, got):         # both prints were placed by clicks, so allow half a millimeter of shift
        r.append(max(float((np.roll(x, (i, j), (0, 1)) & w)[30:-30, 90:-90].sum() / max((np.roll(x, (i, j), (0, 1)) | w)[30:-30, 90:-90].sum(), 1)) for i in range(-8, 9, 2) for j in range(-8, 9, 2)))
    step("takes printing off two photos, without the sticker", min(r) > .82, "overlap with the true print: " + ", ".join(f"{v:.0%}" for v in r))
    tag = np.full((1200, 800, 3), 245, np.uint8)
    for i in range(5):
        cv2.putText(tag, "Nuts nuts", (60, 150 + 160 * i), cv2.FONT_HERSHEY_DUPLEX, 3.6, (30, 26, 24), 12, cv2.LINE_AA)
    tag[950:] = (30, 26, 24)
    im = np.full((1300, 900, 3), 110, np.float32)
    im[50:1250, 50:850] = tag * np.linspace(1, .32, 800)[None, :, None]
    imwrite(q / "photos/tag.png", np.clip(cv2.GaussianBlur(im, (0, 0), .9) + np.random.default_rng(3).normal(0, 1.2, im.shape), 0, 255).astype(np.uint8))
    g, t = py("flatten_label.py", "tag", "--quad", "50,50 850,50 850,1250 50,1250", "--mm", "80x120", "--photo", "photos/tag.png", "--px-per-mm", 8, cwd=q)
    k = imread(q / "tex/tag_print.png").mean(-1) if g else np.zeros((960, 640))
    k = [float(np.median(v)) for v in (k[8:40, 590:630], k[800:940, 10:80], k[800:940, 560:630])]
    step("a label lit from one side comes out even, its black band stays black", g and k[0] > 220 and max(k[1:]) < 50, "paper on the dark side {:.0f}, band {:.0f} and {:.0f} of 255".format(*k) if g else last(t))


def test_can(d):
    """a can on a stone block, then the same with a thing that pops up, which people see first in a film"""
    r = d / "can"
    (r / "parts").mkdir(parents=True)
    W = lambda n, t: (r / n).write_text(t, encoding="utf-8")
    shots = lambda pop=False: W("shots.py", CANSHOTS.replace("{pop}", str(pop)))          # noqa: E731
    W("project.json", json.dumps(dict(name="Can", fps=24, size=[360, 480]))), W("parts/can.py", CANPART), W("materials.py", CANMATS)
    shots()
    g1, t1 = py("build_parts.py", cwd=r)
    g2, t2 = bl("assemble.py", cwd=r)
    g, t = bl("check_motion.py", "--shot", "A", cwd=r, warm=True)
    shots(pop=True)
    g3, t3 = bl("check_motion.py", "--shot", "A", cwd=r, warm=True)
    step("reports a thing that pops up in the middle of a shot", g1 and g2 and g and g3 and "POP" not in t and "POP" in t3 and "lemon" in t3, last(t3)[8:])
    test_daylight(r)


def test_daylight(r):
    """the can by a window in three finishes, and a background Blender that is closed the hard way"""
    g, t = bl("daylight.py", "--try", "print", "--samples", 8, "--scale", .3, cwd=r)
    im = imread(r / "out/look/daylight-three.jpg") if g else np.zeros((9, 9, 3))
    k = im.shape[1] // 3
    c = [im[im.shape[0] // 8:, i * k:(i + 1) * k].astype(float) for i in range(3)]          # below the name of the finish
    apart = [float(np.abs(c[i] - c[i + 1]).mean()) for i in range(2)]
    step("shows the product as gloss, satin and matte", g and im.shape[1] > im.shape[0] and min(apart) > 1, "differ by " + ", ".join(f"{x:.1f}" for x in apart))
    subprocess.run([sys.executable, "-X", "utf8", str(HERE / "run_blender.py"), "--worker", "start"], cwd=r, stdout=subprocess.DEVNULL)
    p = subprocess.Popen([sys.executable, "-X", "utf8", str(HERE / "run_blender.py"), "--worker", "kill"], cwd=r, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    said = p.communicate(timeout=60)[0]
    from run_blender import running_blenders
    time.sleep(1)
    step("a background Blender can be closed the hard way", p.returncode == 0 and "closing Blender" in said and not running_blenders(), said.strip()[-90:])


def test_kits(d):
    import mesh_tools as M
    from motion_kit import Clock, drop, follow, recoil
    w = follow(np.r_[0, np.ones(48)], 24)
    step("what hangs behind swings past and comes to rest", abs(w.max() - 1.31) < .03 and abs(w[-1] - 1) < .02, f"peak {w.max():.2f}")
    c = M.hanging((0, 0, 0), (100, 0, 0), 1.2, 61)
    s = np.linalg.norm(np.diff(c, axis=0), axis=1)
    step("a chain hangs in its own length", abs(s.sum() - 120) < .3 and np.ptp(s) < .05 and abs(c[30, 0] - 50) < .1 and c[30, 2] < -20, f"{s.sum():.1f} mm, {-c[30, 2]:.1f} mm deep")
    t = np.linspace(0, 1, 4001)
    z, hits = drop(t, 60, .4, .5)
    c = Clock([(0, 1), (12, 1), (20, .1), (40, .1)], 24)
    dip = float(recoil(t, 4).max())
    step("a landing bounces lower each time, a recoil reaches exactly its depth", abs(dip - 4) < .02 and recoil(t, 4)[-1] < .05 and abs(c.rate(30) - .1) < .01 and abs(hits[0][0] - (2 * .06 / 9.81) ** .5) < 2e-3 and z.min() > -1e-6, f"first landing after {hits[0][0]:.3f} s, dip {dip:.2f} mm")
    from finish_kit import hold_colors, lacks, rgb, thin_glow
    from motion_kit import Stacks, push_home, through
    P = [(16 * np.sin(k * 2.1), 16 * np.cos(k * 2.1) - 40, 1 + 2 * j) for k in range(3) for j in range(4)]
    s = Stacks.search(P, 6, 2, .4, tries=40, land=[(30, -60)])
    q, w = s.at(9.0)
    step("stacks leap without running through each other, what lands lies flat", s.score[1] < .3 and s.lands.sum() == 1 and abs(q[s.lands][0, 2] - 1) < .01 and abs(2 * w[s.lands][0, 0] ** 2 - 1) > .999, f"at worst {s.score[1]:.2f} mm")
    im = np.full((300, 400, 3), .1, np.float32)
    im[40:260, 40:160], im[60:240, 300:303] = (1, .95, .8), 1
    e = thin_glow(im) - im
    step("a glow of thin bright things leaves large bright faces alone", e[150, 310].max() > 5 * max(e[150, 30].max(), 1e-3), f"{e[150, 310].max():.3f} beside the line, {e[150, 30].max():.3f} beside the face")
    pink, grey = rgb("#ff5a62"), np.full(3, .5)
    x = hold_colors(np.stack([pink, grey, rgb("#e0ac8a")])[None].repeat(4, 0).astype(np.float32), ["#d8180a"], keep=["#e0ac8a"])[0]
    lean = lambda c: float(c[2] - c[1]) / float(c[0])          # noqa: E731
    step("a red that turned pink goes back to the brand's, grey and skin stay", lean(x[0]) < lean(pink) - .005 and np.abs(x[1] - grey).max() < .004 and np.abs(x[2] - rgb("#e0ac8a")).max() < .03, x.round(2).tolist())
    m = M.join([M.lathe([(0, 0), (9, 0), (9, 2), (0, 2)], "gold", 24), M.lathe([(0, 2), (4, 2), (4, 3), (0, 3)], "red", 24)], library=True)
    n = [q.shape[1] for q in m["f"] for _ in q]
    k = np.r_[0, np.cumsum(n)[:-1]]
    wide = (np.maximum.reduceat(m["uvc"][:, 0], k) - np.minimum.reduceat(m["uvc"][:, 0], k)).max()
    step("joins pieces of different material into one, without a squeezed picture where they close", wide < .06 and m["mat"] == ["gold", "red"] and sorted(set(m["mi"].tolist())) == [0, 1] and len(m["mi"]) == sum(map(len, m["f"])) and max(q.max() for q in m["f"]) == len(m["v"]) - 1 and m["library"])
    from render_film import finish_gap
    (d / "finish/docs").mkdir(parents=True)
    said = []
    for c in ("", "matte, phone photo"):
        (d / "finish/docs/detail-table.md").write_text(f"# x\n\n| Name | Material | Finish, and how we know |\n|---|---|---|\n| can | aluminum | {c} |\n", encoding="utf-8")
        said.append(finish_gap(d / "finish"))
    step("asks for the finish of every part", "can" in said[0] and not said[1])
    q = push_home(np.arange(0, 131.), 100, 60)
    y = through(np.linspace(0, 9, 400), [0, 3, 5, 9], [0, 4, 4, 1])
    step("a push holds, clicks home a little too deep and lies still; a curve through points never swings past them",
         abs(q[100] + .35) < 1e-6 and np.ptp(q[91:96]) < .6 and (np.diff(q[:101]) <= 1e-9).all() and abs(q[106:]).max() < 1e-6 and q[95] - q[100] > 3 and y.max() < 4 + 1e-9 and np.ptp(y[140:220]) < 1e-9, f"{q[91]:.1f} mm to go while it holds, {q[100]:.2f} at the click")
    p, w = push_home(np.arange(0, 131.), 100, 6), push_home(np.arange(0, 131.), 100, 23)
    v = -np.diff(w[:91])
    step("a short push works too, and a push never speeds up again before it holds", (np.diff(p[:101]) <= 1e-9).all() and abs(p[100] + .35) < 1e-6 and v[v > 1e-9][3:].argmax() < len(v[v > 1e-9]) // 2, f"{v[v > 1e-9][3:].max():.2f} mm a frame at most, {v[82:90].max():.2f} just before the springs")
    e = M.resample([(0, 0), (.1, 0), (.2, 0), (10, 0), (10, 5), (0, 5)], 60)
    s = np.linalg.norm(np.diff(np.vstack([e, e[:1]]), axis=0), axis=1)
    f = any_font()
    step("points spread evenly along an outline; a letter that the typeface lacks is named", len(e) == 60 and s.max() - s.min() < .25 and lacks(f, "Trà sữa, để ở đây ẻ") == [] and lacks(f, "a\U00013080") == ["\U00013080"], f"{s.min():.2f} to {s.max():.2f} mm apart")
    from render_film import brand_look, events, stretches
    q = d / "brand look"
    (q / "docs").mkdir(parents=True)
    row = "| What | Seen | Where |\n| --- | --- | --- |\n" + "".join(f"| row {k} | {{}} | homepage |\n" for k in range(5))
    said = []
    for t in ("# Brand\n" + row.format(*["light grey ground"] * 5), "# Brand\n" + row.format(*[""] * 5) + "\n## Seen, and used in the film\n" + row.format(*["light grey ground"] * 5), "none:\n" + row.format(*[""] * 5), "None: a bakery without a page\n"):
        (q / "docs/brand-look.md").write_text(t, encoding="utf-8")
        said.append(brand_look(q))
    step("the brand look counts when its first table is filled in, or when there is a reason why not", said == ["seen", "", "", "none"], said)
    beat, hit = [dict(frame=k * 7.5, kind="tick") for k in range(18)], [dict(frame=k, kind="click") for k in (120, 260)]
    land, crowd = [dict(frame=48 + 12 * k, kind="land", objects=["can", "floor"]) for k in range(7)], [dict(frame=48 + k / 2, kind="patter") for k in range(8)]
    step("landings on the beat, and a crowd of them, are impacts", events(land + hit) == land + hit and events(crowd + hit) == crowd + hit)
    step("the owner's clip follows the impacts, not a ticking", events(beat + hit) == hit and events(beat) == beat and stretches("", beat + hit, 300, 24) == [[96, 144], [236, 284]] and stretches("24-60,66-90", [], 300, 24) == [[24, 90]])
    try:
        import plate_kit as K
        import shapely  # noqa: F401
    except ImportError:
        print("SKIP  plate_kit: shapely is not installed (only needed for plates with holes)")
    else:
        a = K.rounded_corners([(-20, -6), (20, -6), (20, 6), (-20, 6)], 6)
        q = np.linalg.norm(K.inset(a, .27) - a, axis=1)
        step("a plate with fully round ends has no notch in them", q.max() < .3 and np.linalg.norm(np.roll(a, -1, 0) - a, axis=1).min() > .1, f"every point moves {q.min():.2f} to {q.max():.2f} mm")
        a = K.rounded_corners([(-20, -6), (20, -6), (20, 6), (-20, 6)], 2)
        P = [K.plate(a, [K.slot(24, 2.4, cy=1), K.circle(.8, 15, -3)], 0, 1.2), K.pressed(a, 0, 5)]
        vol = [sum(np.einsum("ij,ij->", p["v"][t[:, 0]], np.cross(p["v"][t[:, i]], p["v"][t[:, i + 1]])) for t in p["f"] for i in range(1, t.shape[1] - 1)) / 6 for p in P]
        want = [(480 - .8584 * 4 - (24 * 2.4 - .8584 * 1.44) - np.pi * .64) * 1.2, (480 - .8584 * 4) * 5]
        step("plates with slots and holes, and pressed bars, are closed and have the right size", not any(sum(M.check_mesh(p).values()) for p in P) and all(.97 < v / w < 1.001 for v, w in zip(vol, want)), f"{vol[0]:.0f} of {want[0]:.0f} mm3, {vol[1]:.0f} of {want[1]:.0f}")
        K.pressed(a, 3.0, 3.4)           # fits exactly
        said = []
        for make in (lambda: K.plate(a, [], 0, .15), lambda: K.pressed(a, 0, .3)):
            try:
                make()
            except ValueError as e:
                said.append(str(e))
        step("a rounding deeper than the plate is refused, not folded into it", len(said) == 2, said[:1])
    # a painted wisp of mist, laid over frames by finish_kit
    q = d / "mist é"
    (q / "out/view").mkdir(parents=True)
    (q / "project.json").write_text(json.dumps(dict(name="Mist", fps=24, size=[360, 640]))), (q / "shots.py").write_text("SHOTS = {'A': (0, 11)}")
    from tvc_common import sha
    P = np.array([[900.0, 180, 0, 180 * 400], [0, 320, -900, 320 * 400 + 900 * 60], [0, 1, 0, 400]])           # 400 mm before the cup, looking at a height of 60 mm
    z = np.full((12, 160, 90), 1e9, np.float32)
    z[:, :, :45] = 200
    np.savez(q / "out/view/A.npz", P=np.repeat(P[None], 12, 0), depth=z, size=[360, 640], first=0)
    (q / "out/view/A.json").write_text(json.dumps(dict(files={"shots.py": sha(q / "shots.py")})))
    make = WISP + "wisp('A'{})\n"
    (q / "steam.py").write_text(make.replace("{}", ""))
    (q / "finish.py").write_text("import numpy as np\nfrom finish_kit import *\na = np.full((640, 360, 3), .1, np.float32)\nb = mist(a, 6)\nnp.save('b.npy', b)\nprint('RESULT:', NOTES, np.abs(mist(a, 12) - a).max())\n")
    p = []
    for n in ("steam.py", "finish.py", "finish.py"):
        p.append(subprocess.run([sys.executable, "-X", "utf8", n], cwd=q, capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONPATH=str(HERE))))
        if len(p) == 2:
            (q / "shots.py").write_text("SHOTS = {}")
            first = np.load(q / "b.npy").mean(-1) - .1 if (q / "b.npy").exists() else np.zeros((640, 360))
    (q / "steam.py").write_text(make.replace("{}", ", frames=[3]"))
    p += [subprocess.run([sys.executable, "-X", "utf8", n], cwd=q, capture_output=True, text=True, encoding="utf-8", errors="replace", env=dict(os.environ, PYTHONPATH=str(HERE))) for n in ("steam.py", "finish.py")]
    b = first
    up, down, hid = b[200:430, 185:330].max(), b[450:].max(), b[:, :170].max()
    step("mist is laid over the frames where it was painted, and says when it is outdated", up > .05 and down < .02 and hid < .01 and "RESULT: {} 0.0" in p[1].stdout and "before shots.py changed" in p[2].stdout and "on some frames only" in p[4].stdout, f"above {up:.2f}, below {down:.3f}, behind the board {hid:.3f} {p[0].stderr[-300:]}{p[1].stderr[-300:]}")
    (q / "sim").mkdir()
    (q / "motion.py").write_text("CLOCK = 4\n"), (q / "sim/drink.py").write_text("from motion import CLOCK\nimport motion_kit\nprint('RESULT: found', CLOCK)\n")
    p = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "run_python.py"), "sim/drink.py"], cwd=q, env={k: v for k, v in os.environ.items() if k != "PYTHONPATH"}, capture_output=True, text=True, encoding="utf-8")
    step("a file in sim/ finds the project's own modules and the skill's", "found 4" in p.stdout, p.stderr[-300:])


def test_photos(d):
    """colors of phone photos, inner edges, surface grain, comparing two pictures"""
    import io
    import struct

    import cv2
    from PIL import Image, ImageCms
    from tvc_common import imwrite
    q = d / "photo tools"
    (q / "photos").mkdir(parents=True), (q / "out/match").mkdir(parents=True)
    (q / "project.json").write_text("{}")
    rng = np.random.default_rng(0)
    b = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())           # turn the sRGB profile into Display P3
    for i in range(struct.unpack(">I", b[128:132])[0]):
        sig, off, _ = struct.unpack(">4sII", b[132 + 12 * i:144 + 12 * i])
        v = {b"rXYZ": (.51512, .24120, -.00105), b"gXYZ": (.29198, .69225, .04189), b"bXYZ": (.15710, .06657, .78407)}.get(sig)
        if v:
            b[off + 8:off + 20] = struct.pack(">3i", *(round(x * 65536) for x in v))
    P = bytes(b).replace("sRGB".encode("utf-16-be"), "Disp".encode("utf-16-be")).replace(b"sRGB built-in", b"Disp built-in")
    im = ImageCms.profileToProfile(Image.new("RGB", (64, 64), (200, 60, 50)), ImageCms.createProfile("sRGB"), ImageCms.ImageCmsProfile(io.BytesIO(P)), outputMode="RGB")
    im.save(q / "photos/phone.png", icc_profile=P)
    got = imread(q / "photos/phone.png")[5, 5, ::-1].astype(int)
    step("reads a phone photo in its true colors", np.abs(got - (200, 60, 50)).max() <= 2 and max(np.abs(np.array(im.getpixel((3, 3))) - (200, 60, 50))) > 8, f"red {tuple(int(v) for v in got)}")

    def scene(dx):
        a = np.full((400, 600, 3), 200, np.uint8)
        a[80:320, 100:500] = (90, 100, 110)
        a[120:280, 300 + dx:360 + dx] = (170, 180, 190)
        return np.clip(cv2.GaussianBlur(a, (0, 0), 1.1) + rng.normal(0, 2, a.shape), 0, 255).astype(np.uint8)
    al = np.zeros((400, 600), np.uint8)
    al[80:320, 100:500] = 255
    imwrite(q / "photos/front.png", scene(0)), imwrite(q / "out/match/front.png", np.dstack([scene(3), al]))
    (q / "cameras.json").write_text(json.dumps(dict(cameras=dict(front=dict(file="photos/front.png")), points={})))
    (q / "edges.json").write_text(json.dumps(dict(front=[dict(name="opening", xy=[300, y], across=[1, 0], kind="rise") for y in range(130, 270, 20)])))
    g, t = py("edge_scan.py", "front", cwd=q)
    n = [float(v) for v in re.findall(r"(-?\d+\.\d)\s*px", t)]
    step("says how far an inner edge is off, and which way", g and any(abs(v - 3) < .3 for v in n) and "right" in t, last(t)[8:100])
    n = cv2.GaussianBlur(rng.normal(0, 1, (400, 400)).astype(np.float32), (0, 0), 2)
    a = np.linspace(.35, .85, 400)[None] * (1 + .08 * n / n.std())
    imwrite(q / "photos/leather.png", (np.clip(a, 0, 1)[..., None].repeat(3, 2) * 255).astype(np.uint8))
    g, t = py("lift_grain.py", "photos/leather.png", "--box", "0,0,400,400", "--name", "leather", "--mm", 24, cwd=q)
    x = imread(q / "tex/leather-grain.png", cv2.IMREAD_UNCHANGED).astype(float) if g else np.zeros((9, 9))
    x = x if x.ndim == 2 else x[..., 0]
    edge, inner = np.abs(x[:, 0] - x[:, -1]).mean(), np.abs(np.diff(x, axis=1)).mean()
    step("lifts grain without its light, as a tile without a seam", g and np.ptp(cv2.resize(x, (4, 1), interpolation=cv2.INTER_AREA)) < .06 * 65535 and edge < 3 * inner, last(t)[8:100])
    from finish_kit import text_mask
    font = any_font(("segoeuib.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf", "NotoSans-Bold.ttf"))
    m = text_mask("Trà sen", font, 200, short=1080)
    h, w = m.shape
    ink = np.zeros((400, 1200, 3), np.float32)
    ink[..., 0] = true = cv2.warpPerspective(m, cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, h], [0, h]]), np.float32([[300, 130], [905, 150], [900, 262], [306, 250]])), (1200, 400), flags=cv2.INTER_AREA)
    rough = np.clip((cv2.GaussianBlur(ink + rng.normal(0, .9, ink.shape).astype(np.float32) * (1, 0, 0), (0, 0), 5) - .5) / .2 + .5, 0, 1)
    imwrite(q / "tex/sign_ink.png", (rough[..., ::-1] * 255).astype(np.uint8)), imwrite(q / "tex/sign_print.png", (255 - rough * 200).astype(np.uint8))
    (q / "tex/sign.json").write_text(json.dumps(dict(size_mm=[60, 20], inks=[["red", "#cc2211"]])))
    (q / "letters.json").write_text(json.dumps(dict(sign=[dict(ink="red", into=[12, 4, 48, 16], text="Trà sen", font=font)])))
    g, t = py("draw_letters.py", "sign", cwd=q)
    off = [float(np.abs(v - true).sum() / true.sum()) for v in (rough[..., 0], imread(q / "tex/sign_ink.png")[..., 2] / 255.)]
    step("redraws blurred lettering exactly over the photo's", g and off[1] < .05 and off[1] < off[0] / 2, f"off by {off[0]:.0%} of the ink as lifted, {off[1]:.0%} redrawn")
    # a shadow under a lamp 5 degrees wide and 40 degrees high, seen from straight above at 10 pixels a millimeter; the thing that throws it is 10 mm high
    e, x = np.radians(40), (np.arange(700) - 350) / 10
    half = 10 / np.sin(e) ** 2 * np.radians(5) / 2           # from the middle of the soft zone to its end, along the shadow
    u = np.clip(x / half, -1, 1)
    lit = .5 + (u * np.sqrt(1 - u * u) + np.arcsin(u)) / np.pi         # the part of a round lamp that is not covered
    imwrite(q / "photos/maker.png", np.repeat(np.repeat((60 + 150 * lit)[None, :, None], 300, 0), 3, 2).astype(np.uint8))
    tip = 10 / np.tan(e) * 10
    d = dict(file="photos/maker.png", tones=dict(ground=[600, 150], shadow=[60, 150]), scale=[0, 20, 700, 20, 70], height=10, reach=[350 + tip, 150, 350, 150], edges=dict(shadow=[[150, k, 550, k] for k in range(60, 260, 40)]))
    (q / "brand.json").write_text(json.dumps(dict(maker=d, ours=d)))
    g, t = py("brand_match.py", cwd=q)
    n = [float(v) for v in re.findall(r"lamp ([\d.]+) degrees wide", last(t))]
    step("works out from a shadow's edge how large the maker's lamp was", g and len(n) == 2 and all(abs(v - 5) < .4 for v in n) and "40 degrees above" in t, last(t)[8:90])
    g, t = py("crop_grid.py", "photos/front.png", "100,80,500,320", 1.5, "out/grid.jpg", cwd=q)
    step("enlarges a part of a photo by one and a half", g and imread(q / "out/grid.jpg").shape[:2] == (360, 600), last(t)[8:80])
    a = scene(0)
    c = a.copy()
    c[200:240, 420:470] = 30
    for k, v in (("a", a), ("b", scene(0)), ("c", c)):
        imwrite(q / f"{k}.png", v)
    g1, t1 = py("compare_renders.py", "a.png", "b.png", "--same", "b.png", cwd=q)
    g2, t2 = py("compare_renders.py", "a.png", "c.png", "--same", "b.png", cwd=q)
    step("tells a real change from noise", g1 and g2 and t1.split("RESULT")[1] != t2.split("RESULT")[1], f"{last(t1)[8:70]} / {last(t2)[8:70]}")


def test_film(d):
    """sound, text and export on frames that are painted, not rendered; then the same film with faults planted"""
    import cv2
    from motion_kit import mark
    from tvc_common import imwrite, sha
    r = d / "painted film"
    (r / "out/preview").mkdir(parents=True)
    font = any_font()
    W = lambda n, t: (r / n).write_text(t, encoding="utf-8")
    W("project.json", json.dumps(dict(name="Painted film", fps=24, size=[640, 360])))
    S = dict(A=(0, 47), B=(48, 119))
    W("shots.py", f"SHOTS = {S}\nINTENT = {{'A': 'it is round', 'B': 'it is heavy'}}\n")
    y, x = np.mgrid[:360, :640].astype(np.float32)

    def paint(f, black=0, flash=False):
        """a ball that rolls through a dim room, and lands with a jolt at frame 72"""
        b = f >= 48
        cx, cy = (150 + 5 * f, 200) if not b else (330 + (f - 48) * 1.0, 200 - max(72 - f, 0) * 5)
        j = (30 if f == 72 else 12 if f == 73 else 0)
        a = (.10 + .22 * np.exp(-((x - 200 - 240 * b) ** 2 + (y - 90 - j) ** 2) / 9e4))[..., None] * np.float32([1, .9, .8] if b else [.7, .85, 1])
        m = np.clip(((60 if b else 40) - np.hypot(x - cx, y - cy - j)) / 2, 0, 1)[..., None]
        a = a * (1 - m) + m * np.float32([.8, .45, .25]) * (.5 + .5 * np.clip((cx - x + cy - y) / 90 + .5, 0, 1))[..., None]
        a = a if f >= black else a * 0
        return np.full_like(a, .9 * (f % 4 < 2)) if flash and 84 <= f < 112 else a
    def frames(**k):
        for f in range(120):
            imwrite(r / f"out/preview/{f:04d}.png", (np.clip(paint(f, **k), 0, 1)[..., ::-1] * 65535).astype(np.uint16))
    frames()
    from tvc_common import load_project
    c = load_project(r)
    (r / "out/preview/made.json").write_text(json.dumps({n: [a, b, *c["size"], c["look"], c["view"], None, 1.0] for n, (a, b) in S.items()}))
    for n in S:
        (r / f"out/preview/used-{n}.json").write_text(json.dumps(dict(files={"shots.py": sha(r / "shots.py")})))
    marks = lambda f: (r / "marks.json").write_text(json.dumps([mark(f, "land", jolt=True)]))
    marks(72)
    W("finish.py", f"""from finish_kit import *
def post(a, f, total):
    a = grain(a, f)
    return line(a, f, "Quả bóng thử", "{font}", 100, .3, .8, 60, total - 1, role="headline", final=True)
""")
    MUSIC = """from music_kit import *
m = Mix(5, 120)
m.add(pad((50, 57, 65), 4.9, .05, .5), 0, {bed}, wet=.3)
for k in m.marks("land"): m.add(boom(1.2, body=1.5), k["t"], {hit}, job="hero")
{more}m.write("out/music.wav", fade=.3)
"""
    env = dict(os.environ, PYTHONPATH=str(HERE))

    def music(**k):
        W("music.py", MUSIC.format(**k))
        p = subprocess.run([sys.executable, "-X", "utf8", "music.py"], cwd=r, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
        return p.stdout + p.stderr
    t0 = music(bed=.3, hit=.45, more="")
    g, t = py("finish_film.py", "preview", cwd=r)
    step("text, music and export of a sound film: nothing to report", g and "CHECK" not in t and "CHECK" not in t0 and "; 0 things to check" in t, " ".join(q.strip() for q in (t0 + t).splitlines() if "CHECK" in q)[:300])
    if not g:
        return
    out = r / "out/painted-film-preview.mp4"
    shutil.copy(out, r / "first.mp4")
    # what the owner decides on: the sheet and the clip, first complete, then with a frame gone
    F, C = list(range(0, 120, 6)), list(range(48, 97))
    for k, v in (("sheet", F), ("clip", C)):
        (r / "out" / k).mkdir()
        for f in v:
            shutil.copy(r / f"out/preview/{f:04d}.png", r / f"out/{k}")
        for n in S:
            shutil.copy(r / f"out/preview/used-{n}.json", r / f"out/{k}")
    (r / "out/sheet/sheet.json").write_text(json.dumps(dict(every=6, frames=F, clip=[[48, 96]], total=120)))
    g, t = py("finish_film.py", "sheet", "--slow", 4, cwd=r)
    im = imread(r / "out/painted-film-sheet.jpg") if g else np.zeros((9, 9, 3))
    q = [subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type:format=duration", "-of", "csv=p=0", str(r / f"out/painted-film-clip{k}.mp4")], capture_output=True, text=True).stdout.split() for k in ("", "-slow")]
    (r / "out/clip/0060.png").unlink()
    g2, t2 = py("finish_film.py", "sheet", cwd=r, fail=True)
    step("the owner's sheet and clip, once more in slow motion", g and "CHECK" not in t and im.shape[1] > 2500 and q[0][:2] == ["video", "audio"] and abs(float(q[0][-1]) - 49 / 24) < .08 and q[1][:-1] == ["video"] and abs(float(q[1][-1]) - 49 / 6) < .3 and not g2 and "1 frames missing in out/clip: [60]" in t2, f"{im.shape[1]} x {im.shape[0]}, {q} " + " ".join(k.strip() for k in t.splitlines() if "CHECK" in k)[:200])
    # a repaired spot shows up as the only change
    a = paint(100)
    a[20:80, 20:90] = .8
    imwrite(r / "out/preview/0100.png", (np.clip(a, 0, 1)[..., ::-1] * 65535).astype(np.uint16))
    g, t = py("finish_film.py", "preview", cwd=r)
    g2, t2 = py("check_film.py", out, "--against", r / "first.mp4", cwd=r)
    step("names the one frame that differs from the previous cut", g and "1 frames look different: 100" in t and (r / "out/versions").is_dir() and g2 and "100" in last(t2), last(t2)[8:])
    # a review table from before "Realism" existed; stills beside photographs and mixed with them; a spot that changes with one frame
    (r / "out/still").mkdir(), (r / "photos/real").mkdir(parents=True)
    for k in (24, 90):
        shutil.copy(r / f"out/preview/{k:04d}.png", r / "out/still"), imwrite(r / f"photos/real/{k}.jpg", (np.clip(paint(k + 5), 0, 1)[..., ::-1] * 255).astype(np.uint8))
    plain = (r / "shots.py").read_text(encoding="utf-8")
    W("docs/review.md", "| **Shot** | Lettering | Continuity | Separation | Framing |\n| --- | --- | --- | --- | --- |\n| A | none | ok | ok | ok |\n") if (r / "docs").mkdir() is None else None
    W("shots.py", plain + "REAL = {'A': ['photos/real/24.jpg', 'photos/real/90.jpg'], 'B': 'photos/real/gone.jpg'}\n")
    g, t = py("review_pack.py", "stills", cwd=r)
    q = (r / "docs/review.md").read_text(encoding="utf-8")
    key = json.loads((r / "out/review/lineup-key.json").read_text(encoding="utf-8")) if g else {}
    g2, t2 = py("render_film.py", "preview", cwd=r, fail=True)
    step("an old review table learns to ask whether it looks real; stills stand beside and among photographs", g and "| Framing | Realism |" in q and "| B |  |  |  |  |  |" in q and len(key) == 4 and (r / "out/review/stills/A-0024-beside2.jpg").exists() and "shot B: nothing real" in t and "no such file" in t and not g2 and "shot A, Realism: empty" in t2, last(t)[8:60])
    W("shots.py", plain), shutil.rmtree(r / "docs"), shutil.rmtree(r / "out/still")
    from review_pack import blinks

    def tinted(f):
        q = (np.clip(paint(f), 0, 1)[..., ::-1] * 255).astype(np.uint8)
        if f >= 60:
            q[60:130, 60:160] = np.clip(q[60:130, 60:160] * 1.15 + 3, 0, 255)
        return q
    a, b = blinks(lambda f: (np.clip(paint(f), 0, 1)[..., ::-1] * 255).astype(np.uint8), 48, 119, [72]), blinks(tinted, 48, 119, [72])
    step("finds a corner that changes its shade with one frame, and nothing in the film without it", not a and b and b[0][1] == 60 and b[0][2] < .3 and b[0][3] < .4, (a, b[:2]))
    # planted faults
    marks(62)
    t1 = py("finish_film.py", "preview", cwd=r)[1]
    marks(72)
    t2 = music(bed=1.0, hit=.05, more="") + music(bed=.3, hit=.45, more="m.L[int(.4 * SR):int(2.9 * SR)] = m.R[int(.4 * SR):int(2.9 * SR)] = m.W[int(.3 * SR):int(2.9 * SR)] = 0\n")
    frames(black=14, flash=True)
    t3 = py("finish_film.py", "preview", cwd=r)[1]
    W("shots.py", (r / "shots.py").read_text(encoding="utf-8") + "# edited\n")
    g4, t4 = py("finish_film.py", "preview", cwd=r, fail=True)
    want = {"a mark beside its jolt": "has a jolt at 62, but the picture changes most at 72" in t1, "music older than its marks": "run music.py again" in t1, "a hit that drowns": "over the music, wanted" in t2, "a black first frame": "frame 0 is black" in t3, "flashing": "epilepsy" in t3,
            "a hole in the sound": "silence from" in t3, "shots edited after rendering": not g4 and "changed since" in t4}
    step(f"reports {len(want)} planted film faults", all(want.values()), "missed: " + ", ".join(k for k, v in want.items() if not v) if not all(want.values()) else ", ".join(want))


def test_shelve(r):
    """the painted film is turned down: one of its files is still open in a player, then it is closed"""
    if not (r / "out/preview").exists():
        return step("puts a film aside", False, "there is no painted film")
    (r / "curve.json").write_text("[1]")
    q = json.loads((r / "out/preview/used-A.json").read_text())
    (r / "out/preview/used-A.json").write_text(json.dumps(dict(files=q["files"] | {"curve.json": "x", "marks.json": "x", "sim/out/drink/about.json": "x"})))
    (r / "sim/out/drink").mkdir(parents=True)
    (r / "sim/out/drink/0001.npy").write_bytes(b"x"), (r / "sim/drink.py").write_text(""), (r / "sim/out/drink/about.json").write_text("{}")
    go, d, half = ("render_film.py", "shelve", "--name", "first idea"), r / "out/versions/first idea", True
    (r / "out/pause").write_text(str(time.time() + 600))
    g0, t0 = py(*go, cwd=r, fail=True)
    (r / "out/pause").unlink()
    if os.name == "nt":                         # only Windows keeps an open file where it is
        with open(r / "out/painted-film-preview.mp4", "rb"):
            g1, t1 = py(*go, cwd=r, fail=True)
        half = not g1 and "painted-film-preview.mp4 could not be moved" in t1 and (d / "shots.py").exists()
    g, t = py(*go, cwd=r)
    if "A Blender is running" in t:          # another film may be rendering; that one is not to be disturbed, and says nothing about this script
        return print("SKIP  putting a film aside: another Blender is running")
    g2, _ = py(*go, cwd=r, fail=True)
    step("puts a film aside with its frames, sound and code, goes on after a file was in use, and leaves the folders clean", not g0 and "paused" in t0 and half and g and not g2 and (d / "preview/0100.png").exists() and (d / "shots.py").exists() and (d / "curve.json").exists() and (d / "sim/out/drink/0001.npy").exists() and (d / "sim/drink.py").exists() and (r / "sim/drink.py").exists() and not (r / "sim/out").exists()
         and (d / "marks.json").exists() and not (d / "not-finished").exists() and (r / "shots.py").exists() and not (r / "out/preview").exists() and not (r / "out/music.wav").exists() and not list((r / "out").glob("*.mp4")), last(t)[8:80])


OURS = {"shots.py", "motion.py", "steam.py", "finish.py", "music.py", "materials.py", "simulate.py", "_shared.py", "body.py", "cap.py", "cut_band.py", "helper.py"}       # written in the project, not part of the skill


def page_faults(text, page, flags):
    """scripts, options and links a page names that do not exist"""
    bad = []
    for i, line in enumerate(text.splitlines(), 1):
        names = [n for n in re.findall(r"(?<![\w./-])([a-z_][a-z0-9_]*\.py)\b", line)]
        bad += [f"{page.name}:{i} {n}" for n in names if n not in flags and n not in OURS and not re.search(r"parts/" + n, line)]
        known = [n for n in names if n in flags]
        if known:
            for o in re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", line):
                if not any(o in flags[n] for n in known):
                    bad.append(f"{page.name}:{i} {o} of {'/'.join(known)}")
        for l in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", line):
            if "://" not in l and not (page.parent / l).exists():
                bad.append(f"{page.name}:{i} link {l}")
    return bad


def hidden(name, code):
    """functions of a file that use the name of another one for a value: calling it then fails, but only in the one run that gets there"""
    top = symtable.symtable(code, name, "exec")
    funcs = {c.get_name() for c in top.get_children() if str(c.get_type()).endswith(("function", "FUNCTION"))}
    todo, out = list(top.get_children()), []
    while todo:
        c = todo.pop()
        todo += c.get_children()
        if str(c.get_type()).endswith(("function", "FUNCTION")):
            out += [f"{name}: {c.get_name()}() hides {q.get_name()}()" for q in c.get_symbols() if q.is_local() and not q.is_parameter() and not q.is_namespace() and q.get_name() in funcs]
    return out


def test_pages():
    bad = [b for q in HERE.glob("*.py") for b in hidden(q.name, q.read_text(encoding="utf-8"))]
    step("no script hides one of its own functions behind a value", not bad and hidden("x", "def look(): pass\ndef main():\n    look()\n    look = 1\n"), "; ".join(bad))
    root = HERE.parent
    flags = {q.name: q.read_text(encoding="utf-8") for q in HERE.glob("*.py")}
    pages = [root / "SKILL.md", *sorted((root / "references").rglob("*.md"))]
    if not pages[0].exists():
        return
    bad = [b for p in pages for b in page_faults(p.read_text(encoding="utf-8"), p, flags)]
    planted = page_faults("run `compare.py --nonsense`, `gone.py`, [x](nowhere.md)", pages[0], flags)
    step("every script, option and link the pages name exists", not bad and len(planted) == 3, "; ".join(bad[:12]) + (f" and {len(bad) - 12} more" if len(bad) > 12 else ""))


def test_python(d):
    import mesh_tools as M
    a = np.linspace(0, 2 * np.pi, 60, endpoint=False)
    ring = np.c_[np.cos(a), np.sin(a), 0 * a]
    through, beside = (M.linking_number(ring, np.c_[1 + np.cos(a), 0 * a, np.sin(a)]), M.linking_number(ring, np.c_[3 + np.cos(a), 0 * a, np.sin(a)]))
    step("tells linked rings from rings merely side by side", abs(abs(through) - 1) < .01 and abs(beside) < .01, f"{through:+.2f} and {beside:+.2f}")
    solid = [M.tube(ring * 9, 1, "x", closed=True), M.tube(np.c_[0 * a, 0 * a, a], .5, "x"), M.loft([np.c_[M.rounded_rect(30, 20, 4), np.full(64, z)] for z in (0, 10)], "x", caps=True), M.lathe([(0, 0), (5, 0), (5, 9), (0, 9)], "x")]
    vol = [sum(float(np.einsum("ij,ij->i", m["v"][t[:, 0]], np.cross(m["v"][t[:, k]], m["v"][t[:, k + 1]])).sum()) for t in m["f"] for k in range(1, t.shape[1] - 1)) for m in solid]
    c = [M.check_mesh(m) for m in solid[:3]]
    step("closed solids, consistent faces, outward normals", all(sum(q.values()) == 0 for q in c) and min(vol) > 0, [round(v) for v in vol])
    X, L = cameras()

    def solve(k):
        q = d / ("solve-wrong" if k else "solve-clean")
        q.mkdir()
        (q / "project.json").write_text("{}")
        M = json.loads(json.dumps(L))
        if k:
            M["points"]["p7"]["b"] = [M["points"]["p7"].get("b", [600, 600])[0] + 45, 500]
        (q / "landmarks.json").write_text(json.dumps(M))
        good, t = py("solve_cameras.py", *(["--leave-out"] if not k else []), cwd=q)
        if not k and good:
            P = json.loads((q / "cameras.json").read_text())["points"]
            A, B = np.array(list(P.values())), X[[int(n[1:]) for n in P]]
            A, B = A - A.mean(0), B - B.mean(0)
            U, _, W = np.linalg.svd(A.T @ B)
            err = np.linalg.norm(A @ U @ np.diag([1, 1, np.linalg.det(U @ W)]) @ W - B, axis=1)
            step("solves cameras from clicks", np.median(err) < 1, f"3D points off by a median of {np.median(err):.2f} mm on a 120 mm object")
        elif k:
            step("points out the wrong click", good and "p7" in t.split("misclicks:")[-1][:40])
        else:
            step("solves cameras from clicks", False)
    with ThreadPoolExecutor(3) as ex:
        jobs = [ex.submit(solve, 0), ex.submit(solve, 1), ex.submit(test_round, d), ex.submit(test_carton, d), ex.submit(test_kits, d), ex.submit(test_photos, d), ex.submit(test_film, d)]
        [j.result() for j in jobs]


def test_blender(d, keep):
    from run_blender import running_blenders
    if running_blenders():
        return step("Blender", False, "another Blender is running, wait for it and try again")
    r = d / "sample bottle é"
    py("new_project.py", r, "--name", "Sample bottle")
    cfg = json.loads((r / "project.json").read_text(encoding="utf-8"))
    cfg["size"] = [640, 360]
    (r / "project.json").write_text(json.dumps(cfg))
    W = lambda n, t: (r / n).write_text(t, encoding="utf-8")
    import cv2
    from tvc_common import imwrite, on_white
    label = lambda *c: imwrite(r / "textures/label.png", np.full((8, 8, 3), c, np.uint8))       # blue, green, red
    label(100, 111, 63)
    W("parts/body.py", BODY.format(r=30)), W("parts/cap.py", CAP), W("parts/ring.py", RING.format(x=37)), W("parts/_shared.py", "x = 1\n"), W("materials.py", MATS), W("shots.py", SHOTS.replace("{sink}", "0"))
    # a broken script must count as failed
    W("silent.py", "print('done')\n"), W("broken.py", "raise ValueError('on purpose')\n")
    a, b = bl("silent.py", cwd=r, fail=True)[0], bl("broken.py", cwd=r, fail=True)[0]
    if not step("a script that crashes or gives no result counts as failed", not a and not b):
        return
    g1, t1 = py("build_parts.py", cwd=r)
    g2, _ = bl("assemble.py", cwd=r)
    (r / "parts/cap.py").write_text(CAP.replace("z+16", "z+18"), encoding="utf-8")
    g3, t3 = py("build_parts.py", cwd=r)
    label(90, 104, 60)
    g4, t4 = bl("assemble.py", cwd=r, warm=True)
    step("editing one part rebuilds only that part", g1 and g2 and g3 and g4 and "built 1 part(s) (cap)" in t3 and "swapped parts: cap, kept 2" in t4, last(t4)[8:])
    step("an edited label image reaches the product", "texture reread from disk: label.png" in t4)
    W("parts/body.py", BODY.format(r=30) + "# a comment\n")
    g, t = py("build_parts.py", cwd=r)
    step("editing a comment does not rebuild dependent parts", g and "built 1 part(s) (body)" in t)
    # fake "real" photos: our own renders through known cameras, compared with themselves and with a version swollen by 2 mm
    C = {}
    for n, az, el in (("front", 0, 6), ("angled", 48, 24)):
        R = look(az, el)
        C[n] = dict(file=f"photos/{n}.png", size=[500, 600], center=[230, 300], model="persp", f=1900.0, R=R.tolist(), t=(R @ -np.array([0, 0, 60.0]) + [0, 0, 520]).tolist())
    W("cameras.json", json.dumps(dict(cameras=C, points={})))
    g1, t1 = bl("match_render.py", "--photo", "front,angled", "--samples", 8, cwd=r, warm=True)
    for n in C:
        if g1:
            imwrite(r / "photos" / f"{n}.png", on_white(imread(r / "out/match" / f"{n}.png", cv2.IMREAD_UNCHANGED)))
    g2, t2 = py("compare.py", "front", "angled", cwd=r)
    W("parts/body.py", BODY.format(r=32))
    py("build_parts.py", cwd=r), bl("assemble.py", cwd=r, warm=True)
    g3, _ = bl("match_render.py", "--photo", "front,angled", "--samples", 8, "--box", "100,150,400,500", "--tag", "_z", "--zoom", 2, cwd=r, warm=True)
    g4, t4 = py("compare.py", "front:_z:100,150,400,500", cwd=r)
    num = lambda t: float(t.split("front median ")[1].split("95% ")[1].split(";")[0].split(". ")[0]) if "front median " in t else -1
    # 2 mm at distance 520 with f 1900 is about 7 pixels; the neck and the ring do not change
    step("compares with a photo through its camera", g1 and g2 and g3 and g4 and 0 <= num(t2) <= 3 and 4 < num(t4) < 10, f"95% mark: same shape off by {num(t2)}, swollen 2 mm off by {num(t4)} px")
    g, t = py("compare.py", "front:_z:100,150,400,500", "--hide", "0,200,500,600", cwd=r)
    step("leaves out a part of the photo that is hidden", g and 0 <= num(t) <= 3, f"without the swollen part off by {num(t)} px")
    g, t = bl("probe_pixel.py", "--photo", "front", "230,300", cwd=r, warm=True)
    step("names the object under a pixel", g and "body [plastic]" in t)
    # fit: the ring cuts into the body (now 32 wide), then the ring hangs loose
    g, t = bl("check_collisions.py", "--fit", cwd=r, warm=True)
    hit = g and "OVERLAP" in t and "ring" in t
    W("parts/body.py", BODY.format(r=30)), W("parts/ring.py", RING.format(x=60))
    (r / "parts/ring.py").rename(r / "parts/halo.py")
    py("build_parts.py", cwd=r)
    step("a renamed part file keeps its object", bl("assemble.py", cwd=r, warm=True)[0])
    g, t = bl("check_collisions.py", "--fit", cwd=r, warm=True)
    step("reports overlapping and loose parts", hit and g and "LOOSE" in t and "ring" in t and "OVERLAP" not in t)
    g1, t1 = bl("check_collisions.py", "--shot", "B", "cap,body", cwd=r, warm=True)
    W("shots.py", SHOTS.replace("{sink}", "6"))
    g2, t2 = bl("check_collisions.py", "--shot", "B", "cap,body", cwd=r, warm=True)
    step("reports collisions in motion", g1 and g2 and ": 0 problems" in last(t1) and "OVERLAP  cap <> body" in t2, last(t2)[8:])
    g, t = bl("check_collisions.py", "--shot", "B", "cap,body", "cap,bodi", cwd=r, warm=True, fail=True)
    step("a pair with a name that does not exist is no pair without problems", not g and "NOT CHECKED, no such mesh: bodi" in t and "OVERLAP  cap <> body" in t, last(t)[8:])
    W("shots.py", SHOTS.replace("{sink}", "0"))
    W("materials.py", MATS.replace(".45", ".5"))
    g, t = bl("render_shots.py", "--shot", "A", "--frames", "3", "--samples", 1, cwd=r, warm=True, fail=True)
    W("materials.py", MATS)
    label(10, 20, 200)
    g2, t2 = bl("render_shots.py", "--shot", "A", "--frames", "3", "--samples", 1, cwd=r, warm=True, fail=True)
    label(90, 104, 60)
    step("no picture with yesterday's materials or label", not g and "materials.py changed" in t and "run assemble.py first" in t and not g2 and "label.png changed" in t2)
    g, t = bl("check_scene.py", "--shot", "A", "--floor", "backdrop", cwd=r, warm=True)
    step("scene check spots the floating ring", g and "[floating] ring" in t and "[floating] body" not in t and "[floating] cap" not in t, last(t)[8:])
    g, t = bl("highlight_sweep.py", "--az", "0", "--steps", 2, "--size", 200, cwd=r, warm=True)
    step("highlight sweep", g and len(list((r / "out/sweep").glob("*.png"))) == 2)
    g, t = bl("render_shots.py", "--shot", "A", "--frames", "3", "--samples", 4, "--grey", cwd=r, warm=True)
    step("grey still for placing lights", g and png_complete(r / "out/still-grey/0003.png"))
    bl("render_shots.py", "--shot", "A", "--frames", "3", "--samples", 4, cwd=r, warm=True)
    W("kit.py", KIT)
    g, t = bl("kit.py", cwd=r, warm=True)
    k = json.loads(t.split("KIT ")[1].splitlines()[0]) if g else [0] * 6
    step("camera follows the arc and fits a vertical frame", k[0] > .999 and k[1] < 1.001 and abs(k[2] - .3) < .001, [round(v, 3) for v in k[:3]])
    step("measures how far something sinks into an open floor", abs(k[3] - 5) < .3 and k[4] == 0, f"{k[3]:.1f} mm of 5")
    step("a simulation is baked before out-of-order frames", k[5] > .1, f"fell {k[5]:.2f} m")
    W("kit2.py", KIT2 + 'print("RESULT: ok")\n')
    g, t = bl("kit2.py", cwd=r, warm=True)
    k = json.loads(t.split("KIT2 ")[1].splitlines()[0]) if g and "KIT2 " in t else [0, 0, 9]
    step("motion goes on across a cut without changing the move", k[0] > 1e-4 and k[1] > 1e-4 and k[2] < 1e-6, f"{k[0] * 1000:.1f} mm before, {k[1] * 1000:.1f} mm after")
    W("kit3.py", KIT3)
    g, t = bl("kit3.py", cwd=r, warm=True)
    k = json.loads(t.split("KIT3 ")[1].splitlines()[0]) if g else [9, 0, 9]
    v = imread(r / "out/grey.png", cv2.IMREAD_UNCHANGED).mean() / 65535 if g else 0
    v = ((v + .055) / 1.055) ** 2.4
    step("a lamp set by distance exposes a grey card normally", .16 < v < .2, f"{v:.3f} of .18")
    step("a turn written with the opposite sign stands still, a recorded motion plays back", k[0] < 1e-3 and k[1] > .005 and k[2] < 1e-5)
    # part of a still is the same picture as that part of the whole
    g, _ = bl("render_shots.py", "--shot", "A", "--frames", "3", "--samples", 4, "--crop", "200,100,360,260", cwd=r, warm=True)
    a, b = (imread(r / f"out/{n}/0003.png", cv2.IMREAD_UNCHANGED).astype(float) / 257 for n in ("still-crop", "still")) if g else (np.zeros((2, 2)), np.zeros((300, 400)))
    b1, t1 = bl("render_shots.py", "--shot", "A", "--frames", "3", "--samples", 4, "--out", "out/try", cwd=r, warm=True)
    b2, t2 = bl("render_shots.py", "--shot", "A", "--frames", "3,5", "--samples", 4, "--out", "out/try", cwd=r, warm=True)
    step("stills in a folder of their own go on where they stopped", b1 and b2 and "rendered 1" in last(t1) and "rendered 1" in last(t2) and "skipped 1" in last(t2), last(t2)[8:])
    # after an edit only one of them is made again, then all are asked for; then a test with another setting writes into the same folder
    W("shots.py", SHOTS.replace("{sink}", "0") + "# edited\n")
    t = [bl("render_shots.py", "--shot", "A", "--frames", k, "--samples", 4, "--out", "out/try", *q, cwd=r, warm=True)[1] for k, *q in (("3",), ("3,5",), ("3", "--cycles", "seed=3"), ("3,5",))]
    W("shots.py", SHOTS.replace("{sink}", "0"))
    step("a folder never passes off pictures from before an edit, or from a test, as finished", [last(k).split("rendered ")[-1][:2] for k in t] == ["1,", "1,", "1,", "2,"] and "frames 5 in try were made before shots.py changed" in t[0], [last(k)[8:60] for k in t])
    step("a cropped still shows exactly that part", a.shape[:2] == (160, 160) and np.abs(a - b[100:260, 200:360]).mean() < 2.5, f"{a.shape[1]} x {a.shape[0]}, differs by {np.abs(a - b[100:260, 200:360]).mean():.1f} levels" if a.shape[:2] == (160, 160) else a.shape)
    g1, t1 = bl("check_scene.py", "--shot", "A", "--frame", 3, "--seat", "body,backdrop", cwd=r, warm=True)
    g2, t2 = bl("check_scene.py", "--shot", "A", "--frame", 3, "--seat", "cap,body", cwd=r, warm=True)
    step("tells sitting from floating .3 mm above", g1 and g2 and "body on backdrop: sits" in t1 and "floats 0.30 mm" in t2, last(t2)[8:])
    # framing: once as it is, once with a camera that lets the product leave the picture and a gray room behind a gray product
    g1, t1 = bl("check_framing.py", cwd=r, warm=True)
    W("shots.py", SHOTS.replace("{sink}", "0").replace("ctr, 14, 8, cam.dist_for(.26)", "ctr + Vector((.09, 0, 0)), 14, 8, cam.dist_for(.26)").replace("ctr, 50, 12, cam.dist_for(.2)", "ctr + Vector((.09, 0, 0)), 16, 8, cam.dist_for(.26)"))
    bl("render_shots.py", "--shot", "A", "--frames", "2", "--samples", 8, "--out", "out/dull", cwd=r, warm=True)
    _, t3 = bl("check_framing.py", "--pictures", "dull", cwd=r, warm=True)
    cv2.imencode(".png", np.full((360, 640, 3), 90, np.uint8))[1].tofile(str(r / "out/dull/0002.png"))          # product and room in one and the same gray
    g2, t2 = bl("check_framing.py", "--pictures", "dull", cwd=r, warm=True)
    step("reports a cropped product, a stumbling cut, an edge that melts into the background", g1 and g2 and ": 0 things" in last(t1) and "CROPPED  shot A" in t2 and "MELTS IN" not in t3 and "CUT      A-B" in t2 and "MELTS IN" in t2, last(t2)[8:])
    # the product small, crowded, lettering at the edge, the camera on the other side, the same part in another brightness
    more = '''
    m = material("other", srgb("#a08060"), .6)
    for k, (x, z) in dict(crate=(-.2, .08), {w}=(.4, .2)).items():
        bpy.ops.mesh.primitive_cube_add(size=.16 if k == "crate" else .02, location=(x, .02, z)); o = bpy.context.object; o.name = k; o.data.materials.append(m)
'''
    s = SHOTS.replace("{sink}", "0").replace("dist_for(.3)", "dist_for(.8)").replace("dist_for(.26)", "dist_for(.8)").replace("dist_for(.2)", "dist_for(.8)").replace("ctr, 50, 12", "ctr, -44, 12").replace("ctr, 0, 6", "ctr, 14, 8")
    W("shots.py", s.replace("    if shot == \"A\"", more.replace("{w}", "words").strip("\n") + "\n    if shot == \"A\"", 1))
    for k, v in ((2, 70), (13, 190)):
        cv2.imencode(".png", np.full((360, 640, 3), v, np.uint8))[1].tofile(str(r / f"out/dull/{k:04d}.png"))
    g, t = bl("check_framing.py", "--pictures", "dull", cwd=r, warm=True)
    q = {k: k in t.split("RESULT")[-1] for k in ("SMALL", "CROWDED", "WORDS", "SIDE", "COLOR")}
    text = '''
    bpy.ops.object.text_add(location=(.39, .02, .2), rotation=(math.pi / 2, 0, 0)); o = bpy.context.object; o.name = "words title"; o.data.body = "HI"; o.scale = (.03,) * 3
    bpy.ops.mesh.primitive_cube_add(size=.05, location=(.12, .02, .1)); far = bpy.context.object; far.name = "placed"; c = bpy.data.collections.new("kit"); c.objects.link(far); bpy.context.scene.collection.objects.unlink(far)
    e = bpy.data.objects.new("holder", None); e.instance_type = "COLLECTION"; e.instance_collection = c; bpy.context.scene.collection.objects.link(e)
'''
    W("shots.py", s.replace("    if shot == \"A\"", more.replace("{w}", "speck").strip("\n") + text + "    if shot == \"A\"", 1).replace("def build", 'import math\nMAY_BE_SMALL = {"A", "B"}\nSUBJECT = {"A": "crate"}\ndef build', 1))
    g2, t2 = bl("check_framing.py", cwd=r, warm=True)
    step("reports a small product among other things, lettering at the edge, a change of side, a part that changes its brightness", g and all(q.values()) and g2 and "SMALL" not in t2 and "CROWDED" not in t2 and all(k in t2.split("beside it:")[1].splitlines()[0] for k in ("body", "placed")) and "WORDS    shot A: words title" in t2, f"{q} {last(t)[8:]} | {last(t2)[8:]}")
    # a stretch in which nothing moves is rendered once; one that only claims to stand still is rendered in full
    W("shots.py", SHOTS.replace("{sink}", "0").replace(" cam.orbit(b, ctr, 14, 8, cam.dist_for(.26))", "").replace("def build", 'HOLD = {"A": (1, 7), "B": (8, 15)}\ndef build', 1))
    (g1, t1), (g2, t2) = (bl("render_shots.py", "--shot", s, "--mode", "preview", "--scale", .25, "--samples", 4, "--out", "out/hold", cwd=r, warm=True) for s in "AB")
    _, t3 = bl("render_shots.py", "--shot", "A", "--mode", "preview", "--scale", .25, "--samples", 4, "--out", "out/hold", cwd=r, warm=True)
    step("a stretch without movement is rendered once, a false one in full", g1 and g2 and "rendered 0" in t3 and "skipped 8" in t3 and "rendered 4, held 4" in t1 and "something moves" in t2 and "rendered 8," in t2, last(t1)[8:])
    # nothing in the picture moves, only a thing behind the camera
    W("shots.py", SHOTS.replace("{sink}", "0").replace("cam.orbit(b, ctr, 14, 8, cam.dist_for(.26))", "bpy.ops.mesh.primitive_cube_add(size=.02); q = bpy.context.object; key(q, a, loc=(0, -5, .1)); key(q, b, loc=(.5, -5, .1))"))
    g, t = bl("check_motion.py", "--shot", "A", cwd=r, warm=True)
    step("notices a film that opens on a still picture", g and "STILL" in t, last(t)[8:])
    # grains, a thing whose pieces take its place, something not there yet, one that turns in place, all in a box of haze, and the backdrop is missing
    swap = '''
    from grains import cloud, set_cloud
    m, x = material("other", srgb("#a08060"), .6), np.linspace(-90, 90, 20)
    set_cloud(cloud("dust", 20, m, size=(1, 2)), np.c_[x, x * 0 - 60, x * 0 + 2]); bpy.data.objects.remove(p)
    for k, (size, *at) in dict(late=(.05, 0, -.5, .1), whole=(.04, .12, 0, .1), piece=(.04, .12, 0, .1), slab=(.04, .12, 0, .06), plate=(.05, -.12, 0, .05), mist=(8, 0, 0, 0)).items():
        bpy.ops.mesh.primitive_cube_add(size=size, location=at); o = bpy.context.object; o.name = k; o.data.materials.append(m)
        if k == "late": key(o, 0, scale=(0, 0, 0))
        if k == "whole": key(o, 0, loc=(.12, 0, .12)); key(o, 3, loc=(.12, 0, .12)); key(o, 4, loc=(.12, 0, .1))
        if k == "plate": key(o, 0, quat=Quaternion((0, 0, 1), 0)); key(o, 15, quat=Quaternion((0, 0, 1), 1.5))
        for f in (0, 4) if k in ("whole", "piece") else ():
            o.hide_render = (k == "whole") == (f == 4); o.keyframe_insert("hide_render", frame=f)
    t = bpy.data.materials.new("mist"); t.use_nodes = True; t.node_tree.nodes.clear(); N = t.node_tree.nodes.new
    t.node_tree.links.new(N("ShaderNodeVolumeScatter").outputs[0], N("ShaderNodeOutputMaterial").inputs["Volume"]); o.data.materials[0] = t
'''
    grains(r)
    W("shots.py", SHOTS.replace("{sink}", "0").replace(" cam.orbit(b, ctr, 14, 8, cam.dist_for(.26))", "").replace("    if shot == \"A\"", swap.strip("\n") + "\n    if shot == \"A\"", 1))
    g1, t1 = bl("check_scene.py", "--shot", "A", "--frame", 3, cwd=r, warm=True)
    g2, t2 = bl("check_collisions.py", "--shot", "A", "whole,piece", "dust,body", "cap,body", cwd=r, warm=True)
    g3, t3 = bl("check_framing.py", "--shots", "A", cwd=r, warm=True)
    g4, t4 = bl("check_motion.py", "--shot", "A", "--on", "plate:cap", cwd=r, warm=True)
    side = t3.partition("beside it:")[2].partition("\n")[0]
    (r / "marks.json").write_text(json.dumps([dict(frame=f, kind=k, strength=1, pan=0, jolt=False, objects=[x, "slab"]) for f, k, x in ((4, "break", "whole"), (5, "puff", "dust"))]))
    g5, t5 = bl("check_collisions.py", "--shot", "A", "--marks", cwd=r, warm=True)
    (r / "marks.json").unlink()
    step("what breaks touches on the frame its pieces take its place, powder is named as not checked", g5 and "break 4: touches at 4" in t5 and "puff 5 (powder" in t5 and "checked 1 impacts" in last(t5), last(t5)[8:])
    step("checks a shot with powder, haze, a thing replaced by its pieces and one that turns in place", g1 and g2 and "dust: powder without faces" in t2 and "whole <> piece: never there at the same time" in t2 and "0 problems" in last(t2)
         and g3 and "whole" in side and "piece" in side and "mist" not in side and "SET END" in t3 and g4 and "NOT MEASURED, --on plate" in t4 and "STILL" not in t4, f"{side.strip()} | {last(t2)[8:]} | {last(t4)[8:]}")
    # an impact: the cap comes down on the body at the end of shot B
    W("shots.py", SHOTS.replace("{sink}", "0.3").replace("key(n, b, z", "key(n, 12, z"))
    M = lambda f: (r / "marks.json").write_text(json.dumps([dict(frame=f, kind="land", strength=1, pan=0, jolt=False, objects=["cap", "body"])]))
    M(12)
    g1, t1 = bl("check_collisions.py", "--shot", "B", "--marks", cwd=r, warm=True)
    M(10)
    g2, t2 = bl("check_collisions.py", "--shot", "B", "--marks", cwd=r, warm=True)
    step("an impact must touch on the frame of its mark", g1 and g2 and ": 0 problems" in last(t1) and "late" in t2, last(t2)[8:])
    (r / "marks.json").unlink()
    W("shots.py", SHOTS.replace("{sink}", "0"))
    W("export.py", "import scene_kit, bpy\nscene_kit.open_product()\nbpy.ops.export_scene.gltf(filepath=str(scene_kit.CFG['root'] / 'model.glb'))\nprint('RESULT: ok')\n")
    py("new_project.py", d / "imported", "--name", "Imported"), bl("export.py", cwd=r)
    g, t = bl("import_model.py", r / "model.glb", "--height", 244, cwd=d / "imported")
    step("brings in a finished model at its real size", g and "imported 3 objects" in t and "x 244.0 mm" in t, last(t)[8:])
    py("run_blender.py", "--worker", "stop", cwd=r)
    g, t = py("odd_views.py", "--size", 160, cwd=r)
    step("names the sides that no photo shows", g and "10 angles, 8 of them not seen" in t and "0 parts inside out" in t, last(t)[8:])
    g, t = py("light_mix.py", "A", 3, "--samples", 16, cwd=r)
    g2, t2 = py("light_mix.py", "A", 3, "--set", "key=.5 rim=2", cwd=r) if g else (False, "")
    step("the lights one by one add up to the picture, a new mix needs no render", g and g2 and "differs" not in t and "3 lights" in t and "key strength 3, rim strength 6" in t2, last(t)[8:])
    g, t = py("render_film.py", "look", cwd=r)
    step("a first look at the whole film in seconds", g and "16 frames" in t and (r / "out/look.mp4").exists(), last(t)[8:60])
    W("stuck.py", "import time\nprint('waiting', flush=True)\ntime.sleep(90)\nprint('RESULT: woke up')\n")
    t0 = time.time()
    p = subprocess.run([sys.executable, "-X", "utf8", "-c", f"import sys; sys.path.insert(0, {str(HERE)!r}); import run_blender as R; from pathlib import Path; print(R.run('stuck.py', [], Path({str(r)!r}), stall=8))"], cwd=r, capture_output=True, text=True, encoding="utf-8", errors="replace")
    step("closes a Blender that hangs", "False" in p.stdout and "No sign of life" in p.stdout and time.time() - t0 < 45, f"after {time.time() - t0:.0f} s")
    g, t = py("render_film.py", "full", "--samples", 4, "--no-review", "a test", cwd=r, fail=True)
    step("refuses a final render without approval", not g and "needs --approved" in t and not (r / "out/full").exists())
    g, t = py("render_film.py", "preview", "--samples", 4, cwd=r, fail=True)
    for s, n in (("A", 3), ("B", 12)):
        bl("render_shots.py", "--shot", s, "--frames", n, "--samples", 4, cwd=r)
    g1, t1 = py("review_pack.py", "stills", cwd=r)
    f = r / "docs/review.md"
    f.write_text(f.read_text(encoding="utf-8").replace("| A |  |  |  |  |  |  |", "| A | none | ok | ok | fault: cap cut off | ok, like the photo | ok, nothing falls |").replace("| B |  |  |  |  |  |  |", "| B | none | ok | ok | ok | no photo | ok, nothing falls |"), encoding="utf-8")
    g2, t2 = py("render_film.py", "preview", "--samples", 4, cwd=r, fail=True)
    f.write_text(f.read_text(encoding="utf-8").replace("fault: cap cut off", "ok, moved back"), encoding="utf-8")
    step("no film from stills nobody looked at", not g and not g2 and g1 and "shot A, Framing: fault: cap cut off" in t2 and "shot B" not in t2, last(t1)[8:])
    g, t = py("render_film.py", "sheet", "--samples", 4, cwd=r, fail=True)
    W("docs/brand-look.md", "none: a test\n")
    step("no film before anyone looked at the brand", not g and "docs/brand-look.md is still empty" in t)
    g1, _ = py("render_film.py", "preview", "--samples", 4, cwd=r)
    f = r / "out/preview/0005.png"
    old = (r / "out/preview/0004.png").stat().st_mtime_ns
    f.write_bytes(f.read_bytes()[:-400])
    g2, t = py("render_film.py", "preview", "--samples", 4, cwd=r)
    step("a render resumes and redoes exactly the half-written frame", g1 and g2 and png_complete(f) and (r / "out/preview/0004.png").stat().st_mtime_ns == old, last(t)[8:])
    (r / "marks.json").write_text(json.dumps([dict(frame=5, kind="land", strength=1, pan=0, jolt=False)]))
    g, t = py("review_pack.py", "preview", cwd=r)
    step("review sheets: shots, cuts, impacts, all small files", g and all((r / f"out/review/preview/{n}.jpg").exists() for n in ("shot-A", "big-B", "cut-A-B", "impact-0005-land")) and max(q.stat().st_size for q in (r / "out/review").rglob("*.jpg")) < 245000, last(t)[8:80])
    (r / "marks.json").unlink()
    font = any_font()
    W("finish.py", FINISH.replace("{font}", font)), W("music.py", MUSIC)
    p = subprocess.run([sys.executable, "-X", "utf8", str(HERE / "run_python.py"), "music.py"], cwd=r, capture_output=True, text=True, encoding="utf-8")
    g, t = py("finish_film.py", "still", cwd=r)
    step("grades a still", g and (imread(r / "out/still-graded/0003.png").shape == imread(r / "out/still/0003.png").shape))
    g, t = py("finish_film.py", "preview", cwd=r)
    step("music, text, export", "RESULT" in p.stdout and g and "; 0 things to check" in t and "320x180, 16 frames" in t, p.stderr[-300:] or last(t)[8:] + " ".join(q.strip() for q in t.splitlines() if "CHECK" in q))
    # the sheet for the owner, gone on with after it was interrupted, and approved
    s = ("render_film.py", "sheet", "--samples", 4, "--every", 4, "--clip", "9-13", "--size", 180)
    g1, t1 = py(*s, cwd=r)
    f, old = r / "out/sheet/0004.png", (r / "out/sheet/0008.png").stat().st_mtime_ns if g1 else 0
    f.write_bytes(f.read_bytes()[:-400]) if g1 else None
    g2, t2 = py(*s, cwd=r)
    g3, t3 = py("finish_film.py", "sheet", "--slow", 4, cwd=r)
    g5, t5 = py("render_film.py", "approve", "--sheet", "--approved", "like this", cwd=r, fail=True)
    g4, t4 = py("render_film.py", "approve", "--sheet", "--samples", 4, "--approved", "like this", cwd=r)
    same = [q.name for q in sorted((r / "out/approved").glob("*.png"))]
    g6, t6 = py("review_pack.py", "sheet", cwd=r)
    step("a sheet at final quality with a small clip goes on where it stopped, and can be approved", not g5 and "with 4 samples" in t5 and g6 and (r / "out/review/sheet/cut-A-B.jpg").exists() and "blink: shot A, B" in t6 and g1 and g2 and png_complete(f) and (r / "out/sheet/0008.png").stat().st_mtime_ns == old and imread(f).shape[:2] == (360, 640) and imread(r / "out/clip/0010.png").shape[:2] == (180, 320)
         and g3 and (r / "out/sample-bottle-e-sheet.jpg").exists() and g4 and same == ["A-0004.png", "B-0004.png"], f"{last(t2)[8:60]} | {last(t3)[8:70]} | {same}")
    # the owner wants shot B changed: a word added to shots.py changes no picture, another camera does. Only B is made again
    plain = (r / "shots.py").read_text(encoding="utf-8")
    W("shots.py", plain + "NAMES = {'A': 'from the front'}\n")
    g1, t1 = py("render_film.py", "approve", "--sheet", "--samples", 4, "--approved", "yes", cwd=r)
    W("shots.py", plain.replace("ctr, 50, 12", "ctr, 60, 12"))
    g2, t2 = py("render_film.py", "approve", "--sheet", "--samples", 4, "--approved", "yes", cwd=r, fail=True)
    old = {k: (r / f"out/sheet/{k:04d}.png").stat().st_mtime_ns for k in (0, 4, 8)}
    g3, t3 = py("render_film.py", "sheet", "--shots", "B", cwd=r)
    g4, t4 = py("render_film.py", "approve", "--sheet", "--samples", 4, "--approved", "yes", cwd=r)
    W("shots.py", plain.replace("ctr, 50, 12", "ctr, 60, 12") + "raise RuntimeError('broken on purpose')\n")          # a comparison that fails must not cost the sheet
    g7, t7 = py("render_film.py", "sheet", cwd=r, fail=True)
    W("shots.py", plain.replace("ctr, 50, 12", "ctr, 60, 12"))
    g7 = not g7 and "Nothing was deleted" in t7 and all(png_complete(r / f"out/sheet/{k:04d}.png") for k in (0, 4, 8, 12))
    new = {k: (r / f"out/sheet/{k:04d}.png").stat().st_mtime_ns for k in old}
    step("after a change to one shot only that shot is made again, and the sheet can be approved", g1 and "comparing" in t1 and not g2 and "Shot B no longer looks like the sheet" in t2 and g3 and "as last time: --every 4 --clip 9-13 --size 180 --samples 4" in t3 and "clip, shot A: something changed" in t3
         and old[0] == new[0] and old[4] == new[4] and old[8] != new[8] and g4 and g7, f"{last(t3)[8:70]} | {last(t4)[8:60]}")
    W("shots.py", plain)
    # the final render: timed first, promised, interrupted by a pause in the middle of a shot, and asked how it goes
    py("render_film.py", "approve", "--frames", "3,12", "--approved", "nice", cwd=r)
    go = ("render_film.py", "full", "--samples", 4, "--approved", "yes, go")
    g0, t0 = py(*go, cwd=r, fail=True)
    g1, t1 = py("render_film.py", "estimate", "--samples", 4, "--warm", 1, cwd=r)
    p = subprocess.Popen([sys.executable, "-X", "utf8", str(HERE / go[0]), *map(str, go[1:])], cwd=r, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    done = lambda: len([q for q in (r / "out/full").glob("[0-9]*.png")])
    t = time.time()
    while not done() and p.poll() is None and time.time() - t < 90:
        time.sleep(.02)
    (r / "out/pause").write_text(str(time.time() + 600))
    g2, t2 = py("render_film.py", "pause", "--minutes", 5, cwd=r)
    n = done()
    g3, t3 = py("render_film.py", "status", cwd=r)
    still = done() == n and p.poll() is None
    g4, _ = py("render_film.py", "resume", cwd=r)
    try:
        t = p.communicate(timeout=240)[0]
    except subprocess.TimeoutExpired:
        p.kill()
        t = "timed out"
    log = (r / "docs/journal.md").read_text(encoding="utf-8")
    step("no final render without a time that was measured; it can be paused, asked and resumed", not g0 and "never timed" in t0 and g1 and "ready at" in t1 and g2 and "card is free" in t2 and 0 < n < 16 and still and g3 and f"{n} of 16 frames done" in t3 and g4 and p.returncode == 0 and done() == 16 and "promised were" in log, f"{last(t1)[8:80]} | {last(t3)[8:]} | {last(t)[8:]}")
    g, t = py("finish_film.py", "full", cwd=r)
    step("the finished film as a master and a small copy", g and "; 0 things to check" in t and len(list((r / "out").glob("*master*.mp4"))) == 1, last(t)[8:])
    g1, t1 = py("render_film.py", "status", cwd=r)
    (r / "out/full/0012.png").unlink()
    g2, t2 = py("render_film.py", "estimate", "--shots", "A", "--samples", 4, "--warm", 1, cwd=r)
    step("knows that a film is done; the time for one shot counts what is missing of the others", g and g1 and "were done at" in t1 and g2 and "shot B, timed earlier: 1 frames" in t2, last(t1)[8:80] + " | " + last(t2)[8:80])
    # a film with a frozen stretch, on purpose
    if g:
        for k in range(2, 8):
            shutil.copy(r / "out/preview/0001.png", r / f"out/preview/{k:04d}.png")
        (r / "finish.py").unlink()
        g, t = py("finish_film.py", "preview", cwd=r)
        step("reports a frozen stretch", g and "identical" in t)
    W("shots.py", SHOTS.replace("{sink}", "0").replace("(0, 7), \"B\": (8, 15)", "(0, 5), \"B\": (6, 13)"))
    g, t = py("render_film.py", "preview", "--shots", "A", "--redo", "--samples", 4, cwd=r, fail=True)
    g2, _ = py("finish_film.py", "preview", "--silent", cwd=r, fail=True)
    g3, t3 = py("review_pack.py", "stills", cwd=r)
    step("a shorter shot A makes the frames and the still of shot B outdated", not g and not g2 and "shot B: the frames on disk" in t and "still 12 left out" in t3, last(t3)[8:80])
    test_pile(d)
    test_can(d)
    if keep:        # leave a sound sample behind, without the planted faults
        for n in ("silent.py", "broken.py", "export.py", "kit.py", "kit2.py", "kit3.py", "stuck.py", "model.glb", "grains.py"):
            (r / n).unlink(missing_ok=n == "grains.py")
        W("parts/halo.py", RING.format(x=37)), W("shots.py", SHOTS.replace("{sink}", "0")), W("finish.py", FINISH.replace("{font}", font))
        py("build_parts.py", cwd=r), bl("assemble.py", cwd=r)
        py("render_film.py", "preview", "--redo", cwd=r), py("finish_film.py", "preview", cwd=r)


def test_pile(d):
    """the carton from its own fake photos, printed, filled with nuts in five layers, moved; then the same with two planted motion faults"""
    r = d / "carton"
    if not (r / "tex/front.json").exists():
        return step("printed carton filled with pieces", False, "the carton test before it failed")
    W = lambda n, t: (r / n).write_text(t, encoding="utf-8")
    (r / "parts").mkdir(exist_ok=True)
    W("project.json", json.dumps(dict(name="Carton", fps=24, size=[360, 480]))), W("parts/box.py", BOXPART), W("materials.py", BOXMATS), W("shots.py", BOXSHOTS.replace("{fault}", "False"))
    W("pile.json", json.dumps(dict(pieces=["nut_a", "nut_b", "nut_c", "nut_d"], count=30, container="box", opening=16, on_top=[2, 2])))
    g1, t1 = py("build_parts.py", cwd=r)
    g2, t2 = bl("assemble.py", cwd=r)
    at = [(x, y, 11.5 + 21 * k) for k in range(5) for x in (-17, 0, 17) for y in (-8.5, 8.5)]
    np.savez(r / "pile.npz", name=[f"nut_{'abcd'[i % 4]}" for i in range(30)], scale=np.ones(30), mid=np.zeros((30, 3)), loc=[at], quat=np.tile([1.0, 0, 0, 0], (1, 30, 1)), fps=24)
    step("parts for copying go to the library", g1 and g2 and "4 in the library" in t2, last(t2)[8:])
    if not g2:
        return
    g, t = bl("check_collisions.py", "--shot", "A", "pile*,carton*", "pile*,pile*", "--points", 400, "--allow", 1.0, "--frames", "0,5", cwd=r)
    step("follows many pieces against each other and the walls", g and "0 problems" in last(t), last(t)[8:])
    g1, t1 = bl("check_motion.py", "--shot", "A", "--on", "carton*:pile*", cwd=r)
    W("shots.py", BOXSHOTS.replace("{fault}", "True"))
    g2, t2 = bl("check_motion.py", "--shot", "A", "--on", "carton*:pile*", cwd=r)
    step("reports a piece left behind and a piece that snaps", g1 and g2 and "LEFT" in t2 and "SNAP" in t2 and "0 problems" in last(t1), last(t2)[8:])
    W("shots.py", BOXSHOTS.replace("{fault}", "False"))
    g, t = bl("render_shots.py", "--shot", "A", "--frames", "4", "--samples", 8, cwd=r)
    im = imread(r / "out/still/0004.png").astype(int) if g else np.zeros((9, 9, 3), int)
    red = ((im[..., 2] > 90) & (im[..., 2] > 2 * im[..., 1])).mean()
    step("the printing sits on the carton", red > .004, f"{red:.1%} of the picture is red ink")
    g, t = bl("render_shots.py", "--shot", "A", "--frames", "4", "--mode", "look", cwd=r)
    im = imread(r / "out/look/0004.png").astype(int) if g else np.zeros((9, 9, 3), int)
    step("the first look shows the printing too", ((im[..., 2] > 70) & (im[..., 2] > 2 * im[..., 1])).mean() > .004)
    # loose crumbs on a surface that is struck, seen in two shots: one movement for the whole film, then the same with crumbs that vanish and reappear
    (r / "marks.json").write_text(json.dumps([dict(frame=8, kind="kick", strength=1, pan=0, jolt=False)]))
    grains(r)
    W("shots.py", CRUMBS.replace("{fault}", "False"))
    (g1, t1), (g2, t2) = bl("check_motion.py", "--shot", "A", cwd=r, warm=True), bl("check_framing.py", cwd=r, warm=True)
    W("shots.py", CRUMBS.replace("{fault}", "True"))
    (g3, t3), (g4, t4) = bl("check_motion.py", "--shot", "A", cwd=r, warm=True), bl("check_framing.py", cwd=r, warm=True)
    py("run_blender.py", "--worker", "stop", cwd=r)
    step("crumbs that hop in one arc and lie where the last shot left them pass", g1 and g2 and "VANISH" not in t1 and "STATE" not in t2, last(t1)[8:])
    step("reports crumbs that vanish and reappear, and others after the cut", g3 and g4 and re.search(r"VANISH +crumb_", t3) and re.search(r"VANISH +grains", t3) and "STATE" in t4 and "11 of" in t4, last(t4)[8:])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--quick", action="store_true")
    p.add_argument("--keep")
    a = p.parse_args()
    miss = [m for m in ("numpy", "scipy", "cv2", "PIL") if subprocess.run([sys.executable, "-c", f"import {m}"], capture_output=True).returncode]
    step("Python packages", not miss, f"missing {miss}, install: {sys.executable} -m pip install numpy scipy opencv-python pillow shapely" if miss else sys.version.split()[0])
    tools = [x for x in ("ffmpeg", "ffprobe") if not shutil.which(x)]
    if tools:
        why = f"missing {tools}: https://ffmpeg.org/download.html, then open a new terminal"
    else:
        t = subprocess.run(["ffmpeg", "-hide_banner", "-h", "filter=alimiter"], capture_output=True, text=True, errors="replace").stdout
        why = "" if "latency" in t else "this ffmpeg is older than 5.1: the sound cannot be finished and two checks of the film stay blind. Install a newer one"
    step("ffmpeg, ffprobe", not why, why)
    if miss:
        result("packages missing, nothing more could be tested", ok=False)
    if not a.quick:
        from run_blender import find_blender
        try:
            v = subprocess.run([find_blender(), "--version"], capture_output=True, text=True, errors="replace").stdout
            if (m := re.search(r"Blender (\d+)\.(\d+)", v)) and int(m[1]) < 5:
                raise SystemExit(f"This is Blender {m[1]}.{m[2]}, the skill needs 5.0 or newer: https://www.blender.org/download/, then set BLENDER_EXE.")
        except SystemExit as e:
            step("Blender", False, f"{e} The tests that need Blender are left out")
            a.quick = True
    test_pages()
    d = Path(a.keep).resolve() if a.keep else Path(tempfile.mkdtemp(prefix="tvc-self-test-"))
    if a.keep and d.exists() and any(d.iterdir()):
        sys.exit(f"{d} is not empty")
    d.mkdir(parents=True, exist_ok=True)
    try:
        with ThreadPoolExecutor(1) as ex:       # the CPU-only part runs next to the Blender part
            job = ex.submit(test_python, d)
            if not a.quick:
                test_blender(d, a.keep)
            job.result()
        test_shelve(d / "painted film")
    finally:
        for q in d.glob("*/out/worker/pid"):          # a test that broke off leaves its background Blender open
            subprocess.run([sys.executable, str(HERE / "run_blender.py"), "--worker", "stop"], cwd=q.parents[2], capture_output=True)
        if not a.keep:
            shutil.rmtree(d, ignore_errors=True)
    n = sum(ok_all)
    result(f"{n}/{len(ok_all)} passed, {time.time() - T0:.0f} s" + (", Blender part not tested" if a.quick else ""), ok=n == len(ok_all))


if __name__ == "__main__":
    main()
