# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender: follows every object through a shot and finds motion faults that single stills never show. Read-only, a few seconds per shot.
python run_blender.py check_motion.py -- --shot A [--on "stand:cup*,crumb*"] [--subject "cup*"]

SNAP      an object jumps between two frames, far faster than just before and after: a bad key, a snap back to the old place
VANISH    a piece lies still, is somewhere else one or two frames later and lies still again, also at an impact: seen as disappearing here and
          appearing there. Loose grains (points with the attributes rad and velocity) count when they are wider than .6% of the picture (6 pixels in 1080) and in plain sight at
          both places: dust below that size may dance
FLIP      the four numbers of a quaternion change sign between two frames: the pose is right on both, but the blur between them turns the wrong way
JITTER    the --subject trembles by a fraction of a pixel from frame to frame, although it should glide
LEFT      with --on: the carrier moves but something resting on it stays where it was, or moves on another frame. Whatever stands on a moving
          surface moves with it on the same frame: product, load, crumbs, stains, the shadow plane. Parent it, or read both from one curve
SHARP     something moves, but stands still on the very first or last frame of the shot, so it has no motion blur at the cut (scene_kit.pad_motion)
POP       a thing that is not there on one frame and stands there, large, on the next (or the other way round), in the middle of a shot, with no impact and
          nothing taking its place. In a row of picked stills it looks right; in the film it is the first thing people see
GONE      a liquid (points with the attributes rad and go) that is lost while it is in the picture: it neither fell out of it nor lies somewhere. An owner's only fault with a finished
          film was water that shot up and was simply not there any more
NO BLUR   a surface that is built anew in every frame (another number of points each time) without the attribute "velocity": it stands sharp and jerks
STILL     no object, no powder and no camera moves during the first quarter second (6 frames). The first shot of a film needs motion from frame 0, or people scroll on
Impacts are listed in marks.json (motion_kit.mark): a snap or a pop within 2 frames of one is not reported."""
import argparse
import fnmatch
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from bpy_extras.object_utils import world_to_camera_view  # noqa: E402
from mathutils import Vector  # noqa: E402
from motion_kit import load_marks, vanishes  # noqa: E402
from tvc_common import result, script_args, see_through  # noqa: E402


ARC = "Let it fly an arc of 4 frames or more, highest in the middle: an object with scene_kit.key() on each of them, loose points by setting their places in frame(shot, f)"


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--shot", required=True)
    p.add_argument("--on", action="append", default=[], help='"carrier:things that rest on it", names with *')
    p.add_argument("--subject", default="*", help='names with *, separated by commas')
    a = p.parse_args(script_args())
    import render_shots
    m = render_shots.prepare(a.shot, 1)
    sc = bpy.context.scene
    mm = sc.unit_settings.scale_length * 1000
    first, last = m.SHOTS[a.shot]
    names = [o.name for o in sc.objects if o.type == "MESH" and not any(c.hide_render for c in o.users_collection)]          # hide_render itself may be keyed
    mid = {n: Vector(np.mean([c[:] for c in bpy.data.objects[n].bound_box], 0)) for n in names}
    corner = {n: Vector(bpy.data.objects[n].bound_box[6][:]) for n in names}
    P, C, U, W, Q = [], [], [], [], []
    big = [float(np.ptp(np.array([c[:] for c in o.bound_box]), axis=0).max()) * max(o.matrix_world.to_scale()) for o in (bpy.data.objects[n] for n in names)]
    dust = {n: [] for n in names if {"velocity", "rad"} <= set(bpy.data.objects[n].data.attributes.keys()) and not bpy.data.objects[n].get("rides")}
    wide, there, gone = {n: 0 for n in dust}, {n: [] for n in dust}, []
    wet = {n: [] for n in names if {"go", "rad"} <= set(bpy.data.objects[n].data.attributes.keys())}          # what is in the picture, with what films have taken over, and what is about to leave or enter it
    count, box = {n: [] for n in names}, []
    grain = {n: 1 if "pick" in bpy.data.objects[n].data.attributes else 2 for n in dust}           # rad is the width of a grain that has a shape (pick), else the radius of a ball
    if a.subject != "*" and not any(fnmatch.fnmatchcase(n, x) for n in names for x in a.subject.split(",")):
        sys.exit(f'--subject "{a.subject}": no object matches. Available: {", ".join(names[:40])}')

    def pixels(p, cam, w, h):
        """places in the scene to pixels from the middle of the picture; how many pixels one scene unit is there; is it in the picture"""
        d = cam.data
        span, film = (h, d.sensor_height) if d.sensor_fit == "VERTICAL" else (w if d.sensor_fit == "HORIZONTAL" else max(w, h), d.sensor_width)
        I = np.array(cam.matrix_world.inverted())
        c = p @ I[:3, :3].T + I[:3, 3]
        px = np.full(len(c), span / d.ortho_scale) if d.type == "ORTHO" else d.lens / film * span / np.maximum(-c[:, 2], 1e-6)
        x, y = c[:, 0] * px - d.shift_x * span, c[:, 1] * px - d.shift_y * span
        return x, y, px, (c[:, 2] < -d.clip_start) & (np.abs(x) < w / 2) & (np.abs(y) < h / 2)

    def look():
        dg = bpy.context.evaluated_depsgraph_get()
        M = {n: bpy.data.objects[n].evaluated_get(dg).matrix_world.copy() for n in names}
        cam = sc.camera
        w, h = sc.render.resolution_x, sc.render.resolution_y
        P.append([[*(M[n] @ mid[n]), *(M[n] @ corner[n])] for n in names])
        U.append([(v.x * w, v.y * h) if (v := world_to_camera_view(sc, cam, M[n] @ mid[n])).z > 0 and bpy.data.objects[n].visible_camera else (-9 * w, -9 * h) for n in names])          # behind the camera, or a light card: nobody sees it
        W.append([float(np.linalg.norm(np.array(M[n])[:3, :3])) for n in names])
        C.append(np.array(cam.matrix_world).ravel())
        gone.append([bpy.data.objects[n].hide_render for n in names])
        now = []
        for n in names:                                           # how much of the picture its box covers
            o = bpy.data.objects[n]
            count[n].append(len(o.data.vertices))
            c = np.array([M[n] @ Vector(q) for q in o.bound_box])
            x, y, _, _ = pixels(c, cam, w, h)
            front = (np.array(cam.matrix_world.inverted())[2] @ np.c_[c, np.ones(8)].T < 0).all() and o.visible_camera
            now.append([*np.clip((x.min(), x.max()), -w / 2, w / 2) / w, *np.clip((y.min(), y.max()), -h / 2, h / 2) / h] if front else [0] * 4)
        box.append(now)
        for n in dust:
            me = bpy.data.objects[n].data
            v, r = np.empty(len(me.vertices) * 3, np.float32), np.empty(len(me.vertices), np.float32)
            me.vertices.foreach_get("co", v)
            me.attributes["rad"].data.foreach_get("value", r)
            T = np.array(M[n])
            v = v.reshape(-1, 3) @ T[:3, :3].T + T[:3, 3]
            _, _, px, inside = pixels(v, cam, w, h)
            wide[n] = np.maximum(wide[n], np.where(inside, grain[n] * r * px, 0))
            there[n].append(inside)
            dust[n].append((v * mm).astype(np.float32))
        for n in wet:
            o = bpy.data.objects[n]
            k = 0 if o.hide_render else len(o.data.vertices)
            v, g, s = np.empty(k * 3, np.float32), np.empty(k * 3, np.float32), np.empty(k, np.float32)
            if k:
                o.data.vertices.foreach_get("co", v)
                o.data.attributes["go"].data.foreach_get("vector", g)
                o.data.attributes["rad"].data.foreach_get("value", s)
            v2, g2, s2 = v[:0].reshape(0, 3), g[:0].reshape(0, 3), s[:0]
            v, g, s = np.r_[v.reshape(-1, 3), v2], np.r_[g.reshape(-1, 3), g2], np.r_[s, s2].astype(float) ** 3
            if not len(v):
                wet[n].append((0.0, 0.0, 0.0))
                continue
            a, b = (pixels(q @ np.array(M[n])[:3, :3].T + np.array(M[n])[:3, 3], cam, w, h)[3] for q in (v, v + g * sc.render.fps_base / sc.render.fps))
            wet[n].append((float(s[a].sum()), float(s[a & ~b].sum()), float(s[b & ~a].sum())))
        Q.append([tuple(bpy.data.objects[n].evaluated_get(dg).rotation_quaternion) if bpy.data.objects[n].rotation_mode == "QUATERNION" else (0,) * 4 for n in names])
    fr = list(range(first, last + 1))
    for f in fr:
        render_shots.set_frame(f)
        look()
    P, U, C, Q, gone = np.array(P) * mm, np.array(U), np.array(C), np.array(Q), np.array(gone)          # frames, objects, (middle, corner)
    seen = np.nonzero(~gone.all(0))[0]                            # never drawn in this shot: not looked at
    size_, box = np.array(W)[:, seen], np.array(box)[:, seen]
    P, U, Q, gone, big, names = P[:, seen], U[:, seen], Q[:, seen], gone[:, seen], [big[j] for j in seen], [names[j] for j in seen]
    dust = {n: g for n, g in dust.items() if n in names}
    marks = [k["frame"] for k in load_marks()]
    near = lambda f: any(-1.5 <= f - k <= 2.5 for k in marks)     # noqa: E731
    bad = []
    if len(fr) > 3:
        D = np.linalg.norm(np.diff(P, axis=0).reshape(len(fr) - 1, len(names), 2, 3), axis=-1).max(-1)          # mm per frame
        D[gone[1:] | gone[:-1]] = 0                               # what moves while it is hidden is not seen
        for j, n in enumerate(names):
            d = D[:, j]
            for i in range(len(d)):
                side = [d[k] for k in (i - 2, i - 1, i + 1, i + 2) if 0 <= k < len(d)]
                if d[i] > 6 * max(max(side), .15) and d[i] > 1.0 and not near(fr[i + 1]):
                    bad.append(("SNAP", f"{n}: {d[i]:.1f} mm from frame {fr[i]} to {fr[i + 1]}, but at most {max(side):.2f} mm per frame around it"))
            t = d.max()
            for i, k, f in ((0, 1, first), (-1, -2, last)):
                if d[k] > .5 and d[i] < .1 * d[k] and not gone[[i, i + 1] if i == 0 else [i - 1, i], j].any():
                    bad.append(("SHARP", f"{n}: stands still at frame {f}, moves {d[k]:.1f} mm in the next step"))
        rests = {}                  # what lies on a moving carrier is judged from the carrier
        for q in a.on:
            c = [j for j, n in enumerate(names) if fnmatch.fnmatchcase(n, q.partition(":")[0])]
            rests |= {n: P[:, c, :3].mean(1) for n in names for x in q.partition(":")[2].split(",") if c and fnmatch.fnmatchcase(n, x)}
        for j, n in enumerate(names):
            v = vanishes(P[:, j:j + 1, :3] - rests.get(n, np.zeros((len(fr), 3)))[:, None], big[j] * mm)
            v = [q for q in v if not gone[q[2]:q[2] + q[3] + 1, j].any()]
            if v and not any(k == "SNAP" and t.startswith(n + ":") for k, t in bad):
                way = P[v[0][2] + v[0][3], j, :3] - P[v[0][2], j, :3]
                tip = f"a fall of {v[0][3]} frames is hardly seen: let it start higher or slow it down, or leave it if the blur shows it" if way[2] < 0 and np.hypot(*way[:2]) < big[j] * mm else ARC
                bad.append(("VANISH", f"{n}: lies still up to frame {fr[v[0][2]]}, {v[0][3]} frames later it lies {v[0][0]:.0f} mm away. {tip}"))
        share = np.maximum(box[..., 1] - box[..., 0], 0) * np.maximum(box[..., 3] - box[..., 2], 0)
        there_ = ~gone & (size_ > .02 * size_.max(0))
        for i in range(len(fr) - 1):
            flip = [j for j in np.nonzero(there_[i] != there_[i + 1])[0] if names[j] not in wet and names[j] not in dust and not any(bpy.data.objects[names[j]].get(q) for q in ("film", "rides")) and max(share[i, j], share[i + 1, j]) > .004 and not near(fr[i + 1])]
            for j in flip:
                k = i + 1 if there_[i + 1, j] else i              # the frame on which it is there
                if there_[i + 1, j] and size_[k, j] < .5 * size_[:, j].max():          # begins small and grows
                    continue
                q, own = box[k, j], share[k, j]
                same = [m_ for m_ in flip if there_[i, m_] != there_[i, j] and (cut := max(min(q[1], box[2 * i + 1 - k, m_, 1]) - max(q[0], box[2 * i + 1 - k, m_, 0]), 0)
                        * max(min(q[3], box[2 * i + 1 - k, m_, 3]) - max(q[2], box[2 * i + 1 - k, m_, 2]), 0)) > .3 * min(own, share[2 * i + 1 - k, m_])]
                if same:                                          # a whole that is replaced by its pieces
                    continue
                render_shots.set_frame(fr[k])
                o, dg, eye = bpy.data.objects[names[j]], bpy.context.evaluated_depsgraph_get(), sc.camera.matrix_world.translation
                see = False
                for c in [mid[names[j]], *(mid[names[j]].lerp(Vector(x), .6) for x in o.bound_box)]:
                    s = o.matrix_world @ c
                    t = sc.ray_cast(dg, eye, (s - eye).normalized(), distance=(s - eye).length * 1.02)
                    see |= not t[0] or t[4].name == names[j] or see_through(t[4]) or not t[4].visible_camera
                if see:
                    bad.append(("POP", f"{names[j]}: {'stands there from one frame to the next, on ' + str(fr[i + 1]) if k > i else 'is gone from one frame to the next, after ' + str(fr[i])}, {own:.0%} of the picture. Let it come from somewhere: in from the side, out of a dark into the light, grown, or thrown. Meant as it is: an impact mark on that frame"))
        for n, g in wet.items():
            g = np.array(g)
            top = g[:, 0].max(initial=0)
            lost = g[:-1, 0] - g[:-1, 1] + g[:-1, 2] - g[1:, 0]          # what neither stayed in the picture nor left it over the edge
            k = max(round(sc.render.fps / 2), 6)
            worst = max(((lost[i:i + k].sum() / g[i, 0], i) for i in range(len(lost)) if g[i, 0] > .1 * top > 0), default=(0, 0))
            print(f"{n}: at most {worst[0]:.0%} of the liquid in the picture is lost within {k} frames")
            if worst[0] > .5:
                bad.append(("GONE", f"{n}: from frame {fr[worst[1]]} on {worst[0]:.0%} of the liquid in the picture disappears within {k} frames. It has to fall, run down what it meets, and lie somewhere"))
        for j, n in enumerate(names):
            o = bpy.data.objects[n]
            if n in dust or n not in wet and not any(q.type in ("NODES", "FLUID", "REMESH", "PARTICLE_INSTANCE") for q in o.modifiers) and len(set(count[n])) == 1:
                continue
            hid, K = o.hide_viewport, []
            o.hide_viewport = False
            on = [f for f, x in zip(fr, gone[:, j]) if not x]
            for f in on[max(min(len(on) // 2, len(on) - 3), 0):][:3]:          # in the middle of the time it is there
                render_shots.set_frame(f)
                o.hide_viewport = False
                e = o.evaluated_get(bpy.context.evaluated_depsgraph_get())
                if e.type == "MESH" and not o.hide_render:
                    K.append((len(e.data.vertices), "velocity" in e.data.attributes))
            o.hide_viewport = hid
            if len({k for k, _ in K}) > 1 and not all(v for _, v in K):
                bad.append(("NO BLUR", f"{n}: has {K[0][0]} points on one frame and {K[1][0]} on the next, and no attribute \"velocity\". Store the speed of what it is made of (scene units per second of film) under that name, as an attribute of type FLOAT_VECTOR with one value for every point"))
        if dust:                    # rays to the grains must pass what the camera does not show or sees through: light cards, glass, haze
            for o in sc.objects:
                if o.type == "MESH" and o.name not in dust and (o.name not in names or not o.visible_camera or see_through(o)):
                    o.hide_viewport = True
            bpy.context.view_layer.update()
        for n, g in dust.items():
            least = .006 * sc.render.resolution_x
            see = np.nonzero(wide[n] >= least)[0]
            if not len(see):
                continue
            base, on = rests.get(n, np.zeros((len(fr), 3))), np.array(there[n])[:, see]
            g = np.array(g)[:, see] - base[:, None]
            r = np.empty(len(bpy.data.objects[n].data.vertices), np.float32)
            bpy.data.objects[n].data.attributes["rad"].data.foreach_get("value", r)
            v = [q for q in vanishes(g, grain[n] * r[see] * mm) if on[q[2], q[1]] and on[q[2] + q[3], q[1]] and not gone[q[2]:q[2] + q[3] + 1, names.index(n)].any()]
            sure = []

            def clear(q, k):
                """is this grain in plain sight before (k = 0) and after (k = 1) its jump? The film must stand on that frame"""
                i, eye = q[2] + k * q[3], sc.camera.matrix_world.translation
                s = Vector((g[i, q[1]] + base[i]) / mm)
                if sc.camera.data.type == "ORTHO":          # looks along parallel lines
                    z = sc.camera.matrix_world.to_3x3() @ Vector((0, 0, 1))
                    eye = s + z * (eye - s).dot(z)
                t = sc.ray_cast(bpy.context.evaluated_depsgraph_get(), eye, (s - eye).normalized(), distance=max((s - eye).length - 3 * float(r[see][q[1]]), 0))
                return not t[0] or t[4].name == n
            for i, k in dict.fromkeys(q[2:] for q in v):            # every jump is looked at until one is found that can be seen
                some = [q for q in v if q[2:] == (i, k)]
                for side in (0, 1):
                    render_shots.set_frame(fr[i + side * k])
                    some = [q for q in some if clear(q, side)]
                sure += some
                if sure:
                    break
            if sure:
                q = max(sure)
                bad.append(("VANISH", f"{n}: {len({k[1] for k in v})} of {len(see)} grains large enough to see, for example {q[0]:.0f} mm in {q[3]} frames after frame {fr[q[2]]}, itself {grain[n] * r[see][q[1]] * mm:.1f} mm wide. {ARC}"))
            print(f"{n}: {len(see)} of {len(r)} grains are wider than {least:.0f} pixels, {len({k[1] for k in v})} of them change place within one or two frames" + (", all where nobody sees it" if v and not sure else ""))
        for i, j in zip(*np.nonzero((Q[1:] * Q[:-1]).sum(-1) < 0)):
            bad.append(("FLIP", f"{names[j]}: between frame {fr[i]} and {fr[i + 1]}. Key it with scene_kit.key(o, f, quat=...)"))
        if a.subject != "*" and len(fr) > 6:
            p = np.mean([U[:, j] for j, n in enumerate(names) if any(fnmatch.fnmatchcase(n, x) for x in a.subject.split(","))], 0)
            s = np.linalg.norm(p[:-4] - 4 * p[1:-3] + 6 * p[2:-2] - 4 * p[3:-1] + p[4:], axis=-1) / 16
            s = np.where([near(fr[i + 2]) or near(fr[i + 1]) or near(fr[i + 3]) for i in range(len(s))], 0, s)
            if s.max() > .15:
                bad.append(("JITTER", f"{a.subject}: {s.max():.2f} px at frame {fr[int(s.argmax()) + 2]}, {int((s > .15).sum())} frames in all"))
        for q in a.on:
            who, _, load = q.partition(":")
            c = [j for j, n in enumerate(names) if fnmatch.fnmatchcase(n, who)]
            r = [j for j, n in enumerate(names) if j not in c and any(fnmatch.fnmatchcase(n, x) for x in load.split(","))]
            if not c or not r:
                sys.exit(f'--on "{q}": no object matches {who if not c else load}. Available: {", ".join(names[:40])}')
            step, base = np.diff(P[..., :3], axis=0), P[..., :3]
            turns = (np.linalg.norm(step[:, c].mean(1), axis=-1) < .3) & (np.linalg.norm(np.diff(P[:, c, 3:], axis=0), axis=-1).max(1) > .3)
            if turns.any():
                print(f"NOT MEASURED, --on {who}: it turns in place on {turns.sum()} frames, from {fr[int(turns.argmax())]} on. Look yourself whether what stands on it turns with it")
            over = (base[..., 2] - base[0, :, 2]) - (base[:, c, 2] - base[0, c, 2]).mean(1)[:, None]            # how much higher over the carrier than at the start
            for i in range(len(step)):
                v = step[i, c].mean(0)
                pushed = step[max(i - 6, 0):i + 1, c, 2].mean(1).max() > .3
                if np.linalg.norm(v) < .3:
                    continue
                for j in r:
                    flies = pushed and over[i + 1, j] > .3 and np.abs(step[i:i + 3, j, 2]).max() > .05            # thrown up by the carrier; what hangs still in the air is a fault
                    if gone[i:i + 2, j].any() or flies:
                        continue
                    free = np.linalg.norm((base[i, j] - base[0, j]) - (base[i, c].mean(0) - base[0, c].mean(0))) > 3        # already in the air
                    if not free and np.linalg.norm(step[i, j] - v) > .6 * np.linalg.norm(v) and (step[i, j] - v) @ v < 0:
                        bad.append(("LEFT", f"{names[j]}: from frame {fr[i]} to {fr[i + 1]} the carrier moves {np.linalg.norm(v):.1f} mm, it moves {np.linalg.norm(step[i, j]):.1f} mm"))
        k = min(len(fr), max(round(sc.render.fps / 4), 6) + 1)
        S = [j for j, n in enumerate(names) if any(fnmatch.fnmatchcase(n, x) for x in a.subject.split(","))]
        size = sc.render.resolution_x
        u = U[:k][:, S] / (size, sc.render.resolution_y)
        near_ = ((u > -.5) & (u < 1.5)).all(-1)                   # a thing far outside the picture, or behind the camera, moves by many picture widths and nobody sees it
        go = float((np.minimum(np.linalg.norm(np.diff(U[:k][:, S], axis=0), axis=-1) / size, 1) * (near_[1:] & near_[:-1])).sum(0).max()) if S else 0
        spin = (D[:k - 1][:, S] * (near_[1:] & near_[:-1])).sum(0) / np.maximum(np.array(big)[S] * mm, 1e-6) if S else np.zeros(1)             # a corner moves too when a thing turns around its own middle
        flow = any((np.linalg.norm(np.diff(np.array(g[:k]), axis=0), axis=-1) * np.array(there[n])[1:k] * ~(gone[1:k, names.index(n)] | gone[:k - 1, names.index(n)])[:, None] > .05).any() for n, g in dust.items())
        turn = float(np.abs(C[k - 1] - C[0]).max()) > 1e-4 or go > .002 or spin.max() > .01 or flow
        print(f"first {k - 1} frames: the fastest object crosses {go:.1%} of the picture width")
        if not turn and first == min(x for x, _ in m.SHOTS.values()):
            bad.append(("STILL", f"no object, no powder and no camera moves in the picture during the first {k - 1} frames of the film. Light, letters and shapes that change were not looked at"))
        still = [n for j, n in enumerate(names) if D[:, j].max() < 1e-3]
        hold = [i for i in range(len(fr) - 1) if D[i].max() < 1e-3 and np.abs(C[i + 1] - C[i]).max() < 1e-7]
        if hold:
            print(f"{len(hold)} of {len(fr) - 1} steps have no moving object and no moving camera (frames {fr[hold[0]]}-{fr[hold[-1]] + 1}); lights, water and powder are not looked at")
        print(f"{len(names) - len(still)} of {len(names)} objects move")
    seen, n = {}, 0
    for kind, text in bad:
        seen[kind] = seen.get(kind, 0) + 1
        if seen[kind] <= 12:
            print(f"{kind:7} {text}")
    for kind, n in seen.items():
        if n > 12:
            print(f"{kind:7} ... and {n - 12} more")
    result(f"shot {a.shot}, frames {first}-{last}, {len(names)} objects: {len(bad)} problems")


if __name__ == "__main__":
    main()
