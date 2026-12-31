# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender: follows the camera through every shot and across every cut, without rendering.
python run_blender.py check_framing.py -- [--shots A,B] [--subject "carton*,lid"] [--every 2] [--pictures still]

For each shot it prints how much of the picture's height, width and area the product takes, what else stands in the picture and how large, and how close
the product comes to the edge, then what looks wrong:
SMALL    even at its largest the product takes less than a third of the picture, in height and in width; or less than half of it in most shots of the film.
         Look at the larger of the two: a flat product in a vertical film never gets tall. Better than any rule for the shot that presents it: the share it has in the maker's film or campaign pictures
CROWDED  the other things in the picture take more of it than the product. Each needs a reason to be there: a film was turned down for this. The room, the
         table and whatever the product stands on do not count
WORDS    lettering that stands in the scene comes closer to the edge than 5% on a frame on which it is drawn. Name such objects words-... (a mesh or a text object)
CROPPED  the product is whole in part of the shot and cut by the frame in another part. A close-up that is cut all the time is not reported.
TIGHT    a whole product closer to the edge than 5% of the frame
EMPTY    the product is not in the picture on the first or the last frame
SET END  the camera looks past the end of the set: backdrop too narrow, floor too short
TOO NEAR the camera comes within 5 mm of a surface, also between two frames
MELTS IN with --pictures still: the product's edge has nearly the color of what lies behind it along more than a third of its outline. All stills of a shot
         are read (of more than six, those nearest to its first, middle and last frame). The last frame matters most: render_shots.py -- --shot A --frames 47
STATE    the product stands where it stood, but other things lie elsewhere in the next shot: another heap, other crumbs, dust that is gone. Where
         time or place changes on purpose: LATER = {"A-B"} in shots.py
         A liquid that is gone, or a wall it had made wet that is dry again, counts too
SIDE     the same place, but the camera stands left of the product before the cut and right of it after it, by more than 40 degrees: viewers think the things have moved
COLOR    with --pictures: the same part of the product is much lighter or darker in one shot than in another (grey metal that turns silver in one shot). With four
         parts or more, what all of them have in common is taken off first: a shot that is dark as a whole is no fault. Also one liquid that is pale in one
         shot and deep in the next, which nobody notices as long as the shots are judged one by one
CUT      two neighboring shots show the product nearly the same size from nearly the same side: the cut looks like a stumble, not like a choice

shots.py may say what is meant: MAY_CROP = {"C"}, MAY_BE_SMALL = {"A"} (also crowded on purpose), OPEN = {"A"} (nothing behind the product on purpose),
CUT_OK = {"A-B"}, LATER = {"A-B"}, SUBJECT = "piece*,carton" (what counts as the product; by default everything in the collection "product"), or one per shot
where they differ: SUBJECT = {"E": "plug*,cable*"}."""
import argparse
import fnmatch
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
import render_shots  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Vector  # noqa: E402
from tvc_common import fresh, only_haze, png_complete, result, script_args, see_through, stale, stills  # noqa: E402

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--shots")
p.add_argument("--subject")
p.add_argument("--every", type=int, default=1)
p.add_argument("--pictures", help="folder in out/ with rendered frames, such as still or preview")
a = p.parse_args(script_args())
m = render_shots.film()
S = m.SHOTS
pick = a.shots.split(",") if a.shots else list(S)
if set(pick) - set(S):
    sys.exit(f"No shot {', '.join(set(pick) - set(S))}")
faults, ends, rays, state, measured, share, tone, mist, drink = [], {}, 0, {}, 0, {}, {}, {}, {}


def haze(o):
    if o.name not in mist:
        mist[o.name] = only_haze(o)
    return mist[o.name]


def things(objs):
    """name: (middle, size, places of the grains) of everything drawn on this frame, mm"""
    dg, out = bpy.context.evaluated_depsgraph_get(), {}
    for o in objs:
        if o.hide_render or not o.visible_camera or not (o.visible_shadow or o.visible_diffuse or o.visible_glossy) or o.get("rides"):          # light cards and painted backgrounds belong to one shot's light and camera; bubbles go with their liquid
            continue
        M, b = np.array(o.evaluated_get(dg).matrix_world), np.array([c[:] for c in o.bound_box])
        g = None
        if "velocity" in o.data.attributes and "rad" in o.data.attributes:
            g = np.empty(len(o.data.vertices) * 3, np.float32)
            o.data.vertices.foreach_get("co", g)
            g = (g.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]) / render_shots.K.UNIT
            r = np.empty(len(g), np.float32)
            o.data.attributes["rad"].data.foreach_get("value", r)
            out[o.name] = g.mean(0), (1 if "pick" in o.data.attributes else 2) * r / render_shots.K.UNIT, g, plain(o.name, g, dg)             # rad is the width of a grain that has a shape (pick), else the radius of a ball
        else:
            out[o.name] = (M[:3, :3] @ b.mean(0) + M[:3, 3]) / render_shots.K.UNIT, float(np.linalg.norm(M[:3, :3] @ np.ptp(b, axis=0))) / render_shots.K.UNIT, None
            if liquid(o) or o.get("film"):
                out[o.name] += (plain(o.name, points(o) / render_shots.K.UNIT, dg) if len(o.data.vertices) else 0.0,)
    return out


def liquid(o):
    """a computed liquid: its points carry a radius and a speed"""
    return o.type == "MESH" and {"go", "rad"} <= set(o.data.attributes.keys())


def points(o):
    p = np.empty(len(o.data.vertices) * 3, np.float32)
    o.data.vertices.foreach_get("co", p)
    M = np.array(o.matrix_world)
    return p.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]


def wetness():
    """how much of each wet picture (an image called wet_...) is wet on this frame"""
    out = {}
    for im in bpy.data.images:
        if im.name.startswith("wet_") and im.source == "GENERATED":
            v = np.empty(len(im.pixels), np.float32)
            im.pixels.foreach_get(v)
            out[im.name] = float((v[::4] > .5).mean())
    return out


def shade(o, L, sc, cam, dg):
    """mean L*, a*, b* of a liquid in a rendered picture, from the cells it fills and nothing stands before; None when it fills too few"""
    ny, nx = L.shape[:2]
    p, r = points(o), np.empty(len(o.data.vertices), np.float32)
    o.data.attributes["rad"].data.foreach_get("value", r)
    I, P = np.array(cam.matrix_world.inverted()), np.array(cam.calc_matrix_camera(dg, x=sc.render.resolution_x, y=sc.render.resolution_y))
    c = np.c_[p, np.ones(len(p))] @ I.T
    q = c @ P.T
    ok = (c[:, 2] < -cam.data.clip_start) & (np.abs(q[:, 0]) < q[:, 3] * .999) & (np.abs(q[:, 1]) < q[:, 3] * .999)
    p, c, q, r = p[ok], c[ok], q[ok], r[ok]
    i, j = ((q[:, 0] / q[:, 3] + 1) / 2 * nx).astype(int), ((q[:, 1] / q[:, 3] + 1) / 2 * ny).astype(int)
    size = r * P[0, 0] / q[:, 3] * nx / 2                    # radius in cells
    full = np.bincount(j * nx + i, 3.14 * size ** 2, ny * nx)
    front = np.full(ny * nx, -1)
    back = np.argsort(c[:, 2])                                # the nearest one last, so it stays
    front[(j * nx + i)[back]] = back
    eye, C = cam.matrix_world.translation, []
    for k in np.nonzero(full > 1.5)[0]:
        s = Vector(p[front[k]].tolist())
        a = s + cam.matrix_world.to_3x3() @ Vector((0, 0, 1)) * -c[front[k], 2] if cam.data.type == "ORTHO" else eye
        g = sc.ray_cast(dg, a, (s - a).normalized(), distance=max((s - a).length - 2 * float(r[front[k]]), 0))
        if not g[0] or see_through(g[4]) or not g[4].visible_camera:
            C.append(L[k // nx, k % nx])
    return np.mean(C, 0) if len(C) >= 12 else None


def plain(name, g, dg):
    """share of a cloud's grains that the camera sees on this frame: in the picture and nothing before them"""
    sc, clear, k = bpy.context.scene, {}, 0
    cam, some = sc.camera, np.linspace(0, len(g) - 1, min(len(g), 80)).astype(int)
    ahead = (cam.matrix_world.to_3x3() @ Vector((0, 0, -1))).normalized()
    for i in some:
        p = Vector(g[i].tolist()) * render_shots.K.UNIT
        x, y, z = world_to_camera_view(sc, cam, p)
        if z <= 0 or not (0 < x < 1 and 0 < y < 1):
            continue
        o = p - ahead * z if cam.data.type == "ORTHO" else cam.matrix_world.translation.copy()
        way, cover = (p - o).normalized(), False
        for _ in range(40):                     # glass, haze and light cards that the camera does not show are no cover
            hit = sc.ray_cast(dg, o, way, distance=max((p - o).length - render_shots.K.mm(1), 0))
            if not hit[0]:
                break
            q = hit[4]
            if q.name not in clear:
                clear[q.name] = q.name == name or not q.visible_camera or q.hide_render or see_through(q)
            if not clear[q.name]:
                cover = True
                break
            o = hit[1] + way * render_shots.K.mm(.01)
        k += not cover
    return k / len(some)


def moved(a, b, step):
    """share of a thing that lies elsewhere, and how far, beyond what one more frame of its own movement explains"""
    if a[2] is not None:
        if b[2] is None or len(a[2]) != len(b[2]):
            return 1.0, 0.0
        d = np.linalg.norm(a[2] - b[2], axis=1) - 1.5 * (np.linalg.norm(step[2], axis=1) if np.ndim(step[2]) else 0) - np.maximum(a[1], .5)
        return float((d > 0).mean()), float(np.linalg.norm(a[2] - b[2], axis=1).max())
    d = float(np.linalg.norm(a[0] - b[0]))
    return float(d > .3 * min(a[1], b[1]) + 1.5 * float(np.linalg.norm(step[0])) + .5), d


def fault(kind, text):
    faults.append(kind)
    print(f"{kind:<9}{text}")


def lab(a):
    """display colors 0-1 to L*, a*, b*"""
    a = np.where(a <= .04045, a / 12.92, ((a + .055) / 1.055) ** 2.4) @ np.array([[.4124, .2126, .0193], [.3576, .7152, .1192], [.1805, .0722, .9505]]) / (.9505, 1, 1.089)
    f = np.where(a > .008856, np.cbrt(a), 7.787 * a + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def owners(nx, ny, w, h, sc, dg, cam, lo, hi, depth, persp, mine=()):
    """(the name of the thing the camera sees in every cell of a grid whose cells are w x h of the picture (shares), from the bottom left, "" where it sees nothing;
    {name: (object, where it stands)}). Glass before the product is looked through; without the product behind it, it counts itself. Haze never counts"""
    who, met, glass, M, R = np.full((ny, nx), "", object), {}, {}, cam.matrix_world, cam.matrix_world.to_3x3()
    for j in range(ny):
        for i in range(nx):
            t = Vector((lo[0] + (hi[0] - lo[0]) * (i + .5) * w, lo[1] + (hi[1] - lo[1]) * (j + .5) * h, -depth))
            o, d = (M.translation, R @ t) if persp else (M @ Vector((t.x, t.y, 0)), R @ Vector((0, 0, -1)))
            d.normalize()
            o, first = o + d * cam.data.clip_start, ""
            for _ in range(24):
                g = sc.ray_cast(dg, o, d)
                if not g[0]:
                    break
                n = g[4].name
                if n not in met:
                    met[n], glass[n] = (g[4], g[5].copy()), see_through(g[4])
                if n in mine or not glass[n]:
                    who[j, i] = n if n in mine or not first else first
                    break
                first = first or ("" if haze(g[4]) else n)
                o = g[1] + d * render_shots.K.mm(.01)
            who[j, i] = who[j, i] or first
    return who, met


def nothing_there(sc, dg, o, d):
    """does this view ray leave the set? A box of haze around everything is no wall"""
    for _ in range(12):
        g = sc.ray_cast(dg, o, d)
        if not g[0]:
            return True
        if not haze(g[4]):
            return False
        o = g[1] + d * render_shots.K.mm(.01)
    return False


def kind(name):
    """slide-07.001 and slide-12 are both slides, pile_012_piece and pile_013_piece belong to one heap"""
    return re.sub(r"[\s._-]*\d+(\.\d+)?$", "", re.sub(r"_\d{3}(?=_)", "", re.sub(r"\.\d{3}$", "", name))) or name


def colors(file, long=110):
    """a rendered picture as L*, a*, b* in cells, from the bottom left, and the size of a cell as shares of the picture"""
    im = bpy.data.images.load(str(file))
    im.colorspace_settings.name = "Non-Color"
    w, h = im.size
    px = np.empty(w * h * 4, np.float32)
    im.pixels.foreach_get(px)
    bpy.data.images.remove(im)
    nx, ny = (long, round(long * h / w)) if w > h else (round(long * w / h), long)
    s = w // nx
    px = px.reshape(h, w, 4)[:ny * s, :nx * s, :3]
    return lab(px.reshape(ny, s, nx, s, 3).mean((1, 3))), s / w, s / h


def melts(C, on):
    """share of the product's outline whose color lies close to the background's right next to it (difference under 12, where 2 is just visible)"""
    ny, nx = on.shape
    near = []                   # one cell inside the edge against one cell outside it; the cell on the edge itself is a mixture
    for dy, dx in ((0, 1), (1, 0)):
        for A, B in ((on, C), (on[::-1, ::-1], C[::-1, ::-1])):
            a, b, c = A[:ny - 3 * dy, :nx - 3 * dx], A[dy:ny - 2 * dy, dx:nx - 2 * dx], A[2 * dy:ny - dy, 2 * dx:nx - dx]
            e = a & b & ~c & ~A[3 * dy:, 3 * dx:]
            near.append(np.linalg.norm(B[:ny - 3 * dy, :nx - 3 * dx][e] - B[3 * dy:, 3 * dx:][e], axis=-1))
    near = np.concatenate(near)
    return (float((near < 12).mean()), len(near)) if len(near) > 12 else (0.0, len(near))


good = None
if a.pictures == "still":           # a still keeps its number when the shots before it change, and then shows another moment
    good, other = stills(render_shots.K.CFG["root"], S)
    good = fresh(render_shots.K.CFG["root"], good)
    if other:
        print(f"  NOT MEASURED: still {', '.join(map(str, other))}, rendered before the shots got other numbers, shows another moment now")
for n in pick:
    mist.clear()
    render_shots.prepare(n, 1)
    sc, first, last = bpy.context.scene, *S[n]
    render_shots.set_frame(first)
    dg = bpy.context.evaluated_depsgraph_get()
    drawn = [o for o in sc.objects if o.type == "MESH" and not any(c.hide_render for c in o.users_collection)]
    want = a.subject or getattr(m, "SUBJECT", None)
    want = want.get(n) if isinstance(want, dict) else want
    curves = [o for o in sc.objects if (o.type in ("FONT", "CURVE", "SURFACE") or o.instance_type == "COLLECTION") and not any(c.hide_render for c in o.users_collection)]         # letters, a cable, a placed collection: seen, but without points to follow
    words = [o for o in drawn + curves if o.name.lower().startswith("words")]
    sub = [o for o in drawn if (any(fnmatch.fnmatchcase(o.name, q) for q in want.split(",")) if want else any(c.name == "product" for c in o.users_collection))]
    extra = [o for o in curves if (any(fnmatch.fnmatchcase(o.name, q) for q in want.split(",")) if want else any(c.name == "product" for c in o.users_collection))]
    whole_ = {o.name for o in sub + extra} | {q.name for o in extra if o.instance_type == "COLLECTION" and o.instance_collection for q in o.instance_collection.all_objects}
    if extra:
        print(f"  NOT MEASURED, size, crop and distance to the edge of {', '.join(o.name for o in extra)}: a curve, a text or a placed collection. Only its area counts for the product. Convert it to a mesh to have it followed")
    if not sub:
        sys.exit(f"Shot {n}: nothing to follow. Name it with --subject or SUBJECT in shots.py; objects: {', '.join(o.name for o in drawn[:20])}")
    P = []
    for o in sub:
        me = o.evaluated_get(dg).to_mesh()
        v = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", v)
        o.evaluated_get(dg).to_mesh_clear()
        v = v.reshape(-1, 3)
        if not len(v):              # powder, or a part that only scatters copies: its grains are in the mesh before the nodes
            v = np.array([q.co[:] for q in o.data.vertices] or [q[:] for q in o.bound_box], np.float32)
        P.append(np.concatenate([v[::max(len(v) // 300, 1)], [v[i] for k in range(3) for i in (v[:, k].argmin(), v[:, k].argmax())]]))

    def as_filmed():                # rays must meet what the film shows, nothing else
        for o in sc.objects:
            h = o not in drawn and o not in curves or o.hide_render or not o.visible_camera
            if o.hide_viewport != h:
                o.hide_viewport = h
        bpy.context.view_layer.update()

    def go(f):                      # what is switched off in the viewport is not evaluated any more, so a thing that appears later would keep its old state
        for o in drawn + curves:
            if o.hide_viewport:
                o.hide_viewport = False
        render_shots.set_frame(f)
    three, pics = (first, (first + last) // 2, last), []
    if a.pictures:                  # every still of the shot; out of many pictures those nearest to the first, middle and last frame
        pics = good[n] if good is not None else [f for f in range(first, last + 1) if png_complete(render_shots.K.CFG["root"] / "out" / a.pictures / f"{f:04d}.png")]
        if good is None and pics and (new := stale(render_shots.K.CFG["root"], render_shots.K.CFG["root"] / "out" / a.pictures / f"used-{n}.json")):
            print(f"note: {', '.join(new[:4])} changed after the pictures of shot {n} in out/{a.pictures} were made. If the change reaches this shot, they show something else than the scene they are measured with")
        pics = sorted({min(pics, key=lambda q: abs(q - f)) for f in three}) if len(pics) > 6 else pics
        if not pics:
            print(f"shot {n}: NOT MEASURED against the background and the other shots, there is no picture of it in out/{a.pictures}")
    F = sorted({*range(first, last + 1, a.every), *three, *pics})
    W, near, lost, was, edge, seen, sheets = [], [], [], None, (1.0, first, ""), [], set()
    for f in F:
        go(f)
        as_filmed()
        dg = bpy.context.evaluated_depsgraph_get()
        cam = sc.camera.evaluated_get(dg)
        C = np.array(cam.matrix_world)
        c = np.array([q[:] for q in cam.data.view_frame(scene=sc)])
        lo, hi, depth = c[:, :2].min(0), c[:, :2].max(0), -c[0, 2]
        persp = cam.data.type == "PERSP"
        inv = np.linalg.inv(C)
        X, mid, feet = [], [], []
        for o, v in zip(sub, P):
            if o.hide_render:
                continue
            M = np.array(o.evaluated_get(dg).matrix_world)
            w = v @ M[:3, :3].T + M[:3, 3]
            mid.append((w.min(0) + w.max(0)) / 2)
            feet.append((*mid[-1][:2], float(w[:, 2].min())))
            X.append(w @ inv[:3, :3].T + inv[:3, 3])
        X = np.concatenate(X) if X else np.zeros((0, 3))
        low = min((w for w in feet), key=lambda q: q[2], default=())
        X = X[X[:, 2] < -cam.data.clip_start]
        if len(X):
            q = X[:, :2] / (-X[:, 2:] / depth if persp else 1)
            q = (q - lo) / (hi - lo)
            u0, v0, u1, v1 = *q.min(0), *q.max(0)
        else:
            u0 = v0 = u1 = v1 = -9.0
        ctr = np.mean(mid, 0) if mid else np.zeros(3)
        for o in words:
            if o.hide_render:
                continue
            q = np.array([world_to_camera_view(sc, cam, o.matrix_world @ Vector(k)) for k in o.evaluated_get(dg).bound_box])
            if (q[:, 2] <= 0).any() or q[:, 0].max() <= 0 or q[:, 1].max() <= 0 or max(q[:, 0].min(), q[:, 1].min()) >= 1:         # outside the picture altogether
                continue
            if np.ptp(q[:, 0]) > .97 and o.type == "MESH" and len(o.data.vertices) <= 4:            # a picture of words hung before the whole frame: its box says nothing about the letters
                sheets.add(o.name)
            else:
                edge = min(edge, (float(min(q[:, :2].min(), 1 - q[:, :2].max())), f, o.name))
        W.append((u0, v0, u1, v1, *((C[:3, 3] - ctr) / max(np.linalg.norm(C[:3, 3] - ctr), 1e-9)), np.linalg.norm(C[:3, 3] - ctr)))
        # how near is the camera to anything
        here, best = Vector(C[:3, 3]), (1e9, "")
        for o in drawn:
            if o.hide_viewport:
                continue
            e = o.evaluated_get(dg)
            M = e.matrix_world
            r = max((M @ Vector(k) - M @ Vector(e.bound_box[0])).length for k in e.bound_box)
            if r < 1e-9 or haze(o):            # scaled down to nothing: not there yet
                continue
            d = (M @ Vector(e.bound_box[0]) - here).length - r
            if d < best[0]:
                ok, at, _, _ = e.closest_point_on_mesh(M.inverted() @ here)
                if ok:
                    best = min(best, ((M @ at - here).length, o.name))
        if f in three or f in pics:
            mine, L = whole_, None
            if f in pics:
                L, w, h = colors(render_shots.K.CFG["root"] / "out" / a.pictures / f"{f:04d}.png")
                who, met = owners(L.shape[1], L.shape[0], w, h, sc, dg, cam, lo, hi, depth, persp, mine)
            else:
                k = 40 / max(hi - lo)
                nx, ny = (max(round(float(v * k)), 1) for v in hi - lo)
                who, met = owners(nx, ny, 1 / nx, 1 / ny, sc, dg, cam, lo, hi, depth, persp, mine)
            rays += who.size
            on = np.isin(who, list(mine))
            wide = float((hi - lo)[0]) / (depth if persp else 1) * (float(W[-1][7]) if persp else 1)          # of the picture, at the product
            under = ""
            if len(low):                        # what the product stands on is its ground, not a thing beside it
                g = sc.ray_cast(dg, Vector(low) + Vector((0, 0, render_shots.K.mm(2))), Vector((0, 0, -1)), distance=render_shots.K.mm(12))
                for _ in range(8):
                    if not g[0] or g[4].name not in mine:
                        break
                    g = sc.ray_cast(dg, g[1] - Vector((0, 0, render_shots.K.mm(.01))), Vector((0, 0, -1)), distance=render_shots.K.mm(12))
                under = g[4].name if g[0] and g[4].name not in mine else ""
            other = {}
            for name in set(who.ravel()) - mine - {"", under}:
                o, M = met[name]
                if max((M @ Vector(o.bound_box[i]) - M @ Vector(o.bound_box[j])).length for i, j in ((0, 6), (1, 7), (2, 4), (3, 5))) < 4 * wide and name not in {k.name for k in words}:          # larger things are the room, the table, the sky
                    other[kind(name)] = other.get(kind(name), 0) + (who == name)
            if f in three:
                seen.append((float(on.mean()), {k: float(v.mean()) for k, v in other.items()}, under))
        if f in pics:
            measured += 1
            melt, k = melts(L, on)
            if k > 12:
                print(f"  frame {f}: {melt:.0%} of the product's outline is hard to tell from the background")
            else:
                print(f"  frame {f}: NOT MEASURED, whether the product stands out from the background: too little of its outline is seen (hidden, very small, or thin like a chain). Look for yourself")
            if melt > .34:
                fault("MELTS IN", f"shot {n}, frame {f}: {melt:.0%} of the outline has nearly the color behind it. Darken or move the background there, or give the edge a rim light")
            if on.sum() > 20:
                strong = lambda x: float(np.hypot(L[x][:, 1], L[x][:, 2]).mean())
                loud = [k + (" (brighter)" if L[v > 0][:, 0].mean() > L[on][:, 0].mean() + 15 else " (more colorful)") for k, v in other.items() if v.mean() > .01 and (L[v > 0][:, 0].mean() > L[on][:, 0].mean() + 15 or strong(v > 0) > strong(on) + 20)]
                if loud:
                    print(f"  frame {f}: louder than the product: {', '.join(loud)}. Is that where the eye should go?")
                for name in mine:
                    if (who == name).sum() >= 40:
                        tone.setdefault(name, {}).setdefault(n, []).append(float(L[who == name][:, 0].mean()))
            for o in sc.objects:
                if liquid(o) and not o.hide_render and len(o.data.vertices) and (c := shade(o, L, sc, cam, dg)) is not None:
                    drink.setdefault(o.name, {}).setdefault(n, []).append(c)
        if pics and f == last and f not in pics:
            print(f"  NOT MEASURED, whether the product stands out on the last frame, where it is judged: out/{a.pictures}/{f:04d}.png is missing. render_shots.py -- --shot {n} --frames {f}")
        if was is not None:
            near.append((min(best[0], was[1][0]) - (here - was[0]).length / 2, f, (best if best[0] < was[1][0] else was[1])[1]))
        was = (here, best)
        if f in (first, last) or (f - first) % 8 == 0:
            miss, total = [], 0
            for i in range(17):
                for j in range(13):
                    t = Vector((lo[0] + (hi[0] - lo[0]) * (i + .5) / 17, lo[1] + (hi[1] - lo[1]) * (j + .5) / 13, c[0, 2]))
                    o, d = (cam.matrix_world @ Vector((t.x, t.y, 0)), cam.matrix_world.to_3x3() @ Vector((0, 0, -1))) if not persp else (here, cam.matrix_world.to_3x3() @ t)
                    total += 1
                    if nothing_there(sc, dg, o + d.normalized() * cam.data.clip_start, d.normalized()):
                        miss.append((i, j))
            rays += total
            if miss:
                lost.append((f, len(miss), total, ("left" if np.mean(miss, 0)[0] < 5.5 else "right" if np.mean(miss, 0)[0] > 10.5 else "") + (" top" if np.mean(miss, 0)[1] > 8 else " bottom" if np.mean(miss, 0)[1] < 4 else "")))
    W = np.array(W)
    margin = np.min([W[:, 0], W[:, 1], 1 - W[:, 2], 1 - W[:, 3]], 0)
    inside = (W[:, 2] > 0) & (W[:, 3] > 0) & (W[:, 0] < 1) & (W[:, 1] < 1)
    tall = W[:, 3] - W[:, 1]
    whole = margin >= 0
    k = int(margin.argmin())
    box_ = np.stack([np.clip(np.minimum(W[:, 2 + i], 1) - np.maximum(W[:, i], 0), 0, 1) for i in (0, 1)], 1)
    share[n], area = float(box_.max()), float(np.mean([q[0] for q in seen]))
    other = {k: float(np.mean([q[1].get(k, 0) for q in seen])) for k in {k for q in seen for k in q[1]}}
    beside = sum(other.values())                # the whole heap, also when each piece is a speck
    other = dict(sorted(((k, v) for k, v in other.items() if v > .003), key=lambda q: -q[1]))
    stands = sorted({q[2] for q in seen} - {""})
    print(f"shot {n}: the product is {100 * tall.min():.0f}-{100 * tall.max():.0f}% of the picture's height and {100 * box_[:, 0].min():.0f}-{100 * box_[:, 0].max():.0f}% of its width, about {area:.0%} of its area, " + (f"never closer to the edge than {100 * margin[k]:.0f}% (frame {F[k]})" if whole.all() else "cut by the frame all the time" if not whole.any() else f"whole on {whole.sum()} of {len(F)} frames looked at"))
    print("  beside it: " + (", ".join(f"{k} {v:.1%}" for k, v in list(other.items())[:8]) + (f" and {len(other) - 8} more" if len(other) > 8 else "") if other else "nothing but the room") + (f"; it stands on {', '.join(stands)}, which does not count" if stands else ""))
    if n not in getattr(m, "MAY_BE_SMALL", ()):
        if share[n] < .33:
            fault("SMALL", f"shot {n}: even at its largest the product takes only {share[n]:.0%} of the picture. Go closer, or say what the space is for: MAY_BE_SMALL = {{'{n}'}}")
        if beside > max(area, .05):
            fault("CROWDED", f"shot {n}: other things take {beside:.0%} of the picture, the product {area:.0%}. Which of them does the shot need?")
    if sheets:
        print(f"  NOT MEASURED, how close the letters come to the edge: {', '.join(sheets)} fills the whole width. Look at the last frame, and leave 6% on each side")
    if edge[0] < .05:
        fault("WORDS", f"shot {n}: {edge[2]} is {f'{100 * edge[0]:.1f}% from the edge' if edge[0] >= 0 else 'cut by the edge'} on frame {edge[1]}")
    if whole.any() and not whole.all() and n not in getattr(m, "MAY_CROP", ()):
        cut = [f for f, w, i in zip(F, whole, inside) if not w and i]
        if cut:
            fault("CROPPED", f"shot {n}: cut by the frame on frames {cut[0]}-{cut[-1]}, whole on others. Pull back, or go so close that the crop is a choice")
    if whole.all() and margin[k] < .05:
        fault("TIGHT", f"shot {n}: {100 * margin[k]:.1f}% from the edge at frame {F[k]}")
    for i, f in ((0, first), (-1, last)):
        if not inside[i]:
            fault("EMPTY", f"shot {n}: the product is not in the picture on frame {f}")
    if lost and n not in getattr(m, "OPEN", ()):
        w = max(lost, key=lambda q: q[1])
        fault("SET END", f"shot {n}: {w[1]} of {w[2]} view rays meet nothing on frame {w[0]}{', ' + w[3].strip() if w[3].strip() else ''} (seen on frames {lost[0][0]}-{lost[-1][0]}). Black on purpose: OPEN = {{'{n}'}}")
    if near and min(near)[0] < render_shots.K.mm(5):
        d, f, o = min(near)
        fault("TOO NEAR", f"shot {n}: {max(d, 0) / render_shots.K.UNIT:.1f} mm from {o} around frame {f}")
    S4, wets = {}, {}
    for i, f in enumerate((first, min(first + 1, last), max(last - 1, first), last)):
        go(f)
        S4[i], wets[i] = things([o for o in drawn if o.name in sc.objects]), wetness()
    way = {}
    for q in S4[0]:
        way[q] = [(S4[j][q][0] - S4[i][q][0], 0, S4[j][q][2] - S4[i][q][2] if S4[i][q][2] is not None else 0) if q in S4[i] and q in S4[j] else (np.zeros(3), 0, 0) for i, j in ((0, 1), (2, 3))]
    state[n] = S4[0], S4[3], way, {o.name for o in sub}, wets[0], wets[3]
    v = lambda i, j: (W[j, 0] + W[j, 2] - W[i, 0] - W[i, 2]) / 2 / max(abs(F[j] - F[i]), 1)
    ends[n] = [(W[0], v(0, min(4 // a.every + 1, len(F) - 1)), inside[0]), (W[-1], v(max(len(F) - 2 - 4 // a.every, 0), len(F) - 1), inside[-1])]
order = list(S)
for n, k in zip(order, order[1:]):
    if n not in ends or k not in ends:
        continue
    (A, va, ia), (B, vb, ib) = ends[n][1], ends[k][0]
    a0, b0, wa, wb = state[n][1], state[k][0], state[n][2], state[k][2]
    both = [q for q in a0 if q in b0]
    big = max((q for q in both if q in state[n][3]), key=lambda q: float(np.max(a0[q][1])), default=None)
    same = big and moved(a0[big], b0[big], wa.get(big, [(np.zeros(3), 0, 0)] * 2)[1])[0] == 0           # the product stands in the same place on both sides
    if same and f"{n}-{k}" not in getattr(m, "LATER", ()):
        off = {}
        for q in both:
            zero = [(np.zeros(3), 0, 0)] * 2
            one, two = wa.get(q, zero)[1], wb.get(q, zero)[0]
            part, d = moved(a0[q], b0[q], max(one, two, key=lambda s: float(np.linalg.norm(s[2] if np.ndim(s[2]) else s[0]))))
            if part > .2:
                off[q] = part, d
        gone = [q for q in a0 if q not in b0], [q for q in b0 if q not in a0]
        for q in gone[0] + gone[1]:
            t = a0.get(q) or b0.get(q)
            if len(t) > 3 and t[3] > (.05 if t[2] is not None else .15):           # grains parked out of sight change nothing in the picture
                off[q] = 1.0, 0.0
        if off:
            fault("STATE", f"{n}-{k}: {len(off)} of {len({*a0, *b0})} things lie elsewhere after the cut: " + ", ".join(f"{q} ({('only ' + ('before' if q in a0 else 'after') + ' the cut' if q not in both else 'another number of grains') if d == 0 else f'{d:.0f} mm' + (f', {s:.0%} of its grains' if s < 1 else '')})" for q, (s, d) in list(off.items())[:6]))
        dry = [q[4:] for q, v in state[n][5].items() if v > .01 and state[k][4].get(q, 0) < .5 * v]
        if dry:
            fault("STATE", f"{n}-{k}: what the liquid had made wet ({', '.join(dry)}) is dry again after the cut. Give the next shot the same wet picture")
        for q, side in zip(gone, ("before", "after")):
            if q:
                print(f"  only {side} the cut: {', '.join(q[:10])}{' ...' if len(q) > 10 else ''}. Fine for things out of the picture, otherwise something disappears")
    if not (ia and ib):
        print(f"cut {n}-{k}: the product is not on both sides of it")
        continue
    size = (B[3] - B[1]) / max(A[3] - A[1], 1e-6)
    size = max(size, 1 / max(size, 1e-6))
    turn = math.degrees(math.acos(max(-1, min(1, float(A[4:7] @ B[4:7])))))
    print(f"cut {n}-{k}: the size changes {size:.2f} times, the side by {turn:.0f} degrees" + (", the movement across the picture turns around" if va * vb < 0 and min(abs(va), abs(vb)) > .003 else ""))
    if f"{n}-{k}" in getattr(m, "CUT_OK", ()):
        continue
    flat = [float(np.hypot(*q[4:6])) for q in (A, B)]
    one, two = (math.degrees(math.atan2(q[4], -q[5])) for q in (A, B))
    if same and min(flat) > .35 and one * two < 0 and 40 < min(abs(one - two), 360 - abs(one - two)) and (max(abs(one), abs(two)) <= 100 or min(abs(one - two), 360 - abs(one - two)) < 140):         # from straight above there is no left and right, and from front to back is no change of side
        fault("SIDE", f"{n}-{k}: the camera stands {abs(one):.0f} degrees {'left' if one < 0 else 'right'} of the product's front before the cut, {abs(two):.0f} {'left' if two < 0 else 'right'} after it. Stay on one side, or go across within a shot")
    if size < 1.05 and turn < 3:
        print("  almost the same picture on both sides: fine for a light or product change in place, otherwise join the two shots")
    elif size < 1.3 and turn < 30:
        fault("CUT", f"{n}-{k} looks like a stumble: change the size by a third or more, or the side by 30 degrees")
tone = {name: {n: float(np.mean(v)) for n, v in T.items()} for name, T in tone.items()}
shift = {}                          # by how much all parts together are brighter or darker in a shot than elsewhere: that is the light of the shot, not a mirror in one part
if len(tone) > 3:
    for n in {n for T in tone.values() for n in T}:
        d = [T[n] - np.median(list(T.values())) for T in tone.values() if n in T and len(T) > 1]
        shift[n] = float(np.median(d)) if len(d) > 3 else 0.0
    if any(abs(v) > 12 for v in shift.values()):
        print("all parts together are brighter or darker in " + ", ".join(f"shot {n} (by {v:+.0f} of 100)" for n, v in shift.items() if abs(v) > 12) + ". Fine if that shot is meant so; the parts are compared without it")
for name, T in tone.items():
    even = {n: v - shift.get(n, 0) for n, v in T.items()}
    lo, hi = min(even, key=even.get), max(even, key=even.get)
    if len(T) > 1:
        print(f"{name}: brightness (L*, 0-100) " + ", ".join(f"{n} {v:.0f}" for n, v in T.items()))
        if even[hi] - even[lo] > 20:
            fault("COLOR", f"{name} is {T[hi]:.0f} bright in shot {hi} and {T[lo]:.0f} in shot {lo}: the same part looks like another material. Usually one lamp mirrors in it from that side; give that shot its own strength for it")
for name, T in drink.items():
    T = {n: np.mean(v, 0) for n, v in T.items()}
    if len(T) > 1:
        print(f"{name}: color (L* a* b*) " + ", ".join(f"{n} {v[0]:.0f} {v[1]:.0f} {v[2]:.0f}" for n, v in T.items()))
    for n, k in zip(list(T), list(T)[1:]):
        far = float(np.linalg.norm(T[n] - T[k]))
        if far > 18:
            fault("COLOR", f"{name} is another color in shot {n} than in shot {k} (difference {far:.0f}, 2 is just visible): the same drink, but other lamps behind it. Give both shots the same light through the liquid")
few = [n for n, v in share.items() if v < .5 and n not in getattr(m, "MAY_BE_SMALL", ())]
if len(share) > 1 and len(few) > len(share) / 2 and "SMALL" not in faults:
    fault("SMALL", f"in {len(few)} of {len(share)} shots the product takes less than half of the picture's height and width: {', '.join(f'{n} {share[n]:.0%}' for n in few)}. How much has it in the maker's film or campaign pictures?")
if a.pictures and not measured:
    sys.exit(f"--pictures {a.pictures}: there is no picture of these shots in out/{a.pictures}, nothing was measured")
result(f"followed {len(pick)} shots, {rays} view rays" + (f", {measured} pictures" if a.pictures else "") + f": {len(faults)} things to look at" + (f" ({', '.join(f'{faults.count(k)} {k}' for k in dict.fromkeys(faults))})" if faults else ""))
