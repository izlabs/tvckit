# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender: names the objects under a pixel, several layers deep. For odd spots with no obvious cause.
python run_blender.py probe_pixel.py -- --photo front 412,300 ...            pixels of the real photo
python run_blender.py probe_pixel.py -- --shot A --frame 30 960,540 ...      pixels of a film frame at the size in project.json"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scene_kit as K  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from camera_math import load  # noqa: E402
from mathutils import Vector  # noqa: E402
from tvc_common import result, script_args  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--photo")
p.add_argument("--shot")
p.add_argument("--frame", type=int, help="counted through the whole film; default: the first frame of the shot")
p.add_argument("--layers", type=int, default=5)
p.add_argument("pixels", nargs="+")
a = p.parse_args(script_args())
px = [tuple(float(v) for v in q.split(",")) for q in a.pixels]
if a.photo:
    K.open_product()
    c = load(K.CFG["root"] / "cameras.json")[0][a.photo]
    rays = [(np.array(o) * K.UNIT, np.array(d)) for o, d in (c.ray(np.array(q)) for q in px)]
elif a.shot:
    import render_shots
    x, y = render_shots.prepare(a.shot, 4).SHOTS[a.shot]
    f = x if a.frame is None else a.frame
    if not x <= f <= y:
        sys.exit(f"Shot {a.shot} only has frames {x}-{y}, counted through the whole film")
    render_shots.set_frame(f)
    cam = bpy.context.scene.camera.evaluated_get(bpy.context.evaluated_depsgraph_get())
    fr = [q / -q.z for q in cam.data.view_frame(scene=bpy.context.scene)]
    X, Y = (min(q.x for q in fr), max(q.x for q in fr)), (min(q.y for q in fr), max(q.y for q in fr))
    W, H = K.CFG["size"]
    rays = [(cam.matrix_world.translation, cam.matrix_world.to_3x3() @ Vector((X[0] + (X[1] - X[0]) * u / W, Y[1] - (Y[1] - Y[0]) * v / H, -1))) for u, v in px]
else:
    sys.exit("Needs --photo or --shot")
dg = bpy.context.evaluated_depsgraph_get()
hits = 0
for q, (o, d) in zip(px, rays):
    o, d = Vector(o), Vector(d).normalized()
    out = []
    while len(out) < a.layers:
        ok, loc, n, i, ob, mw = bpy.context.scene.ray_cast(dg, o, d)
        if not ok:
            break
        o = loc + d * K.mm(.02)
        if ob.hide_render or all(c.hide_render for c in ob.original.users_collection):         # a ray also meets what is switched off for the render
            continue
        s = ob.material_slots[0].material.name if ob.material_slots and ob.material_slots[0].material else "no material"
        out.append(f"{ob.name} [{s}] at ({', '.join(f'{x / K.UNIT:.1f}' for x in loc)}) mm{', back face' if n.dot(d) > 0 else ''}")
    hits += bool(out)
    print(f"pixel {q[0]:.0f},{q[1]:.0f}: " + (" > ".join(out) or "hits nothing"))
result(f"{hits}/{len(px)} pixels hit something")
