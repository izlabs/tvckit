# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender: finds objects that cut into each other and parts that touch nothing. Read-only.

How the product itself fits together, every pair of parts:
  python run_blender.py check_collisions.py -- --fit [--allow 0.3] [--gap 0.5]
Inside a film shot, on every frame and between frames:
  python run_blender.py check_collisions.py -- --shot A "body*,floor" "ice*,glass" [--sub 4] [--allow 0.5] [--frames 20-60]
Many rigid pieces (sweets, beans, fries against each other and their container), hundreds of times faster:
  python run_blender.py check_collisions.py -- --shot A "piece*,piece*" "piece*,box*" --points 1500 --rest 0

  Every argument is one pair "name,name", the one that moves first; a name with * means every object starting with it. --allow is the accepted depth, mm.
  --sub is the number of checks per frame. Objects with cloth, armature or shape keys are rebuilt at every check; add --deform
  when a shape changes in any other way, otherwise the first frame's shape is used. A shape that gets other faces on every frame has no TUNNEL check.
  --points N follows N points of every object and prepares each shape only once; it can miss a cut thinner than the spacing of the points.
  --rest F: things piled up at frame F already press into each other a little; report only what gets deeper than that.
  --marks: every impact in marks.json that names its two objects, mark(264, "land", 1, objects=["box*", "floor"]), must touch on that very frame.
  Pairs meant to sit inside each other go in the project's fit_allow.json: [["prong_*", "band", "prongs grow out of the band, see the side photo"]]

OVERLAP: surfaces cut into each other, with an estimated depth. TUNNEL: a point in the
material of the pair's first object, near its middle, passed clean through the second between two checks.
SELF: the wall of a glass or translucent part runs through itself, which shows as a dark band.
LOOSE: a part, or a group of joined parts, touching no other part (further than --gap mm). A gap between two neighbors that hang
together through a third part is NOT reported: look at such joints from an angle. --fit was used on one real product; LOOSE and SELF have only found faults
planted in samples."""
import argparse
import fnmatch
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Vector  # noqa: E402
from mathutils.bvhtree import BVHTree  # noqa: E402
from tvc_common import parse_frames, result, script_args  # noqa: E402


class Geo:
    """geometry with all modifiers applied, in world space"""

    def __init__(s, ob, dg, open_=None):
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        v = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", v)
        t = np.empty(len(me.loop_triangles) * 3, np.int32)
        me.loop_triangles.foreach_get("vertices", t)
        ev.to_mesh_clear()
        M = np.array(ev.matrix_world)
        s.v = v.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
        size = np.sort(np.ptp(v.reshape(-1, 3), axis=0) * np.linalg.norm(M[:3, :3], axis=0)) if len(v) else np.zeros(3)
        s.thin = float(size[0]) if size[0] > .01 * size[2] else np.inf          # how thick it is where it is thinnest; a flat sheet has no thickness to compare with
        s.t = t.reshape(-1, 3)
        if not len(s.v):                    # powder made of points: nothing to cut into
            s.v = M[:3, 3][None]
        s.lo, s.hi = s.v.min(0), s.v.max(0)
        s.tree = BVHTree.FromPolygons(s.v.tolist(), s.t.tolist())
        # test points: vertices, edge midpoints and face centers, so that objects with few vertices still get a depth
        c = s.v[s.t]
        s.pts = np.concatenate([s.v, c.mean(1), (c[:, 0] + c[:, 1]) / 2])
        s.open = s.is_open() if open_ is None else open_

    def welded(s):
        """the triangles with equal positions counted as one vertex: lathe poles are rows of equal vertices"""
        q = np.round((s.v - s.lo) / max(float((s.hi - s.lo).max()), 1e-12) * 1e6).astype(np.int64)
        return np.unique((q[:, 0] << 40) + (q[:, 1] << 20) + q[:, 2], return_inverse=True)[1].ravel()[s.t]

    def is_open(s):
        """a sheet (backdrop, plane, label) has no inside: some edge belongs to one face only"""
        w = s.welded()
        w = w[(w[:, 0] != w[:, 1]) & (w[:, 1] != w[:, 2]) & (w[:, 2] != w[:, 0])].astype(np.int64)
        e = np.sort(np.concatenate([w[:, [0, 1]], w[:, [1, 2]], w[:, [2, 0]]]), 1)
        return bool((np.unique(e[:, 0] * len(s.v) + e[:, 1], return_counts=True)[1] == 1).any())


def geometry(ob, dg):
    return Geo(ob, dg)


def boxes_near(a, b, gap):
    return (a.lo - gap <= b.hi).all() and (b.lo - gap <= a.hi).all()


def pick(a, b, gap, n):
    """points of a near b's bounding box, at most n of them, evenly spread"""
    q = a.pts[((a.pts >= b.lo - gap) & (a.pts <= b.hi + gap)).all(1)]
    return q[:: max(1, len(q) // n + 1)] if len(q) > n else q


def near(a, b, gap):
    """do two objects touch or come within gap of each other"""
    if not boxes_near(a, b, gap):
        return False
    if a.tree.overlap(b.tree):
        return True
    return any(y.tree.find_nearest(Vector(p), gap)[0] is not None for x, y in ((a, b), (b, a)) for p in pick(x, y, gap, 4000))


WAYS = [Vector(w).normalized() for w in ((.123, .456, .881), (-.71, .33, .62), (.54, -.81, -.23))]        # odd directions, to avoid running along mesh edges


def inside(tree, p, step):
    """is the point inside a closed surface? An odd number of walls on the way out; two of three directions must agree"""
    votes = 0
    for h in WAYS:
        o, k = p.copy(), 0
        while k < 200:
            hit = tree.ray_cast(o, h)
            if hit[0] is None:
                break
            k, o = k + 1, hit[0] + h * step
        votes += k % 2
        if votes == 2 or h is WAYS[1] and votes == 0:
            break
    return votes >= 2


def core(v, t, closed):
    """(point inside the material nearest to the middle, how far it lies under the surface). The middle of a lid, a ring or a cup is air, and air may pass through things"""
    mid, size = (v.min(0) + v.max(0)) / 2, max(float(np.ptp(v, axis=0).max()), 1e-12)
    tree = BVHTree.FromPolygons(((v - mid) / size).tolist(), t.tolist())            # around zero and of size 1, because Blender's rays count in 32 bits
    back = lambda q, d: (Vector(mid + np.array(q) * size), d * size)               # noqa: E731
    p, _, _, d = tree.find_nearest(Vector((0, 0, 0)))
    if p is None:
        return back((0, 0, 0), 0.0)
    if closed and inside(tree, Vector((0, 0, 0)), 1e-5):
        return back((0, 0, 0), d)
    if not closed or p.length < 1e-6:
        return back(p, 0.0)
    way = p.normalized()
    q = tree.ray_cast(p + way * 1e-5, way)[0]
    return back((p + q) / 2, (q - p).length / 2) if q is not None else back(p, 0.0)


def wall(tree, a, b, allow, hair):
    """one point's way from a to b against a surface: (did it go through, where to measure from next time). What rests a little too deep has not gone through;
    it is measured on from just before the wall, so that sinking further still counts"""
    way = (b - a).normalized()
    q, no, _, _ = tree.ray_cast(a, way, (b - a).length)
    if q is None:
        return False, b
    return (True, b) if abs((b - q).dot(no)) > allow else (False, q - way * hair)


def inside_depth(a, b, n=3000):
    """greatest depth of a's points inside b; when b is an open sheet, how far a reaches through it, on the side where less of it lies"""
    if b.open:
        side = [0.0, 0.0]
        if a.tree.overlap(b.tree):
            for p in a.pts[:: max(1, len(a.pts) // n + 1)]:
                q, no, _, d = b.tree.find_nearest(Vector(p))
                h = (Vector(p) - q).dot(no)
                if abs(h) > .9 * d:
                    side[h > 0] = max(side[h > 0], abs(h))
        return min(side)
    deep = 0.0
    for p in pick(a, b, 0, n):
        p = Vector(p)
        q, _, _, d = b.tree.find_nearest(p)
        if q is None or d <= deep:
            continue
        if inside(b.tree, p, max(d * 1e-3, 1e-7)):
            deep = d
    return deep


def cross(a, b):
    """None when they do not cut each other, otherwise the depth (0 = they cut but no point lies fully inside)"""
    if not boxes_near(a, b, 0):
        return None
    d = min(max(inside_depth(a, b), inside_depth(b, a)), a.thin, b.thin)          # raised marks on a coin are open pieces without a clear inside: 5 mm deep in a coin of 2 mm is no measurement
    return d if d > 0 or a.tree.overlap(b.tree) else None


lost, bare = [], {}


def there():
    """the meshes of this shot. hide_render of an object may be keyed, so it is asked on every frame and not here"""
    return [o for o in bpy.context.scene.objects if o.type == "MESH" and not any(c.hide_render for c in o.users_collection)]


def names(pat):
    """objects of this name or pattern. What a shot copies from the library is called cap.001, so without a match the number is left off"""
    def fits(all_):
        exact = [n for n in all_ if fnmatch.fnmatchcase(n, pat)]
        if any(not bpy.data.objects[n].hide_render for n in exact):
            return exact
        return [n for n in all_ if n in exact or fnmatch.fnmatchcase(n.rpartition(".")[0] if n[-3:].isdigit() else n, pat)]            # switched off itself, its copy may be on
    r = fits([o.name for o in there()])
    if not r and pat not in lost:
        lost.append(pat)
        if q := fits([o.name for o in bpy.context.scene.objects if o.type != "MESH"]):
            print(f"NOT CHECKED  {q[0]} is a {bpy.data.objects[q[0]].type.lower()}, only meshes are looked at: convert it to a mesh in shots.py")
        else:
            print(f"NOT FOUND  {pat}")
    for n in r:
        if n not in bare:
            bare[n] = {"rad", "velocity"} <= set(bpy.data.objects[n].data.attributes.keys())            # powder: points with a radius and a speed
            if bare[n]:
                print(f"NOT CHECKED  {n}: powder without faces. check_motion.py looks at its movement")
    return [n for n in r if not bare[n]]


def leave(text, looked=True):
    """the RESULT line; it fails when a name was not found or nothing was looked at, because a pair that was not looked at is not a pair without problems"""
    if lost:
        print(f"Meshes in this shot: {', '.join(sorted(o.name for o in there()))}")
        text += f"; NOT CHECKED, no such mesh: {', '.join(lost)}"
    result(text, ok=not lost and bool(looked))


def never(pairs):
    if pairs:
        print(f"NOT CHECKED  {', '.join(f'{x} <> {y}' for x, y in pairs[:8])}{' ...' if len(pairs) > 8 else ''}: never there at the same time on these frames (hide_render, scaled down to nothing, or without faces)")


def whole_frames(m):
    return "; whole frames only, because frame() in shots.py places things" if hasattr(m, "frame") else ""


def fit(a, mm):
    import scene_kit as K
    f = K.CFG["root"] / "fit_allow.json"
    ok = json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() else []
    allowed = lambda x, y: any(fnmatch.fnmatchcase(p, r[0]) and fnmatch.fnmatchcase(q, r[1]) for r in ok for p, q in ((x, y), (y, x)))
    dg = bpy.context.evaluated_depsgraph_get()
    G = {o.name: Geo(o, dg) for o in bpy.data.collections["product"].objects if o.type == "MESH" and not o.hide_render}
    if none := [n for n, q in G.items() if not len(q.t)]:
        print(f"NOT CHECKED  {', '.join(none)}: no faces")
        G = {n: q for n, q in G.items() if len(q.t)}
    if not G:
        sys.exit("The product has no objects")
    bad, skipped, pairs, link = 0, 0, 0, {n: set() for n in G}
    for x, y in itertools.combinations(G, 2):
        pairs += 1
        if near(G[x], G[y], a.gap / mm):
            link[x].add(y)
            link[y].add(x)
        d = cross(G[x], G[y])
        if d is not None and d * mm > a.allow:
            if allowed(x, y):
                skipped += 1
                continue
            bad += 1
            print(f"OVERLAP  {x} <> {y}  about {d * mm:.2f} mm deep")
        elif d == 0 and not allowed(x, y):
            print(f"touch    {x} <> {y}  surfaces cut very slightly, look again if the spot is visible")
    for n, g in G.items():
        clear = any(s.material and s.material.node_tree and any(q.type == "BSDF_PRINCIPLED" and max(q.inputs["Transmission Weight"].default_value, q.inputs["Subsurface Weight"].default_value) > .02 or q.type in ("BSDF_GLASS", "BSDF_REFRACTION") for q in s.material.node_tree.nodes) for s in bpy.data.objects[n].material_slots)
        if not clear or len(g.t) > 300000:
            continue
        w = g.welded()
        hit = [(i, j) for i, j in g.tree.overlap(g.tree) if i < j and not set(w[i]) & set(w[j])]
        if hit:
            bad += 1
            c = g.v[g.t[hit[0][0]]].mean(0) * mm
            print(f"SELF     {n}: {len(hit)} pairs of faces run through each other, near ({c[0]:.1f}, {c[1]:.1f}, {c[2]:.1f}) mm. Thicker than its smallest inner radius?")
    left, groups = set(G), []
    while left:         # group touching parts; more than one group means something is loose
        todo, g = [left.pop()], set()
        while todo:
            c = todo.pop()
            g.add(c)
            todo += [n for n in link[c] if n in left]
            left -= link[c]
        groups.append(g)
    groups.sort(key=len, reverse=True)
    for g in groups[1:]:
        bad += 1
        print(f"LOOSE    {', '.join(sorted(g))}: touches no other part of the product (more than {a.gap} mm away)")
    result(f"checked {len(G)} objects, {pairs} pairs: {bad} problems, {skipped} intentional pairs listed in fit_allow.json")


class Solid:
    """one shape in its own coordinates, prepared once and shared by every copy"""

    def __init__(s, ob, dg, n):
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        v, t = np.empty(len(me.vertices) * 3, np.float32), np.empty(len(me.loop_triangles) * 3, np.int32)
        me.vertices.foreach_get("co", v)
        me.loop_triangles.foreach_get("vertices", t)
        ev.to_mesh_clear()
        v, t = v.reshape(-1, 3), t.reshape(-1, 3)
        s.tree = BVHTree.FromPolygons(v.tolist(), t.tolist())
        c = np.concatenate([v, v[t].mean(1)])
        s.pts = c[np.random.default_rng(0).permutation(len(c))[:n]].astype(float)
        s.mid = (v.min(0) + v.max(0)) / 2
        s.r = float(np.linalg.norm(v - s.mid, axis=1).max())
        s.lo, s.hi = v.min(0), v.max(0)
        g = Geo.__new__(Geo)
        g.v, g.t, g.lo, g.hi = v, t, s.lo, s.hi
        s.open = g.is_open()
        s.core, s.thin = core(v, t, not s.open)


def reach(A, Ma, B, Mb, floor):
    """how deep points of A lie inside B, in world units; Ma, Mb are 4x4 matrices"""
    M = np.linalg.inv(Mb) @ Ma
    p = A.pts @ M[:3, :3].T + M[:3, 3]
    k = float(np.linalg.norm(Mb[:3, 0]))
    if B.open:              # a sheet has no inside: something runs through it when parts of it lie on both sides, the shorter part counts
        g = A.r * float(np.linalg.norm(Ma[:3, 0])) / k
        side = [0.0, 0.0]
        for q in p[((p > B.lo - g) & (p < B.hi + g)).all(1)]:
            h, no, _, d = B.tree.find_nearest(Vector(q), 2 * g)
            if h is not None and abs(s := (Vector(q) - h).dot(no)) > .9 * d:
                side[s > 0] = max(side[s > 0], abs(s))
        return min(side) * k if min(side) * k > floor else 0.0
    p = p[((p > B.lo) & (p < B.hi)).all(1)]
    got = []
    for q in p:
        h, no, _, d = B.tree.find_nearest(Vector(q))
        if h is not None and (Vector(q) - h).dot(no) < -.3 * d and d * k > floor:
            got.append((d, q))
    for d, q in sorted(got, key=lambda g: -g[0])[:12]:          # near sharp edges the nearest face can lie: count the walls crossed on the way out
        if inside(B.tree, Vector(q), 1e-5 * max(B.r, 1e-6)):
            return d * k
    return 0.0


def follow(a, m, mm, pairs, fr, last):
    import render_shots
    sc, shapes, S = bpy.context.scene, {}, {}
    dg = bpy.context.evaluated_depsgraph_get()
    for o in sorted({o for p in pairs for o in p}):
        ob = bpy.data.objects[o]
        k = (ob.data.name, len(ob.modifiers) and o)
        if k not in shapes:
            if not len(Geo(ob, dg, False).t):
                sys.exit(f"{o} has no faces when the shot begins, and --points prepares every shape only once: check it without --points")
            shapes[k] = Solid(ob, dg, a.points)
        S[o] = shapes[k]
    names_ = list(S)
    at = {o: i for i, o in enumerate(names_)}
    I = np.array([[at[x], at[y]] for x, y in pairs])
    R, thin = np.array([S[o].r for o in names_]), np.array([S[o].thin for o in names_])

    was, through, looked = [], {}, np.zeros(len(pairs), bool)

    def depths(f, sub=0.0, trace=True):
        if sub:
            sc.frame_set(f, subframe=sub)
        else:
            render_shots.set_frame(f)
        dg = bpy.context.evaluated_depsgraph_get()
        M = np.array([np.array(bpy.data.objects[o].evaluated_get(dg).matrix_world) for o in names_])
        k = np.linalg.norm(M[:, :3, 0], axis=1)
        C = np.einsum("nij,nj->ni", M[:, :3, :3], np.array([S[o].mid for o in names_])) + M[:, :3, 3]
        d = np.linalg.norm(C[I[:, 0]] - C[I[:, 1]], axis=1)
        out = {}
        here = ((k > 1e-6) & [not bpy.data.objects[o].hide_render for o in names_])[I].all(1)                     # scaled down to nothing or switched off: not there yet, or gone
        if trace:
            looked[:] |= here
        if trace:               # the way of each first object's core since the last look, seen from the second object: did it cross a wall?
            N = np.linalg.inv(np.where((k > 1e-6)[:, None, None], M, np.eye(4)))[I[:, 1]]
            c = np.einsum("nij,nj->ni", M[:, :3, :3], np.array([S[o].core for o in names_])) + M[:, :3, 3]
            now = np.einsum("nij,nj->ni", N[:, :3, :3], c[I[:, 0]]) + N[:, :3, 3]
            if was:
                way = now - was[0]
                far = np.linalg.norm(way, axis=1)
                for j in np.flatnonzero(here & was[1] & (far * k[I[:, 1]] > np.maximum((thin * k)[I[:, 0]], .01 / mm))):          # a shorter way shows as an overlap
                    unit = mm * k[I[j, 1]]
                    gone, now[j] = wall(S[pairs[j][1]].tree, Vector(was[0][j]), Vector(now[j]), a.allow / unit, .01 / unit)
                    if gone:
                        through.setdefault(pairs[j], (float(far[j]) * unit, f + sub))
            was[:] = [now, here]
        for j in np.flatnonzero(here & (d < (R * k)[I].sum(1))):
            x, y = pairs[j]
            q = max(reach(S[x], M[at[x]], S[y], M[at[y]], .02 / mm), reach(S[y], M[at[y]], S[x], M[at[x]], .02 / mm)) * mm
            if q > 0:
                out[x, y] = q
        return out
    rest = depths(a.rest, trace=False) if a.rest is not None else {}
    worst, n = {}, 0
    for f in fr:
        for s in range(a.sub if f < last and not hasattr(m, "frame") else 1):       # a film that places things in frame() has no in-between frames
            n += 1
            for p, d in depths(f, s / a.sub).items():
                if d > a.allow + rest.get(p, 0) and d > worst.get(p, (0,))[0]:
                    worst[p] = (d, f + s / a.sub)
    for (x, y), (d, f) in sorted(worst.items(), key=lambda q: -q[1][0]):
        print(f"OVERLAP  {x} <> {y}  worst at frame {f:.2f}, {d:.1f} mm" + (f" (at rest {rest[x, y]:.1f})" if (x, y) in rest else ""))
    for (x, y), (d, f) in sorted(through.items(), key=lambda q: q[1][1]):
        print(f"TUNNEL   {x} went through {y} just before frame {f:.2f}, {d:.1f} mm in one step")
    never([p for p, q in zip(pairs, looked) if not q])
    leave(f"followed {len(S)} objects, {len(shapes)} shapes, {len(pairs)} pairs over {n} moments: {len(worst) + len(through)} problems" + (f"; at rest the deepest contact is {max(rest.values()):.1f} mm" if rest else "") + whole_frames(m), n and looked.any())


def marks(a):
    """does every impact really touch on the frame it is listed for? Sound, dust and recoil all start there"""
    import render_shots
    from motion_kit import load_marks
    m = render_shots.prepare(a.shot, 1)
    sc = bpy.context.scene
    mm, (first, last) = sc.unit_settings.scale_length * 1000, m.SHOTS[a.shot]
    bad, n, skipped = 0, 0, []
    for k in load_marks():
        f = k["frame"]
        if not first <= f <= last:
            continue
        if not k.get("objects"):
            skipped.append(f"{k['kind']} {f} (it names no objects)")
            continue
        n += 1
        X, Y = (names(q) for q in k["objects"])
        if not X or not Y:
            n -= 1
            if not any(q in lost for q in k["objects"]):
                skipped.append(f"{k['kind']} {f} (powder has no faces to touch with)")
            continue
        T = [t / 4 for t in range(4 * int(max(f - 3, first)), 4 * int(min(f + 3, last)) + 1) if not hasattr(m, "frame") or t % 4 == 0]
        hit, deep, on = [], 0.0, {}
        for t in T:
            if t % 1:
                sc.frame_set(int(t), subframe=t % 1)
            else:
                render_shots.set_frame(int(t))
            dg = bpy.context.evaluated_depsgraph_get()
            on |= {o: t for o in X + Y if not bpy.data.objects[o].hide_render}
            A, B = ([g for o in q if t - on.get(o, -9) <= 1 and len((g := Geo(bpy.data.objects[o], dg)).t)] for q in (X, Y))          # what breaks is switched off on the very frame it touches
            hit.append(any(near(x, y, .5 / mm) for x in A for y in B))
            deep = max([deep] + [d for x in A for y in B if (d := cross(x, y)) is not None])
        t0 = min((T[i] for i in range(1, len(T)) if hit[i] and not hit[i - 1]), key=lambda t: abs(t - f), default=None)          # a bounce touches several times
        if hit[0] and f - first < 1:            # a later bounce inside the window says nothing about this one
            n -= 1
            skipped.append(f"{k['kind']} {f} (the shot begins with it, nothing before it can be looked at)")
            continue
        if t0 is None and hit[0]:
            why = f"already touching at frame {T[0]:g}, so this mark proves nothing"
        elif t0 is None:
            why = "they never touch within 3 frames"
        elif abs(t0 - f) > (1 if hasattr(m, "frame") else .5):
            why = f"they touch at {t0:g}, {abs(t0 - f):g} frames {'early' if t0 < f else 'late'}: move the mark or the motion"
        elif deep * mm > a.allow:
            why = f"they touch at {t0:g} but sink {deep * mm:.1f} mm into each other"
        else:
            print(f"{k['kind']} {f}: touches at {t0:g}, at most {deep * mm:.1f} mm deep, ok")
            continue
        bad += 1
        print(f"MARK     {k['kind']} {f}: {why}")
    if skipped:
        print(f"not checked: {', '.join(skipped)}")
    leave(f"checked {n} impacts of shot {a.shot}: {bad} problems, {len(skipped)} not checked" if n or skipped else f"NOTHING CHECKED: marks.json lists no impact on frames {first}-{last}, or does not exist. motion_kit.save_marks writes it", n or not skipped)


def moving(a, mm):
    import render_shots
    m = render_shots.prepare(a.shot, 1)
    mm = bpy.context.scene.unit_settings.scale_length * 1000
    if any(q.count(",") != 1 for q in a.pairs):
        sys.exit('Each argument is one pair "name,name", e.g. "lid*,body" "lid*,floor"')
    once = {}                   # each pair once, in the order it was typed: the first one is the one that moves
    for q in a.pairs:
        l, r = q.split(",")
        for x, y in itertools.product(names(l), names(r)):
            if x != y:
                once.setdefault(frozenset((x, y)), (x, y))
    pairs = list(once.values())
    if not pairs and lost:
        leave("checked nothing", 0)
    if not pairs:
        sys.exit("Needs at least one pair of names, e.g. \"body*,floor\"")
    first, last = m.SHOTS[a.shot]
    fr = parse_frames(a.frames) if a.frames else range(first, last + 1)
    if min(fr) < first or max(fr) > last:
        sys.exit(f"Shot {a.shot} only has frames {first}-{last}, counted through the whole film")
    if a.points:
        return follow(a, m, mm, pairs, fr, last)
    sc, before, worst, cores, n, looked = bpy.context.scene, {}, {}, {}, 0, set()
    still = {o for p in pairs for o in p}
    rigid = {"SOLIDIFY", "BEVEL", "SUBSURF", "MIRROR", "ARRAY", "TRIANGULATE", "WEIGHTED_NORMAL", "EDGE_SPLIT"}
    soft = {o for o in still if a.deform or bpy.data.objects[o].data.shape_keys or any(q.type not in rigid for q in bpy.data.objects[o].modifiers)}
    cache = {}
    for f in fr:
        for s in range(a.sub if f < last and not hasattr(m, "frame") else 1):          # a film that places things in frame() has no in-between frames
            sc.frame_set(f, subframe=s / a.sub)
            redo = hasattr(m, "frame")
            if redo:        # the film runs the project's own work on every frame, so the check must too
                m.frame(a.shot, f)
                bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            G = {}
            for o in still:
                key = tuple(np.round(np.array(bpy.data.objects[o].evaluated_get(dg).matrix_world).ravel(), 7))
                if o not in cache or cache[o][0] != key or o in soft or redo:
                    cache[o] = (key, Geo(bpy.data.objects[o], dg, cache[o][1].open if o in cache and len(cache[o][1].t) else None))
                G[o] = cache[o][1]
            at = {o: bpy.data.objects[o].evaluated_get(dg).matrix_world for o in still}
            for x, y in pairs:
                if any(bpy.data.objects[o].hide_render or not len(G[o].t) or np.linalg.norm(np.array(at[o])[:3, 0]) < 1e-6 for o in (x, y)):          # switched off, scaled down to nothing or still without faces: not there yet, or gone
                    before.pop((x, y), None)
                    continue
                n += 1
                looked.add((x, y))
                d = cross(G[x], G[y])
                if d is not None and d * mm > a.allow and d * mm > worst.get((x, y, "OVERLAP"), (0,))[0]:
                    worst[x, y, "OVERLAP"] = (d * mm, f + s / a.sub)
                if x in soft:               # a shape that changes is followed by one of its vertices
                    if x not in cores or not np.array_equal(cores[x][1], G[x].t):          # built anew with other faces: vertex 7 is another place now
                        c = np.array(core(G[x].v, G[x].t, not G[x].open)[0])
                        cores[x] = int(np.linalg.norm(G[x].v - c, axis=1).argmin()), G[x].t
                        before = {q: p for q, p in before.items() if q[0] != x}
                    c = Vector(G[x].v[cores[x][0]])
                else:
                    if x not in cores:
                        cores[x] = at[x].inverted() @ core(G[x].v, G[x].t, not G[x].open)[0]
                    c = at[x] @ cores[x]
                if (x, y) in before:
                    p0 = at[y] @ before[x, y]
                    far = (c - p0).length
                    if far * mm > .01:
                        gone, c = wall(G[y].tree, p0, c, a.allow / mm, .01 / mm)
                        if gone:
                            worst.setdefault((x, y, "TUNNEL"), (far * mm, f + s / a.sub))
                before[x, y] = at[y].inverted() @ c
    for (x, y, kind), (d, f) in sorted(worst.items(), key=lambda q: q[1][1]):
        print(f"{kind}  {x} <> {y}  worst at frame {f:.2f}, {d:.1f} mm")
    never([p for p in pairs if p not in looked])
    leave(f"checked {len(pairs)} pairs, {n} times over {len(list(fr))} frames: {len(worst)} problems" + whole_frames(m), n)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("pairs", nargs="*")
    p.add_argument("--fit", action="store_true")
    p.add_argument("--shot")
    p.add_argument("--frames")
    p.add_argument("--sub", type=int, default=4)
    p.add_argument("--allow", type=float, default=.3)
    p.add_argument("--gap", type=float, default=.5)
    p.add_argument("--points", type=int, default=0)
    p.add_argument("--rest", type=int)
    p.add_argument("--marks", action="store_true")
    p.add_argument("--deform", action="store_true", help="objects change shape (cloth, squash): rebuild their geometry at every check")
    a = p.parse_args(script_args())
    if a.pairs and (a.fit or a.marks):
        sys.exit("--fit and --marks look at pairs of their own and would leave yours out: check the named pairs in a call without them")
    if a.fit:
        import scene_kit
        scene_kit.open_product()
        fit(a, bpy.context.scene.unit_settings.scale_length * 1000)
    elif a.marks and a.shot:
        marks(a)
    elif a.shot:
        moving(a, None)
    else:
        sys.exit("Needs --fit or --shot")
