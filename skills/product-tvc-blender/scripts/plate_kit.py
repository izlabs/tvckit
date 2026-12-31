# SPDX-License-Identifier: GPL-3.0-or-later
"""Flat hard-surface shapes for parts/*.py: a plate with slots and holes, a bar pressed from an outline, a small block. Every edge is rounded, because an edge
without a radius catches no light and looks drawn. mm. Outlines are (n, 2) arrays, counterclockwise, seen from the front; they lie in x-z, y is the depth
(front = small y). Turn the finished mesh with mesh_tools.move().

    from plate_kit import *
    front = plate(rounded_corners([(-20, -6), (20, -6), (20, 6), (-20, 6)], [2, 2, 2, 2]), [slot(24, 2.4, cy=1), circle(.8, 15, -3)], 0, 1.2, mat="black")

Needs the package shapely (pip install shapely), which nothing else in the skill does."""
import numpy as np
from mesh_tools import mesh, rounded_rect


def rounded_corners(points, radii, n=6):
    """a closed polygon with its own radius at every corner (0 keeps it sharp); points counterclockwise"""
    P, out = np.asarray(points, float), []
    N = len(P)
    radii = [radii] * N if np.isscalar(radii) else radii
    for i in range(N):
        a, b, c, r = P[i - 1], P[i], P[(i + 1) % N], radii[i]
        u, v = (a - b) / np.linalg.norm(a - b), (c - b) / np.linalg.norm(c - b)
        if r <= 0 or abs(u @ v) > .99999:
            out.append(b[None])
            continue
        half = np.arccos(np.clip(u @ v, -1, 1)) / 2
        d = r / np.tan(half)
        if d > min(np.linalg.norm(a - b), np.linalg.norm(c - b)):
            raise ValueError(f"corner {i} has no room for a radius of {r} mm")
        o = b + (u + v) / np.linalg.norm(u + v) * r / np.sin(half)
        p, q = b + u * d - o, b + v * d - o
        t0, t1 = np.arctan2(p[1], p[0]), np.arctan2(q[1], q[0])
        t = t0 + ((t1 - t0 + np.pi) % (2 * np.pi) - np.pi) * np.linspace(0, 1, max(2, n if r < 1 else int(n * 2.5)))
        out.append(o + r * np.c_[np.cos(t), np.sin(t)])
    P = np.concatenate(out)
    return P[np.linalg.norm(np.roll(P, -1, 0) - P, axis=1) > 1e-6]          # a fully round end: its two arcs meet in one point, and inset() would make a notch there


def slot(w, h, r=None, cx=0, cy=0, n=6):
    """a rounded rectangle anywhere; without r its ends are half circles"""
    P = rounded_rect(w, h, min(w, h) / 2 if r is None else r, n)
    return P[np.linalg.norm(np.roll(P, -1, 0) - P, axis=1) > 1e-5] + (cx, cy)         # half circles: their arcs meet in one point, see rounded_corners()


def circle(r, cx=0, cy=0, n=40):
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return np.c_[cx + r * np.cos(t), cy + r * np.sin(t)]


def area2(P):
    return float((P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]).sum())


def inset(P, d):
    """the outline moved inwards by d, its edges staying parallel; a negative d moves it outwards"""
    P = np.asarray(P, float)
    e = np.roll(P, -1, 0) - P
    n = np.c_[e[:, 1], -e[:, 0]] / np.maximum(np.linalg.norm(e, axis=1), 1e-12)[:, None]
    m = n + np.roll(n, 1, 0)
    return P - m / np.maximum((m * n).sum(1), .3)[:, None] * d


def cap(outer, holes=()):
    """triangles over a flat outline with holes; the indices count the outline first, then hole after hole"""
    try:
        import shapely
        from shapely.geometry import Polygon
    except ImportError as e:
        raise SystemExit("plate_kit needs shapely: pip install shapely") from e
    V = np.concatenate([outer, *holes]) if len(holes) else np.asarray(outer)
    shape = Polygon(outer, list(holes))
    if not shape.is_valid:
        raise ValueError("a hole reaches over the outline or into another hole, or an outline crosses itself (a radius larger than the shape allows)")
    key = {tuple(p): i for i, p in enumerate(V.round(7))}
    F = []
    for t in shapely.constrained_delaunay_triangles(shape).geoms:
        f = [key[tuple(p)] for p in np.array(t.exterior.coords)[:3].round(7)]
        F.append(f if area2(V[f]) > 0 else f[::-1])
    return np.array(F)


class Build:
    """collects loops of points and the walls and faces between them, for shapes of your own"""
    def __init__(s):
        s.v, s.f, s.n, s.m = [], [], 0, []

    def loop(s, P, y):
        """one outline at the depth y; returns the numbers of its points"""
        s.v.append(np.c_[P[:, 0], np.full(len(P), y), P[:, 1]])
        s.n += len(P)
        return np.arange(s.n - len(P), s.n)

    def add(s, f, mat=0):
        s.f.append(np.asarray(f))
        s.m.append(np.full(len(f), mat))

    def join(s, a, b, hole=False, mat=0):
        """the wall between two loops of the same outline, a in front of b; hole=True for the inside of a hole"""
        q = np.stack([a, np.roll(a, -1), np.roll(b, -1), b], 1)
        s.add(q if hole else q[:, ::-1], mat)

    def face(s, loops, outlines, front=True, mat=0):
        """the flat face over the first outline, with the others as holes"""
        T = np.concatenate(loops)[cap(outlines[0], outlines[1:])]
        s.add(T if front else T[:, ::-1], mat)

    def mesh(s, mat, **opt):
        tri, quad = ([f for f in s.f if f.shape[1] == k] for k in (3, 4))
        if isinstance(mat, list):
            opt["mi"] = np.concatenate([m for k in (4, 3) for f, m in zip(s.f, s.m) if f.shape[1] == k])
        return mesh(np.concatenate(s.v), [np.concatenate(q) for q in (quad, tri) if q], mat, **opt)


def rounding(r, k=4):
    """(inset, depth) of the loops that round an edge, from the flat face to the wall. The first loop lies .07 mm further in, on the flat face itself: without it
    the shading of the rounding runs over the whole face, and a flat plate mirrors like a pillow"""
    return [(r + .07, 0)] + [(r * (1 - np.sin(a)), r * (1 - np.cos(a))) for a in np.linspace(0, np.pi / 2, k)]


def plate(outer, holes, y0, y1, r=.2, rh=.15, mat="black", back=True, **opt):
    """a plate from y0 (front) to y1 with rounded front edges (r) and holes whose rims are rounded too (rh). back=False leaves the hidden back open"""
    B, outer, holes = Build(), np.asarray(outer, float), [np.asarray(h, float) for h in holes]
    if area2(outer) < 0 or any(area2(h) < 0 for h in holes):
        raise ValueError("outlines run counterclockwise, seen from the front")
    if y1 - y0 < max(r, rh if len(holes) else 0) - 1e-6:
        raise ValueError(f"the rounding ({max(r, rh if len(holes) else 0):g} mm) goes deeper than the plate is thick ({y1 - y0:g} mm): give a smaller r or rh")
    O = [(B.loop(inset(outer, i), y0 + d), inset(outer, i)) for i, d in rounding(r)]
    H = [[(B.loop(inset(h, -i), y0 + d), inset(h, -i)) for i, d in rounding(rh)] for h in holes]
    B.face([O[0][0]] + [h[0][0] for h in H], [O[0][1]] + [h[0][1] for h in H])
    end = [B.loop(q, y1) for q in (outer, *holes)]
    for i, q in enumerate([O, *H]):
        rows = [a for a, _ in q] + [end[i]]
        for a, b in zip(rows, rows[1:]):
            B.join(a, b, hole=i > 0)
    if back:
        B.face(end, [outer, *holes], False)
    return B.mesh(mat, sharp=opt.pop("sharp", 40), **opt)


def pressed(outer, y0, y1, r=.2, r1=None, mat="black", **opt):
    """a solid bar with this outline from y0 to y1, both ends rounded (r in front, r1 at the back)"""
    B, outer, r1 = Build(), np.asarray(outer, float), r if r1 is None else r1
    if area2(outer) < 0:
        raise ValueError("outlines run counterclockwise, seen from the front")
    if y1 - y0 < r + r1 - 1e-6:
        raise ValueError(f"the roundings of both ends ({r:g} and {r1:g} mm) do not fit into {y1 - y0:g} mm: give a smaller r")
    rows = [B.loop(inset(outer, i), y0 + d) for i, d in rounding(r)] + [B.loop(inset(outer, i), y1 - d) for i, d in rounding(r1)][::-1]
    B.face(rows[:1], [inset(outer, rounding(r)[0][0])])
    for a, b in zip(rows, rows[1:]):
        B.join(a, b)
    B.face(rows[-1:], [inset(outer, rounding(r1)[0][0])], False)
    return B.mesh(mat, sharp=opt.pop("sharp", 40), **opt)


def block(x0, x1, y0, y1, z0, z1, mat, bevel=.05, **opt):
    """a small box with a bevel, for contacts, ribs and pins"""
    v = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)], float)
    f = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
    return mesh(v, np.array(f), mat, sharp=30, bevel=(bevel, 2), **opt)
