# SPDX-License-Identifier: GPL-3.0-or-later
"""Build meshes with numpy for parts/*.py. Units are mm. Every function returns a mesh dict:
  v (n,3) vertices; f a list of face arrays (m,3) or (m,4); uv (n,2) if any; mat the material name; and optionally
  bevel=(width mm, segments), subsurf=levels, solidify=thickness mm, smooth=True, sharp=angle in degrees that keeps edges sharp,
  attr={"depth": (n,) or (n,3)} values per vertex that the material reads with an Attribute node (how deep in a crevice, how worn, how burnt),
  mat=["front", "side"] with mi=material number of every face, uvc=(total corners, 2) when neighboring faces need different uv at a shared vertex,
  library=True for something that is copied many times (sweets in a jar, coffee beans): shots fetch it with scene_kit.library()."""
import numpy as np


def mesh(v, f, mat, uv=None, **opt):
    f = [np.asarray(q, np.int64) for q in (f if isinstance(f, (list, tuple)) and len(f) and np.ndim(f[0]) == 2 else [f])]
    return dict(v=np.asarray(v, float), f=f, uv=None if uv is None else np.asarray(uv, float), mat=mat, **opt)


def grid_faces(nu, nv, cyc_u=False, cyc_v=False):
    """quad faces of an nu x nv vertex grid; cyc_* closes it in that direction"""
    I = np.arange(nu * nv).reshape(nu, nv)
    if cyc_u:
        I = np.concatenate([I, I[:1]], 0)
    if cyc_v:
        I = np.concatenate([I, I[:, :1]], 1)
    return np.stack([I[:-1, :-1], I[1:, :-1], I[1:, 1:], I[:-1, 1:]], -1).reshape(-1, 4)


def grid(P, mat, cyc_u=False, cyc_v=False, flip=False, **opt):
    """P (nu, nv, 3): a curved surface; uv runs 0..1 both ways. The normal follows u x v, flip turns it around."""
    P = np.asarray(P, float)
    nu, nv = P.shape[:2]
    uv = np.stack(np.meshgrid(np.arange(nu) / (nu if cyc_u else nu - 1), np.arange(nv) / (nv if cyc_v else nv - 1), indexing="ij"), -1)
    f = grid_faces(nu, nv, cyc_u, cyc_v)
    return mesh(P.reshape(-1, 3), f[:, ::-1] if flip else f, mat, uv.reshape(-1, 2), wrap=(cyc_u, cyc_v), **opt)


def segments_for(r_px, err=.25):
    """how many segments a circle needs so that nobody sees corners, r_px: its radius in pixels of the final film"""
    return max(8, int(np.ceil(np.pi * np.sqrt(max(r_px, .1) / (2 * err)))))


def hanging(a, b, slack=1.05, n=60):
    """n points, evenly spaced, along a chain or cord that hangs from a to b (mm); slack: its length as a multiple of the straight distance"""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = b - a
    h, v, L = float(np.hypot(d[0], d[1])), float(d[2]), float(np.linalg.norm(d)) * max(slack, 1.0001)
    t = np.linspace(0, 1, 4001)
    if h < .01 * L:                     # both ends above each other: two strands
        low = min(a[2], b[2]) - (L - abs(v)) / 2
        P = np.array([a, [a[0], a[1], low], [b[0], b[1], low], b])
    else:
        want, lo, hi = np.sqrt(L * L - v * v), h / 1400, h * 1e4
        for _ in range(200):
            c = np.sqrt(lo * hi)
            lo, hi = (c, hi) if 2 * c * np.sinh(h / (2 * c)) > want else (lo, c)
        x0 = h / 2 - c * np.arctanh(v / L)
        P = a + np.outer(t, [d[0], d[1], 0])
        P[:, 2] = a[2] + c * (np.cosh((t * h - x0) / c) - np.cosh(x0 / c))
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]
    return np.stack([np.interp(np.linspace(0, s[-1], n), s, P[:, k]) for k in range(3)], 1)


def smooth_curve(points, n=200, closed=False):
    """a smooth curve through a few key points (Catmull-Rom by length), to shape something from few points"""
    p = np.asarray(points, float)
    p = np.vstack([p[-1:], p, p[:2]]) if closed else np.vstack([2 * p[0] - p[1], p, 2 * p[-1] - p[-2]])
    d = np.maximum(np.linalg.norm(np.diff(p, axis=0), axis=1) ** .5, 1e-9)
    t = np.r_[0, np.cumsum(d)]
    x = np.linspace(t[1], t[-2], n, endpoint=not closed)
    i = np.clip(np.searchsorted(t, x, "right") - 1, 1, len(p) - 3)
    T = [t[i + k][:, None] for k in (-1, 0, 1, 2)]
    Q = [p[i + k] for k in (-1, 0, 1, 2)]
    x = x[:, None]
    L = lambda a, b, ta, tb: ((tb - x) * a + (x - ta) * b) / (tb - ta)
    a1, a2, a3 = L(Q[0], Q[1], T[0], T[1]), L(Q[1], Q[2], T[1], T[2]), L(Q[2], Q[3], T[2], T[3])
    return L(L(a1, a2, T[0], T[2]), L(a2, a3, T[1], T[3]), T[1], T[2])


def lathe(profile, mat, n=160, **opt):
    """revolve a profile (r, z) around z. Go bottom to top along the outside and normals point outward;
    carry on down the inside to the floor for real wall thickness."""
    pr = np.asarray(profile, float)
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    P = np.stack([pr[None, :, 0] * np.cos(a)[:, None], pr[None, :, 0] * np.sin(a)[:, None], np.repeat(pr[None, :, 1], n, 0)], -1)
    return grid(P, mat, cyc_u=True, **opt)


def tube(path, radius, mat, n=24, closed=False, **opt):
    """a tube along a path; radius is a number or an array along the path"""
    p = np.asarray(path, float)
    m = len(p)
    T = np.roll(p, -1, 0) - np.roll(p, 1, 0) if closed else np.gradient(p, axis=0)
    T /= np.linalg.norm(T, axis=1)[:, None]
    N = np.zeros_like(p)
    k = np.eye(3)[np.abs(T[0]).argmin()]
    N[0] = np.cross(T[0], k) / np.linalg.norm(np.cross(T[0], k))
    for i in range(1, m):       # twist-free frame: carry the previous point's normal along
        v = N[i - 1] - T[i] * (N[i - 1] @ T[i])
        N[i] = v / np.linalg.norm(v)
    if closed:                  # spread the leftover twist so both ends meet
        v = N[-1] - T[0] * (N[-1] @ T[0])
        w = np.arctan2(v @ np.cross(T[0], N[0]), v @ N[0])
        g = -w * np.arange(m) / m
        N = N * np.cos(g)[:, None] + np.cross(T, N) * np.sin(g)[:, None]
    B = np.cross(T, N)
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    r = np.broadcast_to(np.asarray(radius, float), (m,))[:, None, None]
    P = p[:, None] + r * (N[:, None] * np.cos(a)[None, :, None] + B[:, None] * np.sin(a)[None, :, None])
    g = grid(P, mat, cyc_u=closed, cyc_v=True, flip=True, **opt)
    if not closed:              # cap both ends
        I = np.arange(m * n).reshape(m, n)
        v = np.vstack([g["v"], p[0], p[-1]])
        j = np.arange(n)
        g["f"] += [np.stack([np.full(n, m * n), I[0, (j + 1) % n], I[0, j]], 1), np.stack([np.full(n, m * n + 1), I[-1, j], I[-1, (j + 1) % n]], 1)]
        g["uv"] = np.vstack([g["uv"], [[0, .5], [1, .5]]])
        g["v"] = v
    return g


def loft(sections, mat, closed=True, caps=False, **opt):
    """join cross-sections (k, n, 3) with equal point counts, ordered bottom to top, each counterclockwise seen from above;
    closed when each section is a closed loop, caps to close both ends"""
    P = np.asarray(sections, float)
    k, n = P.shape[:2]
    g = grid(P, mat, cyc_v=closed, flip=True, **opt)
    if caps and closed:
        I = np.arange(k * n).reshape(k, n)
        g["f"] += [I[:1, ::-1], I[-1:]]         # one face per end, so concave outlines (L, C, letters) stay open where they should
    return g


def resample(outline, n, closed=True):
    """the same outline with n points at equal distances. Two outlines that loft() joins need this: with points bunched in the corners of one and
    spread in the other, the surface between them twists"""
    p = np.asarray(outline, float)
    p = np.vstack([p, p[:1]]) if closed else p
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    return np.stack([np.interp(np.linspace(0, s[-1], n, endpoint=not closed), s, p[:, k]) for k in range(p.shape[1])], 1)


def rounded_rect(w, h, r, n=16):
    """rounded-rectangle outline in the plane, counterclockwise, centered on the origin"""
    r = min(r, w / 2 - 1e-6, h / 2 - 1e-6)
    a = np.linspace(0, np.pi / 2, n)
    out = []
    for i, (cx, cy) in enumerate(((w / 2 - r, h / 2 - r), (-w / 2 + r, h / 2 - r), (-w / 2 + r, -h / 2 + r), (w / 2 - r, -h / 2 + r))):
        out.append(np.stack([cx + r * np.cos(a + i * np.pi / 2), cy + r * np.sin(a + i * np.pi / 2)], 1))
    return np.vstack(out)


def carton(b, name="carton", thick=.45, fold=.9, rows=70, warp=.16, give=.9, seed=3):
    """A folded paper carton or tub, open at the top, from the numbers of box.json (fit_box.py). Returns the parts name_outside, _inside, _rim, _base.
    The outside has the materials name_front, _right, _back, _left, each with its uv laid out like the picture of flatten_label.py, so
    scene_kit.printed("front") fits as it is. thick: board, mm; fold: outer radius of the folds; warp: unevenness; give: how far full sides bulge, mm.
    The front keeps its measured dip and bulge, the back gets the same dip (a guess: look at the photo)."""
    H, W = b["height"], [b["width_top"], b["depth_top"]] * 2
    t, q = np.linspace(-1, 1, 65), np.radians(np.linspace(0, 90, 9))[1:-1]
    rng, C = np.random.default_rng(seed), []                    # columns: side, place along it, angle in the fold
    for k in range(4):
        C += [(k, x, 0.0) for x in t] + [(k, 1.0, a) for a in q]
    n, Z = len(C), np.linspace(0, 1, rows) ** .92
    noise = rng.normal(size=(rows, n))
    for ax, wrap in ((0, False), (1, True)):                    # smooth it with a wide moving average
        for _ in range(3):
            k = 13
            pad = np.take(noise, np.arange(-(k // 2), noise.shape[ax] + k // 2), ax, mode="wrap" if wrap else "clip")
            noise = np.apply_along_axis(lambda x: np.convolve(x, np.ones(k) / k, "valid"), ax, pad)
    noise *= warp / np.abs(noise).max()

    def shell(inset):
        P, r = np.zeros((rows, n, 3)), max(fold - inset, .25)
        for i, (k, x, a) in enumerate(C):
            e, o = [(1, 0), (0, 1), (-1, 0), (0, -1)][k], [(0, -1), (1, 0), (0, 1), (-1, 0)][k]
            flat = a == 0
            top = H - (b["dip"] * np.clip(1.04 - np.sqrt((x if flat else 1) ** 2 + .0016), 0, 1) if k % 2 == 0 else .35 * (1 - x * x) * flat)
            z = Z * top
            w, d = ((b[f"{s}_base"] + (b[f"{s}_top"] - b[f"{s}_base"]) * z / H) / 2 - inset for s in ("width", "depth"))
            half, dist = (w, d) if k % 2 == 0 else (d, w)
            mid = np.cos(np.pi / 2 * (x if flat else 1))
            along, out = (half - r) * (x if flat else 1) + r * np.sin(a), dist - r * (1 - np.cos(a))
            up = np.clip((z / H - .42) / .58, 0, 1)
            out = out + (b["bulge"] * (1 if k == 0 else .6) * up * up * (3 - 2 * up) * mid ** 2 if k % 2 == 0 else give * np.sin(np.pi * z / H) * mid) + noise[:, i] * flat * (1 - abs(x) ** 6)
            P[:, i] = np.stack([e[0] * along + o[0] * out, e[1] * along + o[1] * out, z], 1)
        return P
    O, I = shell(0), shell(thick)
    I[..., 2] = np.minimum(I[..., 2], O[..., 2])
    I[0, :, 2] = thick
    f = grid_faces(rows, n, cyc_v=True)[:, ::-1]
    # each face belongs to one side (the change is in the middle of the fold); u and v follow the flattened picture, true to scale
    k = np.array([c[0] if c[2] < np.radians(44) else (c[0] + 1) % 4 for c in C])
    side = np.tile(k, rows - 1)
    X, L = O.reshape(-1, 3)[f], None
    s = side[:, None]
    along = np.choose(s, [X[..., 0], X[..., 1], -X[..., 0], -X[..., 1]])
    wide = np.array([max(b["width_top"], b["width_base"]), max(b["depth_top"], b["depth_base"])] * 2)
    uv = np.stack([.5 + along / wide[s], X[..., 2] / H], -1).reshape(-1, 2)
    a = np.linspace(0, np.pi, 5)[:, None, None]
    m, h = (O[-1] + I[-1]) / 2, (O[-1] - I[-1]) / 2
    rim = m + h * np.cos(a) + np.array([0, 0, .25 * thick]) * np.sin(a)
    j = np.arange(n)
    fan = np.stack([np.roll(j, -1), j, np.full(n, n)], 1)
    base = np.concatenate([O[0], [[0, 0, 0]], I[0], [[0, 0, thick]]])
    return {f"{name}_outside": mesh(O.reshape(-1, 3), f, [f"{name}_{q}" for q in ("front", "right", "back", "left")], mi=side, uvc=uv),
            f"{name}_inside": mesh(I.reshape(-1, 3), f[:, ::-1], f"{name}_inside"),
            f"{name}_rim": grid(rim, f"{name}_edge", cyc_v=True, flip=True),
            f"{name}_base": mesh(base, np.concatenate([fan, fan[:, ::-1] + n + 1]), f"{name}_inside", smooth=False)}


def move(m, offset=(0, 0, 0), rot=None, about=(0, 0, 0)):
    """move and rotate a mesh; rot is a 3x3 matrix"""
    c = np.asarray(about, float)
    v = m["v"] - c
    m = dict(m, v=(v @ np.asarray(rot).T if rot is not None else v) + c + np.asarray(offset, float))
    return m


def corner_uv(m):
    """picture coordinates per corner of every face. Where a mesh closes, the last face runs on past 1 instead of back to 0"""
    size = np.concatenate([np.full(len(q), q.shape[1]) for q in m["f"]])
    uv, first = np.asarray(m["uv"], float)[np.concatenate([q.ravel() for q in m["f"]])], np.r_[0, np.cumsum(size)[:-1]]
    for k in (0, 1):
        if m.get("wrap", (0, 0))[k]:
            jump = np.maximum.reduceat(uv[:, k], first) - np.minimum.reduceat(uv[:, k], first) > .5
            uv[:, k] += np.repeat(jump, size) & (uv[:, k] < .5)
    return uv


def join(parts, **opt):
    """several meshes as one, each with its own material: for something copied many times that is made of more than one piece (a coin with its raised marks, a
    sweet in its paper). Attributes that one of them lacks are 0 there; bevel, subsurf and the like do not carry over, give them again in opt"""
    parts, n = list(parts), 0
    v, f, mi, uvc, mats = [], [], [], [], []
    keys = {k: np.ndim(x) for m in parts for k, x in (m.get("attr") or {}).items()}
    attr = {k: [] for k in keys}
    for m in parts:
        own = [m["mat"]] if isinstance(m["mat"], str) else list(m["mat"])
        mats += [k for k in own if k not in mats]
        num, idx = np.array([mats.index(k) for k in own]), np.concatenate([q.ravel() for q in m["f"]])
        mi.append(num[np.asarray(m["mi"], int)] if m.get("mi") is not None else np.full(sum(map(len, m["f"])), num[0]))
        uvc.append(m["uvc"] if m.get("uvc") is not None else corner_uv(m) if m.get("uv") is not None else np.zeros((len(idx), 2)))
        f += [q + n for q in m["f"]]
        v.append(m["v"])
        n += len(m["v"])
        for k, dim in keys.items():
            x = (m.get("attr") or {}).get(k)
            attr[k].append(np.zeros((len(m["v"]), 3) if dim > 1 else len(m["v"])) if x is None else np.asarray(x, float))
    out = dict(v=np.concatenate(v), f=f, uv=None, uvc=np.concatenate(uvc), mat=mats, mi=np.concatenate(mi))
    return out | ({"attr": {k: np.concatenate(x) for k, x in attr.items()}} if attr else {}) | ({"library": True} if any(m.get("library") for m in parts) else {}) | opt


def linking_number(a, b):
    """Do two closed loops pass through each other: +-1 means linked once, 0 means merely side by side (Gauss linking number).
    a, b are points (n,3) along the center line of a ring, jump ring or chain link."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    a1, b1 = np.roll(a, -1, 0), np.roll(b, -1, 0)
    r = lambda p, q: q[None] - p[:, None]
    A, B, C, D = r(a, b), r(a, b1), r(a1, b1), r(a1, b)
    nrm = lambda x: np.linalg.norm(x, axis=-1)

    def solid(x, y, z):         # solid angle of triangle x y z seen from the origin
        n = (x * np.cross(y, z)).sum(-1)
        d = nrm(x) * nrm(y) * nrm(z) + (x * y).sum(-1) * nrm(z) + (y * z).sum(-1) * nrm(x) + (z * x).sum(-1) * nrm(y)
        return 2 * np.arctan2(n, d)
    return float((solid(A, B, C) + solid(A, C, D)).sum() / (4 * np.pi))


def check_mesh(m):
    """common mesh faults: open edges, edges with more than two faces, faces turned the wrong way, a solid turned inside out. Returns counts."""
    E = np.concatenate([np.stack([q, np.roll(q, -1, 1)], -1).reshape(-1, 2) for q in m["f"]])
    E = E[E[:, 0] != E[:, 1]]
    key = lambda e: e[:, 0] * (len(m["v"]) + 1) + e[:, 1]
    _, n = np.unique(key(np.sort(E, 1)), return_counts=True)
    _, d = np.unique(key(E), return_counts=True)
    # a solid that is closed once equal points are joined must have a positive volume, otherwise its faces point inward
    w = np.unique(m["v"].round(6), axis=0, return_inverse=True)[1].ravel()
    W = np.sort(w[E], 1)
    k = np.unique(key(W[W[:, 0] != W[:, 1]]), return_counts=True)[1]
    vol = sum(np.einsum("ij,ij->", m["v"][q[:, 0]], np.cross(m["v"][q[:, i]], m["v"][q[:, i + 1]])) for q in m["f"] for i in range(1, q.shape[1] - 1))
    return dict(open=int((n == 1).sum()), nonmanifold=int((n > 2).sum()), flipped=int((d > 1).sum()), inside_out=int(vol < 0 and (k > 1).all()))
