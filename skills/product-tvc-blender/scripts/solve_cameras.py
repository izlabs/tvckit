# SPDX-License-Identifier: GPL-3.0-or-later
"""Solve the camera of every photo and the 3D position of every hand-picked landmark in one go.
python solve_cameras.py [--landmarks landmarks.json] [--leave-out]      writes cameras.json, in mm

landmarks.json:
{ "photos": { "front": {"file": "photos/front.jpg", "az": 0, "el": 5},                 angles guessed by eye, 20 degrees off is fine;
                                                                                      el > 0 looks down (you see into an open top), el < 0 looks up
              "angled": {"file": "photos/angled.jpg", "az": 40, "el": 25, "roll": 0,
                          "focal_mm": 85, "focal_tol": 0.3,                             focal length for a 36 mm frame; default 85, loosely held
                          "lens": "a",                                                  photos with the same lens name share one focal length
                          "center": [600, 600], "model": "persp" } },                   center: if the photo was cropped off-center; model "ortho" for very long lenses
  "points": { "cap_left_corner": {"front": [412, 188], "angled": [377, 240]}, ... },    points visible in at least two photos
  "circles": { "rim": {"diameter": 86.8, "top": 80, "round": 1.7,                       round products: edges around the axis, see below
                       "clicks": {"front": [[134, 271], [888, 271], [510, 295]], ...}} },
  "constraints": { "distance": [["base_left", "base_right", 62.0]],                     at least one real dimension, mm (or the diameter of a circle)
                   "plane": [["cap_left_corner", "z", 0]], "mirror": [["left", "right", "x"]],
                   "same": [["a", "b", "z"]] },                                         a and b share the same z
  "check_distance": [["base_left", "cap_top", 118.0]] }                                 a second dimension, only to check, not used to solve

Aim for 8 or more points per photo, spread front/back, left/right, top/bottom. Never take points from your own model.

Circles. A cup, bottle or jar has few corners, but its rim, base and grooves are circles around one axis, and that axis becomes x = y = 0.
Click 4 to 10 places along the outermost outline of the edge in each photo, always including the far left and far right; clicks need not match
between photos. diameter: outer diameter, mm. Height, one of: top (highest point of the edge), bottom (lowest point), z (its middle).
round: radius of the rounding, mm, a guess is enough (a rolled rim, a soft base corner); leave it out for a sharp edge.
Whatever is left out is solved; check_diameter is only compared. A round shape does not show where its front is: also give a few points
(label corners, a handle, a print), otherwise the turn around the axis rests on the guessed az.

Without circles, use plane constraints to fix the frame: three points of the base at z = 0, and x = 0 or a mirror pair for the middle."""
import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from scipy.optimize import least_squares  # noqa: E402
from scipy.spatial.transform import Rotation as Ro  # noqa: E402
from camera_math import look  # noqa: E402
from tvc_common import imread, load_project, result  # noqa: E402

AX = dict(x=0, y=1, z=2)
RING = np.linspace(0, 2 * np.pi, 145)[:-1]
RING = np.stack([np.cos(RING), np.sin(RING), 0 * RING], 1)


def outline_distance(p, poly):
    """signed distance of points p to a closed convex outline, positive outside"""
    d = np.roll(poly, -1, 0) - poly
    m = p[:, None] - poly[None]
    k = np.clip((m * d).sum(2) / ((d ** 2).sum(1) + 1e-12), 0, 1)
    g = np.linalg.norm(m - k[..., None] * d, axis=2)
    j, i = g.argmin(1), np.arange(len(p))
    turn = np.sign((poly[:, 0] * np.roll(poly[:, 1], -1) - poly[:, 1] * np.roll(poly[:, 0], -1)).sum())
    side = -turn * (d[None, :, 0] * m[..., 1] - d[None, :, 1] * m[..., 0])
    return g[i, j] * np.where(side.max(1) > 0, 1, -1)       # outside as soon as one edge has the point on its outer side


class Problem:
    def __init__(s, L, sizes):
        s.L, s.ph = L, list(L["photos"])
        s.P = {k: v for k, v in L.get("points", {}).items() if v}
        s.nm = list(s.P)
        s.ix = {n: i for i, n in enumerate(s.nm)}
        ob = [(s.ph.index(c), s.ix[n], *xy) for n in s.nm for c, xy in s.P[n].items()]
        s.ci, s.pi = np.array([o[0] for o in ob], int), np.array([o[1] for o in ob], int)
        s.uv = np.array([o[2:] for o in ob], float).reshape(-1, 2)
        I = [L["photos"][n] for n in s.ph]
        s.size = np.array([sizes[n] for n in s.ph], float)
        s.cen = np.array([i.get("center") or z / 2 for i, z in zip(I, s.size)], float)
        s.orth = np.array([i.get("model", "persp") == "ortho" for i in I])
        s.R0 = np.array([look(i.get("az", 0), i.get("el", 0), i.get("roll", 0)) for i in I])
        s.f0 = np.array([i.get("focal_mm", 85) / 36 * z.max() for i, z in zip(I, s.size)])
        s.ftol = np.array([i.get("focal_tol", .35 if "focal_mm" not in i else .08) for i in I])
        lens = [i.get("lens") for i in I]
        s.lens = [q for n in dict.fromkeys(lens) if n is not None for q in [[k for k, m in enumerate(lens) if m == n and not s.orth[k]]] if len(q) > 1]
        s.con = L.get("constraints", {})
        s.scale = np.median(s.size.max(1)) / 1000        # in a larger photo the same clicking error is more pixels
        s.circ = [dict(c, name=n) for n, c in L.get("circles", {}).items()]
        s.cc = [(s.ph.index(p), q, np.array(xy, float).reshape(-1, 2)) for q, c in enumerate(s.circ) for p, xy in c["clicks"].items() if len(xy)]
        s.nc, s.np, s.nq = len(s.ph), len(s.nm), len(s.circ)
        s.nv = 7 * s.nc + 3 * s.np + 3 * s.nq

    # unknowns: 7 per photo (turn, shift, log distance, log focal), 3 per point, 3 per circle (log outer radius, middle z, log rounding)
    def split(s, v):
        a, b = 7 * s.nc, 7 * s.nc + 3 * s.np
        return v[:a].reshape(-1, 7), v[a:b].reshape(-1, 3), v[b:].reshape(-1, 3)

    def start(s):
        """Near-orthographic start: alternate between the 3D points and each photo's scale and shift, keeping the guessed angles.
        Circles join in as their center, halfway between their leftmost and rightmost clicks."""
        nc, npt = s.nc, s.np + s.nq
        ends = [(xy[xy[:, 0].argmin()], xy[xy[:, 0].argmax()]) for _, _, xy in s.cc]
        ci = np.r_[s.ci, [c for c, _, _ in s.cc]].astype(int)
        pi = np.r_[s.pi, [s.np + q for _, q, _ in s.cc]].astype(int)
        uv = np.vstack([s.uv, *[(a + b)[None] / 2 for a, b in ends]])
        k = np.full(nc, 1.0)
        w = uv - s.cen[ci]
        X = np.zeros((npt, 3))
        t = np.array([w[ci == c].mean(0) if (ci == c).any() else [0, 0] for c in range(nc)])
        known = [(c, np.linalg.norm(b - a) / s.circ[q]["diameter"]) for (c, q, _), (a, b) in zip(s.cc, ends) if s.circ[q].get("diameter")]
        seen = {c: float(np.median([x for d, x in known if d == c])) for c in {c for c, _ in known}}      # pixels per mm, read off a known diameter
        for c in seen:
            k[c] = seen[c]
        for _ in range(60):
            for i in range(npt):
                m = pi == i
                A = (s.R0[ci[m], :2] * k[ci[m], None, None]).reshape(-1, 3)
                b = (w[m] - t[ci[m]]).ravel()
                if i >= s.np:       # circle centers lie on the axis
                    X[i] = [0, 0, (A[:, 2] @ b + 1e-3 * X[i, 2]) / (A[:, 2] @ A[:, 2] + 1e-3)]
                else:
                    X[i] = np.linalg.solve(A.T @ A + 1e-3 * np.eye(3), A.T @ b + 1e-3 * X[i])
            if not s.nq:
                X -= X.mean(0)
            for c in range(nc):
                m = ci == c
                q = X[pi[m]] @ s.R0[c, :2].T
                if c in seen:
                    t[c] = (w[m] - q * k[c]).mean(0)
                    continue
                A = np.c_[q.ravel(), np.tile(np.eye(2), (m.sum(), 1))]
                k[c], *t[c] = np.linalg.lstsq(A, w[m].ravel(), rcond=None)[0]
            k = np.maximum(np.abs(k), 1e-9)
            if not seen:
                X *= k[0]
                k /= k[0]
        if not seen:
            d = [(np.linalg.norm(X[s.ix[a]] - X[s.ix[b]]), v) for a, b, v in s.con.get("distance", [])]
            mm = np.median([v / max(q, 1e-9) for q, v in d]) if d else 100 / max(np.ptp(X, axis=0).max(), 1e-9)
            X, k = X * mm, k / mm
        Q = np.zeros((s.nq, 3))
        for q, c in enumerate(s.circ):
            wide = [np.linalg.norm(b - a) / k[i] for (i, j, _), (a, b) in zip(s.cc, ends) if j == q]
            r = (c.get("diameter") or np.median(wide)) / 2
            rd = c.get("round") or 0
            z = c["z"] if "z" in c else c["top"] - rd if "top" in c else c["bottom"] + rd if "bottom" in c else None
            Q[q] = np.log(r), np.nan if z is None else z, np.log(max(rd, 1e-6))
        s.Q0 = Q.copy()
        if s.nq:                    # slide along the axis to the heights that are known
            off = [z - X[s.np + q, 2] for q, z in enumerate(Q[:, 1]) if np.isfinite(z)]
            off = np.median(off) if off else -X[s.np:, 2].min()
            X[:, 2] += off
            t = t - k[:, None] * off * s.R0[:, :2, 2]
            Q[:, 1] = np.where(np.isfinite(Q[:, 1]), Q[:, 1], X[s.np:, 2])
        rad = np.exp(Q[:, 0]) if s.nq else np.zeros(0)
        s.span = max([np.ptp(X, axis=0).max(), *(2 * rad)])
        c = np.zeros((nc, 7))
        for i in range(nc):
            c[i, :3] = Ro.from_matrix(s.R0[i]).as_rotvec()
            c[i, 3:5] = t[i] / k[i]
            c[i, 5] = 0.0 if s.orth[i] else np.log(s.f0[i] / k[i])
            c[i, 6] = np.log(k[i] if s.orth[i] else s.f0[i])
        s.logf0 = c[:, 6].copy()
        v = np.r_[c.ravel(), X[:s.np].ravel(), Q.ravel()]
        s.pattern(v)
        return v

    def proj(s, c, X, ci):
        q = Ro.from_rotvec(c[ci, :3]).apply(X) + np.c_[c[ci, 3], c[ci, 4], np.where(s.orth[ci], 0, np.exp(np.minimum(c[ci, 5], 50)))]
        z = np.where(s.orth[ci], 1.0, q[:, 2])
        return np.exp(c[ci, 6])[:, None] * q[:, :2] / z[:, None] + s.cen[ci]

    def circle_errors(s, c, Q):
        """per photo and circle: distance of every click to the outline of the rounded edge, px"""
        out = []
        for i, q, xy in s.cc:
            rd = np.exp(Q[q, 2])
            rd = 0.0 if rd < 1e-5 else rd
            C = RING * (np.exp(Q[q, 0]) - rd) + [0, 0, Q[q, 1]]
            p = s.proj(c, C, np.full(len(C), i))
            depth = 1.0 if s.orth[i] else np.exp(c[i, 5])
            out.append(outline_distance(xy, p) - rd * np.exp(c[i, 6]) / depth)
        return out

    def residual(s, v, keep, soft):
        """Only clicks are softened: one wrong click may be ignored, a given dimension or lens may not."""
        c, X, Q = s.split(v)
        def tame(r, n):
            return r * (np.sqrt(2 * (np.sqrt(1 + (n / soft) ** 2) - 1)) * soft / np.maximum(n, 1e-9))[..., None]
        r = []
        if s.np:
            e = (s.proj(c, X[s.pi], s.ci) - s.uv) / s.scale
            r.append((tame(e, np.linalg.norm(e, axis=1)) * keep[:, None]).ravel())
        for e in s.circle_errors(c, Q):
            e = e / s.scale
            r.append(tame(e[:, None], np.abs(e)).ravel())
        u = 200 / s.span        # soft but tight: 0.5% of the product's length counts like 1 pixel
        P = lambda n: X[s.ix[n]]
        r.append([(np.linalg.norm(P(a) - P(b)) - d) * u * 5 for a, b, d in s.con.get("distance", [])])
        r.append([(P(a)[AX[k]] - q) * u * 3 for a, k, q in s.con.get("plane", [])])
        r.append([(P(a)[AX[k]] - P(b)[AX[k]]) * u * 3 for a, b, k in s.con.get("same", [])])
        for a, b, k in s.con.get("mirror", []):
            r.append((P(a) * np.where(np.arange(3) == AX[k], -1, 1) - P(b)) * u * 3)
        for q, g in enumerate(s.circ):
            rd = np.exp(Q[q, 2])
            z = Q[q, 1] - g["z"] if "z" in g else Q[q, 1] + rd - g["top"] if "top" in g else Q[q, 1] - rd - g["bottom"] if "bottom" in g else 0.0
            r.append([(2 * np.exp(Q[q, 0]) - g["diameter"]) * u * 5 if g.get("diameter") else 0.0, z * u * 5, (Q[q, 2] - s.Q0[q, 2]) * (3 if g.get("round") else 100)])
        r.append(np.where(s.orth, 0, (c[:, 6] - s.logf0) / s.ftol * 2))        # keep the focal length in a sensible range
        for g in s.lens:
            f = c[g, 6] - np.log(s.size[g].max(1))
            r.append((f - f.mean()) * 1000)
        dR = np.einsum("nij,nkj->nik", Ro.from_rotvec(c[:, :3]).as_matrix(), s.R0)
        r.append(Ro.from_matrix(dR).as_rotvec().ravel() * .5)               # very loose, only stops the whole frame from drifting
        r.append(X.ravel() * u * .001)
        return np.concatenate([np.ravel(np.asarray(x, float)) for x in r])

    def pattern(s, v):
        """Which unknowns touch which residual, and groups of unknowns that can be varied together: a fast numeric derivative."""
        keep, rng = np.ones(len(s.uv), bool), np.random.default_rng(0)
        v = v + rng.normal(0, 1e-3, len(v))
        r0 = s.residual(v, keep, 1e9)
        S = np.zeros((len(r0), len(v)), bool)
        for j in range(len(v)):
            w = v.copy()
            w[j] += 1e-4
            S[:, j] = s.residual(w, keep, 1e9) != r0
        a, b = 7 * s.nc, 7 * s.nc + 3 * s.np        # an exact zero by chance must not hide a link
        if s.np:
            for n, (i, p) in enumerate(zip(s.ci, s.pi)):
                S[2 * n:2 * n + 2, 7 * i:7 * i + 7] = S[2 * n:2 * n + 2, a + 3 * p:a + 3 * p + 3] = True
        n = 2 * len(s.uv)
        for i, q, xy in s.cc:
            S[n:n + len(xy), 7 * i:7 * i + 7] = S[n:n + len(xy), b + 3 * q:b + 3 * q + 3] = True
            n += len(xy)
        s.groups, busy = [], []
        for j in np.argsort(-S.sum(0)):
            for g, u in zip(s.groups, busy):
                if not (u & S[:, j]).any():
                    g.append(j)
                    u |= S[:, j]
                    break
            else:
                s.groups.append([j])
                busy.append(S[:, j].copy())
        s.S = S

    def jac(s, v, keep, soft):
        r0, J = s.residual(v, keep, soft), np.zeros(s.S.shape)
        h = 1e-6 * np.maximum(np.abs(v), 1)
        for g in s.groups:
            w = v.copy()
            w[g] += h[g]
            d = s.residual(w, keep, soft) - r0
            for j in g:
                J[s.S[:, j], j] = d[s.S[:, j]] / h[j]
        return J

    def solve(s, v, keep=None, stages=(30, 5, 2), tries=100):
        keep = np.ones(len(s.uv), bool) if keep is None else keep
        for k in stages:
            v = least_squares(s.residual, v, s.jac, args=(keep, k), x_scale="jac", max_nfev=tries, ftol=1e-7, xtol=1e-7).x
        return v

    def face_front(s, v, like=None):
        """Circles leave the turn around the axis open. Unless a constraint in x or y settles it, turn everything so the photos agree best with the guessed az (or with the cameras in like)."""
        if any(k in "xy" for r in (*s.con.get("plane", []), *s.con.get("mirror", []), *s.con.get("same", [])) for k in r[1:] if isinstance(k, str) and k in AX):
            return v
        c, X, Q = (q.copy() for q in s.split(v))
        R = Ro.from_rotvec(c[:, :3]).as_matrix()
        az = lambda R: np.arctan2(-R[:, 2, 0], R[:, 2, 1])
        turn = np.angle(np.exp(1j * (az(s.R0 if like is None else like) - az(R))))
        level = np.abs(R[:, 2, 2]) < .9             # seen from right above, az says little
        turn = np.median(turn[level] if level.any() else turn)
        Z = Ro.from_euler("z", turn).as_matrix()
        c[:, :3] = Ro.from_matrix(R @ Z.T).as_rotvec()
        return np.r_[c.ravel(), (X @ Z.T).ravel(), Q.ravel()]

    def cost(s, v):
        return float((s.residual(v, np.ones(len(s.uv), bool), 2) ** 2).sum())

    def flip(s, v):
        """A circle seen almost edge-on has the same outline from a little above and a little below: try both for each such photo."""
        note = []
        for i in sorted({i for i, _, _ in s.cc}):
            c, X, Q = s.split(v)
            R = Ro.from_rotvec(c[i, :3]).as_matrix()
            el = np.degrees(np.arcsin(np.clip(-R[2, 2], -1, 1)))
            if abs(el) > 15:
                continue
            mid = np.array([0, 0, np.mean(Q[:, 1])])
            T = np.array([c[i, 3], c[i, 4], 0 if s.orth[i] else np.exp(c[i, 5])])
            p = R @ mid + T                                 # keep the middle of the product where it is and nod the camera
            az = np.degrees(np.arctan2(-R[2, 0], R[2, 1]))
            R2 = look(az, -el, 0)
            T2 = p - R2 @ mid
            w = v.copy()
            w[7 * i:7 * i + 5] = *Ro.from_matrix(R2).as_rotvec(), T2[0], T2[1]
            if not s.orth[i]:
                w[7 * i + 5] = np.log(T2[2])
            w = s.solve(w, stages=(5, 2), tries=40)
            a, b = s.cost(v), s.cost(w)
            c2 = s.split(w)[0]
            el2 = np.degrees(np.arcsin(np.clip(-Ro.from_rotvec(c2[i, :3]).as_matrix()[2, 2], -1, 1)))
            if np.sign(el2) == np.sign(el) or abs(el2 - el) < 1:
                continue
            if b < a:
                v = w
            if max(a, b) < 1.25 * min(a, b) + 2:
                note.append(f"photo {s.ph[i]}: a camera {el:+.1f} and {el2:+.1f} degrees up fit almost equally well. If you can see into the opening or onto the top, el must be positive; add points on the front and back of the product to settle it")
        return v, note

    def errors(s, v):
        c, X, _ = s.split(v)
        return np.linalg.norm(s.proj(c, X[s.pi], s.ci) - s.uv, axis=1) if s.np else np.zeros(0)


def report(s, v):
    c, X, Q = s.split(v)
    e, warn = s.errors(v), []
    ce = [np.abs(q) for q in s.circle_errors(c, Q)]
    print(f"{'photo':14s} {'clicks':>6s} {'median':>6s} {'max':>8s}  focal length for a 36 mm frame, camera direction, worst click")
    mm = np.exp(c[:, 6]) * 36 / s.size.max(1)
    for i, n in enumerate(s.ph):
        m = s.ci == i
        rows = [(d, s.nm[p]) for d, p in zip(e[m], s.pi[m])] + [(d, f"circle {s.circ[q]['name']}") for (j, q, _), r in zip(s.cc, ce) if j == i for d in r]
        if not rows:
            sys.exit(f"Photo {n} has no clicks at all.")
        d = np.array([r[0] for r in rows])
        R = Ro.from_rotvec(c[i, :3]).as_matrix()
        az, el = np.degrees(np.arctan2(-R[2, 0], R[2, 1])), np.degrees(np.arcsin(np.clip(-R[2, 2], -1, 1)))
        f = "parallel" if s.orth[i] else f"{mm[i]:.0f} mm"
        print(f"{n:14s} {len(d):6d} {np.median(d):6.1f} {d.max():8.1f}  {f}, az {az:.0f} el {el:.0f}, {rows[d.argmax()][1]}")
        if len(d) < 8:
            warn.append(f"photo {n} has only {len(d)} clicks, aim for 8")
        on = [xy for j, _, xy in s.cc if j == i]
        q = np.vstack([s.uv[m], *on])
        if not on:
            if np.ptp(X[s.pi[m]] @ R[2]) < .15 * s.span:
                warn.append(f"photo {n}: the points lie almost on one plane facing the camera, the solution is weak")
        elif m.sum() < 2:
            warn.append(f"photo {n}: circles only, so its turn around the axis is just the guessed az; add points that show where the front is")
        if np.ptp(q, axis=0).min() < .15 * np.ptp(q, axis=0).max():
            warn.append(f"photo {n}: the clicks are almost on one line, add some on the empty side")
    bad = [(e[j], s.nm[s.pi[j]], s.ph[s.ci[j]]) for j in np.argsort(-e) if e[j] > 5 * s.scale]
    bad += [(d, f"circle {s.circ[q]['name']} click {k + 1}", s.ph[i]) for (i, q, _), r in zip(s.cc, ce) for k, d in enumerate(r) if d > 5 * s.scale]
    if bad:
        warn.append("check for misclicks: " + ", ".join(f"{n} in {p} off by {d:.1f}" for d, n, p in sorted(bad, reverse=True)[:8]))
    one = [n for i, n in enumerate(s.nm) if (s.pi == i).sum() < 2]
    if one:
        warn.append(f"seen in one photo only, 3D position unreliable without a constraint: {', '.join(one)}")
    free = [i for i in np.flatnonzero(~s.orth) if not any(i in g for g in s.lens)]
    if len(free) > 1 and mm[free].max() > 1.12 * mm[free].min():
        warn.append(f"focal lengths differ from {mm[free].min():.0f} to {mm[free].max():.0f} mm. That is normal for web photos. Only if you know they were taken with one lens at one zoom, give them the same \"lens\" name; a wrongly shared lens bends the cameras")
    far = [s.ph[i] for i in np.flatnonzero(~s.orth) if abs(c[i, 6] - s.logf0[i]) > 1.5 * s.ftol[i]]
    if far:
        warn.append(f"focal length far from the expected value in {', '.join(far)}: check the clicks, or whether the photo was cropped off-center")
    for q, g in enumerate(s.circ):
        D, rd = 2 * np.exp(Q[q, 0]), np.exp(Q[q, 2])
        print(f"circle {g['name']}: diameter {D:.1f} mm, middle at z {Q[q, 1]:.1f}" + (f", rounding {rd:.1f} mm" if rd > 1e-4 else ""))
        if g.get("check_diameter") and abs(D / g["check_diameter"] - 1) > .02:
            warn.append(f"circle {g['name']}: solved diameter {D:.1f} mm, real {g['check_diameter']:.1f} mm")
    for a, b, d in s.L.get("check_distance", []):
        q = np.linalg.norm(X[s.ix[a]] - X[s.ix[b]])
        print(f"second dimension {a} - {b}: solved {q:.1f} mm, real {d:.1f} mm, off by {100 * (q / d - 1):+.1f}%")
        if abs(q / d - 1) > .02:
            warn.append(f"check dimension {a} - {b} is more than 2% off")
    known = len(s.con.get("distance", [])) + sum(bool(g.get("diameter")) for g in s.circ) + (sum(any(k in g for k in ("top", "bottom", "z")) for g in s.circ) > 1)
    if known < 2 and not s.L.get("check_distance") and not any(g.get("check_diameter") for g in s.circ):
        warn.append("no second dimension to verify the scale (check_distance or check_diameter)")
    if not s.nq:
        fixed = {k for _, k, _ in s.con.get("plane", [])} | {k for *_, k in s.con.get("mirror", [])}
        if fixed != {"x", "y", "z"}:
            warn.append(f"nothing fixes the origin along {', '.join(sorted({'x', 'y', 'z'} - fixed))}: add plane constraints (three base points at z = 0 also set it upright), or the model has to follow this arbitrary frame")
    return e, ce, warn


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--landmarks", default="landmarks.json")
    p.add_argument("--out", default="cameras.json")
    p.add_argument("--leave-out", action="store_true", help="drop each click in turn and predict it, to find points that drag the solution")
    a = p.parse_args()
    root = load_project()["root"]
    L = json.loads((root / a.landmarks).read_text(encoding="utf-8-sig"))
    con, circ = L.get("constraints", {}), L.get("circles", {})
    if not con.get("distance") and not any(c.get("diameter") for c in circ.values()):
        sys.exit("Need at least one real dimension, in constraints.distance or as the diameter of a circle, to get millimeters.")
    names = {n for k in ("distance", "plane", "mirror", "same") for r in con.get(k, []) for n in r[:2 if k != "plane" else 1]} | {n for r in L.get("check_distance", []) for n in r[:2]}
    miss = names - set(L.get("points", {}))
    if miss:
        sys.exit(f"Constraints mention points missing from points: {', '.join(sorted(miss))}")
    lost = {q for v in (*L.get("points", {}).values(), *(c.get("clicks", {}) for c in circ.values())) for q in v} - set(L["photos"])
    if lost:
        sys.exit(f"Clicks for photos that are not listed under photos: {', '.join(sorted(lost))}")
    empty = [n for n, c in circ.items() if not c.get("clicks")]
    if empty:
        sys.exit(f"Circles without clicks: {', '.join(empty)}")
    sizes = {n: i.get("size") or imread(root / i["file"]).shape[1::-1] for n, i in L["photos"].items()}
    s = Problem(L, sizes)
    v = s.solve(s.start())
    note = []
    if s.nq:
        v = s.solve(s.face_front(v), stages=(5, 2))
        v, note = s.flip(v)
        v = s.face_front(v)
    e, ce, warn = report(s, v)
    warn = note + warn
    if a.leave_out:
        js = [j for j in range(len(s.uv)) if (s.pi == s.pi[j]).sum() >= 3]

        def predict(j):
            return s.errors(s.solve(v, np.arange(len(s.uv)) != j, (2,), 15))[j], s.nm[s.pi[j]], s.ph[s.ci[j]]
        with ThreadPoolExecutor(4) as ex:
            out = sorted(ex.map(predict, js), reverse=True)
        if out:
            print(f"left out one click at a time ({len(out)} clicks, only points seen in 3+ photos): median prediction error {np.median([o[0] for o in out]):.1f} px; worst: " + ", ".join(f"{n} in {q} {d:.1f}" for d, n, q in out[:6]))
        else:
            warn.append("no point is seen in 3 or more photos, leave-out not possible")
    c, X, Q = s.split(v)
    cams = {}
    for i, n in enumerate(s.ph):
        t = [c[i, 3], c[i, 4], 3 * s.span if s.orth[i] else np.exp(c[i, 5])]
        mine = np.concatenate([e[s.ci == i], *[r for (j, _, _), r in zip(s.cc, ce) if j == i]])
        cams[n] = dict(file=L["photos"][n].get("file"), size=[int(q) for q in s.size[i]], center=s.cen[i].tolist(), model="ortho" if s.orth[i] else "persp",
                       f=float(np.exp(c[i, 6])), R=Ro.from_rotvec(c[i, :3]).as_matrix().tolist(), t=[float(q) for q in t], error_median=float(np.median(mine)))
    rings = {g["name"]: dict(diameter=float(2 * np.exp(Q[q, 0])), z=float(Q[q, 1]), round=float(np.exp(Q[q, 2])) if g.get("round") else 0.0) for q, g in enumerate(s.circ)}
    (root / a.out).write_text(json.dumps(dict(cameras=cams, points={n: X[i].tolist() for i, n in enumerate(s.nm)}, circles=rings), indent=1), encoding="utf-8")
    for w in warn:
        print("WARNING:", w)
    al = np.concatenate([e, *ce])
    result(f"{len(s.ph)} photos, {len(s.nm)} points, {s.nq} circles, {len(al)} clicks; error median {np.median(al):.1f}, max {al.max():.1f} px; {len(warn)} warnings; wrote {a.out}")


if __name__ == "__main__":
    main()
