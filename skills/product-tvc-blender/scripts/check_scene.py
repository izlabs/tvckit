# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender: looks for the usual faults that make a scene look cheap or fake, BEFORE rendering. Read-only, saves nothing.
python run_blender.py check_scene.py -- [--shot A] [--floor backdrop] [--may-float smoke,dust]
python run_blender.py check_scene.py -- --blend path/to/file.blend [--floor Floor]
python run_blender.py check_scene.py -- --shot A --frame 40 --seat "carton,table"     how one thing really sits on another: gap, contact, does it tip

Without --shot or --blend it takes the first shot. These are reminders, not rules: skip whatever is intentional. --floor names the ground object and is
used to find floating objects."""
import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from check_collisions import geometry, near  # noqa: E402
from mathutils import Vector  # noqa: E402
from tvc_common import result, script_args  # noqa: E402

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--shot")
p.add_argument("--frame", type=int)
p.add_argument("--blend")
p.add_argument("--floor")
p.add_argument("--may-float", default="")
p.add_argument("--seat", help="object,what it stands on")
a = p.parse_args(script_args())
if a.blend:
    bpy.ops.wm.open_mainfile(filepath=str(Path(a.blend).resolve()))
else:
    import render_shots
    a.shot = a.shot or next(iter(render_shots.film().SHOTS))
    print(f"looking at shot {a.shot}")
    m = render_shots.prepare(a.shot, 4)
    if a.frame is not None and not m.SHOTS[a.shot][0] <= a.frame <= m.SHOTS[a.shot][1]:
        sys.exit("Shot {} only has frames {}-{}, counted through the whole film".format(a.shot, *m.SHOTS[a.shot]))
    render_shots.set_frame(m.SHOTS[a.shot][0] if a.frame is None else a.frame)
sc = bpy.context.scene
dg = bpy.context.evaluated_depsgraph_get()
mm = sc.unit_settings.scale_length * 1000
out = []


def note(group, text):
    out.append((group, text))


meshes = [o for o in sc.objects if o.type == "MESH" and not o.hide_render]
if not meshes:
    sys.exit("The scene has no objects to check")

if a.seat:
    n = [q.strip() for q in a.seat.split(",")]
    for q in n:
        if q not in bpy.data.objects:
            sys.exit(f"No object named {q}. Available: {', '.join(o.name for o in meshes)}")
    top, base = (geometry(bpy.data.objects[q], dg) for q in n)
    N, lift = 60, max((top.hi - top.lo).max(), (base.hi - base.lo).max()) * 2
    X, Y = (np.linspace(top.lo[i], top.hi[i], 2 * N + 1)[1::2] for i in (0, 1))
    gap = np.full((N, N), np.nan)
    for i, x in enumerate(X):
        for j, y in enumerate(Y):
            u = top.tree.ray_cast(Vector((x, y, top.lo[2] - lift)), Vector((0, 0, 1)))[0]
            if u is None:
                continue
            d = base.tree.ray_cast(Vector((x, y, u.z + lift)), Vector((0, 0, -1)))
            best = None
            while d[0] is not None:                    # the surface nearest to the underside, not the roof above it
                if best is None or abs(u.z - d[0].z) < abs(best):
                    best = u.z - d[0].z
                d = base.tree.ray_cast(d[0] - Vector((0, 0, lift * 1e-6)), Vector((0, 0, -1)))
            if best is not None:
                gap[i, j] = best * mm
    if np.isnan(gap).all():
        sys.exit(f"{n[1]} is nowhere under {n[0]}")
    lo = np.nanmin(gap)
    touch = np.argwhere(gap < max(lo, 0) + .3)
    P = np.c_[X[touch[:, 0]], Y[touch[:, 1]]]
    c = top.v.mean(0)[:2] if len(top.t) < 4 else np.average(top.v[top.t].mean(1)[:, :2], axis=0, weights=np.linalg.norm(np.cross(top.v[top.t[:, 1]] - top.v[top.t[:, 0]], top.v[top.t[:, 2]] - top.v[top.t[:, 0]]), axis=1))
    away = P - c
    ang = np.sort(np.arctan2(away[:, 1], away[:, 0]))
    hole = np.max(np.diff(np.r_[ang, ang[0] + 2 * np.pi])) if len(ang) else 7
    say = []
    if lo > .1:
        say.append(f"it floats {lo:.2f} mm above")
    if lo < -.3:
        say.append(f"it sinks {-lo:.1f} mm in")
    if hole > np.pi * 1.02 and lo <= .1:
        say.append("its weight is outside the contact points: it would tip over")
    size = top.hi - top.lo
    print(f"gap under {n[0]}: smallest {lo:.2f}, middle {np.nanmedian(gap):.2f}, largest {np.nanmax(gap):.1f} mm. Contact on {np.mean(gap[~np.isnan(gap)] < max(lo, 0) + .3):.0%} of its underside, {np.ptp(P[:, 0]) * mm:.0f} x {np.ptp(P[:, 1]) * mm:.0f} mm of {size[0] * mm:.0f} x {size[1] * mm:.0f}")
    print("Seen from the camera a contact of a few points still looks like floating when no dark line closes under the edge: look at a real-size crop of that edge.")
    result(f"{n[0]} on {n[1]}: " + (", ".join(say) or "sits"))
    sys.exit(0)

# ---- camera and motion
cam = sc.camera
if not cam:
    note("camera", "no camera yet")
else:
    if cam.data.type == "PERSP" and cam.data.lens < 28:
        note("camera", f"{cam.data.lens:.0f} mm lens is wide and will distort the product; only for a deliberate shot")
    if not cam.data.dof.use_dof:
        note("camera", "depth of field is off")
moving = [o for o in sc.objects if o.animation_data and o.animation_data.action]
if moving and not sc.render.use_motion_blur:
    note("motion", "things move but motion blur is off")
for act in bpy.data.actions:
    for layer in act.layers:
        for strip in layer.strips:
            for bag in strip.channelbags:
                for fc in bag.fcurves:
                    k = fc.keyframe_points
                    if len(k) < 2 or not all(q.interpolation == "LINEAR" for q in k) or max(q.co[1] for q in k) - min(q.co[1] for q in k) < 1e-6:
                        continue
                    v = [(y.co[1] - x.co[1]) / max(y.co[0] - x.co[0], 1e-6) for x, y in zip(k, k[1:])]
                    if max(v) - min(v) < .02 * max(abs(max(v)), abs(min(v))):          # one key per frame from a curve is fine
                        note("motion", f"{act.name}/{fc.data_path}[{fc.array_index}] moves at a constant speed (LINEAR)")

# ---- light
lights = [o for o in sc.objects if o.type == "LIGHT" and not o.hide_render]
power = sorted((o.data.energy for o in lights if o.data.type == "AREA"), reverse=True)
if len(power) >= 3 and power[2] > power[0] * .7:
    note("light", "the three strongest lights are almost equal: no clear key light, the image will look flat")
if any(o.data.type == "POINT" and o.data.shadow_soft_size * mm < 2 for o in lights):
    note("light", "a point light has almost no size, its shadows will be razor sharp")

# ---- materials
mats = {s.material for o in meshes for s in o.material_slots if s.material}
for o in meshes:
    if not any(s.material for s in o.material_slots):
        note("material", f"{o.name}: no material")
for m in sorted(mats, key=lambda x: x.name):
    b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None) if m.node_tree else None
    if not b:
        continue
    i = b.inputs
    r, me, bc = i["Roughness"], i["Metallic"], i["Base Color"]
    clear = i["Transmission Weight"].default_value > .5
    if not r.is_linked and not clear:
        if r.default_value < .03:
            note("material", f"{m.name}: Roughness {r.default_value:.2f}, mirror-like; nothing real is that clean")
        else:
            note("material", f"{m.name}: Roughness is a single number, give it slight variation")
    if not me.is_linked and .05 < me.default_value < .95:
        note("material", f"{m.name}: Metallic {me.default_value:.2f}, should be 0 or 1")
    if not bc.is_linked and not clear and i["Emission Strength"].default_value == 0:
        hi, lo = max(bc.default_value[:3]), min(bc.default_value[:3])
        if lo > .85 and me.default_value < .5:
            note("material", f"{m.name}: whiter than fresh snow")
        if hi < .015:
            note("material", f"{m.name}: blacker than coal")
        if me.default_value < .5 and hi > .75 and lo < .08:
            note("material", f"{m.name}: color is almost fully saturated")
    for n in m.node_tree.nodes:
        if n.type == "TEX_IMAGE" and (n.image is None or (n.image.source == "FILE" and not n.image.has_data and not n.image.packed_file)):
            note("material", f"{m.name}: texture image missing")
        elif n.type == "TEX_IMAGE":
            to = {(l.to_node.type, l.to_socket.name) for l in n.outputs["Color"].links}
            color = any(q in ("Base Color", "Emission Color") for _, q in to)
            data = any(t in ("NORMAL_MAP", "BUMP", "DISPLACEMENT") or q in ("Roughness", "Metallic", "Normal", "Height", "Coat Weight", "Coat Roughness", "Alpha") for t, q in to)
            s = n.image.colorspace_settings.name
            if color and s == "Non-Color" or data and not color and s == "sRGB":
                note("color space", f"{m.name}: {n.image.name} is read as {s} but used as {'a color' if color else 'data'}")

# ---- geometry
for o in meshes:
    if len({round(x, 3) for x in o.scale}) > 1:
        note("geometry", f"{o.name}: uneven scale not applied, textures and bevels will distort")
    if any(s.material is None for s in o.material_slots) and any(s.material for s in o.material_slots):
        note("slot", f"{o.name}: an empty material slot, its faces come out grey")
    ev = o.evaluated_get(dg)
    me = ev.to_mesh()
    if me.polygons and max(q.material_index for q in me.polygons) >= max(len(o.material_slots), 1):
        note("slot", f"{o.name}: faces use a material slot that does not exist")
    if len(me.polygons) < 200000:
        edges, sharp = {}, 0
        for q in me.polygons:
            for e in q.edge_keys:
                edges.setdefault(e, []).append(q)
        sharp = sum(len(ps) == 2 and ps[0].normal.angle(ps[1].normal, 0) > math.radians(70) for ps in edges.values())
        if len(me.polygons) > 3 and all(len(ps) == 2 for ps in edges.values()) and sum(q.center.dot(q.normal) * q.area for q in me.polygons) < 0:
            note("inside out", f"{o.name}: the faces of a closed shape point inward; glass, bevels, subsurface and scattered grains go wrong")
        if len(me.polygons) > 5 and sharp >= 4:
            note("geometry", f"{o.name}: {sharp} hard edges; real objects have rounded edges that catch light")
    ev.to_mesh_clear()

# ---- two surfaces in the same place flicker and turn black in patches
G = {o.name: geometry(o, dg) for o in meshes if len(o.data.polygons) < 400000}
if none := [n for n, q in G.items() if not len(q.t)]:
    print(f"not looked at for floating and for surfaces in the same place: {', '.join(none)}, no faces (powder)")
    G = {n: q for n, q in G.items() if len(q.t)}
for i, x in enumerate(G):
    for y in list(G)[i + 1:]:
        A, B = sorted((G[x], G[y]), key=lambda q: len(q.t))
        if not len(A.t) or (A.lo > B.hi).any() or (B.lo > A.hi).any():
            continue
        q = A.t[::max(len(A.t) // 400, 1)]
        v = A.v[q]
        c, w = v.mean(1), np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
        same = []
        for c_, w_ in zip(c, w):
            s = np.linalg.norm(w_)
            h = B.tree.find_nearest(Vector(c_)) if s > 0 else (None,)
            same.append(h[0] is not None and h[3] * mm < .002 and abs(h[1].dot(Vector(w_ / s))) > .9999)
        if sum(same) >= 2:
            note("double", f"{x} and {y}: surfaces lie in exactly the same place on {np.mean(same):.0%} of the smaller one; move one by .05 mm or more")

# ---- floating objects
floated = 0
if a.floor:
    fl = bpy.data.objects.get(a.floor)
    if not fl:
        sys.exit(f"No object named {a.floor}. Available: {', '.join(o.name for o in meshes)}")
    G |= {o.name: geometry(o, dg) for o in meshes if len(o.data.polygons) >= 400000}
    # start from the ground: whatever touches (within 1 mm) something supported is supported too
    held, todo = {fl.name}, [fl.name]
    while todo:
        c = todo.pop()
        for n in G:
            if n not in held and near(G[n], G[c], 1 / mm):
                held.add(n)
                todo.append(n)
    skip = ("scenery", *filter(None, a.may_float.split(",")))       # painted distance stands on nothing
    for n in G:
        floated += 1
        if n not in held and not n.startswith(skip):
            note("floating", f"{n}: touches neither the ground nor anything standing on it")
for g, t in out:
    print(f"[{g}] {t}")
result(f"checked {len(meshes)} objects, {len(mats)} materials, {len(lights)} lights, {floated} objects for floating: {len(out)} things to look at")
