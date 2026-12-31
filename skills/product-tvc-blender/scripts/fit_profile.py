# SPDX-License-Identifier: GPL-3.0-or-later
"""Round products (cup, bottle, jar, vase, candle): read the profile of a body off its outlines in all photos and sharpen the cameras with it.
python fit_profile.py --bottom 0 --top 76 [--photos front,right] [--exclude front:690,100,1000,900 ...] [--knots 20] [--closed-top] [--hold-bottom] [--keep-cameras]

Needs landmarks.json with at least one circle and the cameras.json made from it by solve_cameras.py; the body stands on the z axis.
--bottom, --top    heights between which the body is one smooth wall, mm. Leave out a rolled rim, a lid or a foot: build those as parts of their own
--exclude          photo:box, places where something else forms the outline (label, hand, cord). A handle is usually recognized by itself
--hold-bottom      the bottom height is a real measurement, not an estimate (you know the total height): it then helps to set the scale
--knots            how many radii describe the wall; they gather where it bends. More for a wall with many steps or grooves
--closed-top       the top end is a visible flat surface, not an opening or the underside of a lid
Works only for photos with an even background. Writes profile.json [[radius, z], ...] in mm, bottom to top, for lathe(); updates cameras.json;
draws out/profile.jpg. Open that image: the red line must lie on the outline of the body, blue dots were used, grey ones ignored.

In a part: FILES = ["profile.json"], then json.loads((ctx.root / "profile.json").read_text())["profile"]."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from scipy.optimize import least_squares  # noqa: E402
from scipy.spatial.transform import Rotation as Ro  # noqa: E402
from camera_math import load  # noqa: E402
from compare import photo_mask  # noqa: E402
from solve_cameras import RING, Problem  # noqa: E402
from tvc_common import box, imread, imwrite, load_project, on_white, result  # noqa: E402

ENDS = (0, .004, .012, .03, .06, .11, .2, .35, .5, .65, .8, .9, .96, 1)       # always present; the bottom edge needs the finest steps


def outline(im, step):
    """outline of the product, to a fraction of a pixel: halfway between background and product color along the normal"""
    m = photo_mask(im)
    if m is None:
        return None
    con = max(cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0], key=len)[:, 0].astype(float)
    k = 9
    s = np.stack([np.convolve(np.r_[con[-k:, i], con[:, i], con[:k, i]], np.ones(2 * k + 1) / (2 * k + 1), "valid") for i in (0, 1)], 1)
    t = np.roll(s, -1, 0) - np.roll(s, 1, 0)
    n = np.stack([t[:, 1], -t[:, 0]], 1) / np.maximum(np.linalg.norm(t, axis=1), 1e-9)[:, None]
    con, n = con[::step], n[::step]
    inside = m[np.clip((con - 4 * n)[:, 1], 0, m.shape[0] - 1).astype(int), np.clip((con - 4 * n)[:, 0], 0, m.shape[1] - 1).astype(int)] > 0
    n = np.where(inside[:, None], n, -n)        # outward
    d = np.arange(-4, 4.01, .25)
    q = (con[:, None] + n[:, None] * d[None, :, None]).astype(np.float32)
    f = cv2.remap(im.astype(np.float32), q[..., 0], q[..., 1], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    a, b = f[:, :4].mean(1), f[:, -4:].mean(1)
    g = ((f - b[:, None]) * (a - b)[:, None]).sum(2) / np.maximum(((a - b) ** 2).sum(1), 1e-6)[:, None]
    hit = (g[:, :-1] >= .5) & (g[:, 1:] < .5)
    j = hit.argmax(1)
    i = np.arange(len(con))
    x = d[j] + (g[i, j] - .5) / np.maximum(g[i, j] - g[i, j + 1], 1e-6) * .25
    H, W = m.shape
    ok = hit.any(1) & (con[:, 0] > 3) & (con[:, 1] > 3) & (con[:, 0] < W - 4) & (con[:, 1] < H - 4)
    return (con + n * x[:, None])[ok]


class Body(Problem):
    """the clicks of solve_cameras.py plus a wall of revolution that every outline ray must graze"""

    def __init__(s, L, sizes, z, closed_top, hold):
        super().__init__(L, sizes)
        s.hold = 5 if hold else .3
        s.z0, s.closed, s.K = np.asarray(z, float), closed_top, len(z)
        s.low = (z[-1] - s.z0) / (z[-1] - z[0])         # how far each height follows when the bottom end moves
        s.tail = s.K + 1        # extra unknowns: true height of the bottom end, log radii
        s.rays = []             # (photo index, pixels)

    def body(s, v):
        """radii and heights of the wall"""
        return np.exp(v[-s.K:]), s.z0 + v[-s.tail] * s.low

    def load(s, cams, pts, rings, r):
        c = np.zeros((s.nc, 7))
        for i, n in enumerate(s.ph):
            q = cams[n]
            c[i] = *Ro.from_matrix(q.R).as_rotvec(), *q.t[:2], 0 if q.ortho else np.log(q.t[2]), np.log(q.f)
        X = np.array([pts[n] for n in s.nm]).reshape(-1, 3)
        Q = np.array([[np.log(rings[g["name"]]["diameter"] / 2), rings[g["name"]]["z"], np.log(max(rings[g["name"]]["round"], 1e-6))] for g in s.circ])
        s.Q0 = Q.copy()
        s.Q0[:, 2] = [np.log(max(g.get("round") or 0, 1e-6)) for g in s.circ]
        s.logf0 = np.where(s.orth, c[:, 6], np.log(s.f0))
        s.span = max(np.ptp(X, axis=0).max() if len(X) else 0, np.ptp(s.z0), 2 * r.max())
        return np.r_[c.ravel(), X.ravel(), Q.ravel(), 0.0, np.log(r)]

    def graze(s, v, i, uv, detail=False):
        """smallest distance in px between each viewing ray and the wall: 0 grazes it, negative cuts through it"""
        c, (r, z) = v[7 * i:7 * i + 7], s.body(v)
        R = Ro.from_rotvec(c[:3]).as_matrix()
        p = (uv - s.cen[i]) / np.exp(c[6])
        if s.orth[i]:
            o, d = (np.c_[p, 0 * p[:, 0]] - [c[3], c[4], 0]) @ R, np.broadcast_to(R[2], (len(p), 3))
        else:
            T = np.array([c[3], c[4], np.exp(c[5])])
            d = np.c_[p, np.ones(len(p))] @ R
            ln = np.linalg.norm(d, axis=1)
            o, d = np.broadcast_to(-R.T @ T, d.shape), d / ln[:, None]
        t0 = -((o - [0, 0, z.mean()]) * d).sum(1)
        reach = np.hypot(r.max(), np.ptp(z) / 2) * 1.05
        t = t0[:, None] + np.linspace(-reach, reach, 41)[None]
        k = np.arange(len(uv))
        for m in (41, 9):       # coarse, then fine around the best place
            Y = o[:, None] + t[..., None] * d[:, None]
            D, e = s.wall(np.hypot(Y[..., 0], Y[..., 1]), Y[..., 2], r, z)
            j = np.clip(D.argmin(1), 1, m - 2)
            if m == 41:
                h = t[:, 1] - t[:, 0]
                t = t[k, j][:, None] + h[:, None] * np.linspace(-1, 1, 9)[None]
        y0, y1, y2 = D[k, j - 1], D[k, j], D[k, j + 1]
        g = y1 - (y0 - y2) ** 2 / np.maximum(8 * (y0 - 2 * y1 + y2), 1e-9) * (np.abs(y0 - y2) < 4 * np.abs(y0 - 2 * y1 + y2))
        px = g * np.exp(c[6]) / (1 if s.orth[i] else np.maximum((t[k, j] / ln), 1e-6))
        return (px, e[k, j]) if detail else px

    def wall(s, rho, h, r, z):
        """signed distance to the solid of revolution in the (radius, height) half-plane, and whether the nearest spot is the top end"""
        P = np.vstack([[0, z[0]], np.c_[r, z], [0, z[-1]]])
        a, d = P[:-1], np.diff(P, axis=0)
        w0, w1 = rho[..., None] - a[:, 0], h[..., None] - a[:, 1]
        k = np.clip((w0 * d[:, 0] + w1 * d[:, 1]) / np.maximum((d ** 2).sum(1), 1e-12), 0, 1)
        D = (w0 - k * d[:, 0]) ** 2 + (w1 - k * d[:, 1]) ** 2
        e = D.argmin(-1)[..., None]
        inside = (h > z[0]) & (h < z[-1]) & (rho < np.interp(h, z, r))
        height = a[e[..., 0], 1] + np.take_along_axis(k, e, -1)[..., 0] * d[e[..., 0], 1]
        return np.sqrt(np.take_along_axis(D, e, -1)[..., 0]) * np.where(inside, -1, 1), height > z[-1] - .02 * np.ptp(z)

    def residual(s, v, keep, soft):
        r = [super().residual(v[:-s.tail], keep, soft)]
        for i, uv in s.rays:
            e = s.graze(v, i, uv) / s.scale
            r.append(np.sign(e) * soft * np.sqrt(2 * (np.sqrt(1 + (e / soft) ** 2) - 1)) * s.weight)
        R, z = s.body(v)
        dz = np.diff(z)
        r.append(np.diff(np.diff(R) / dz) * (dz[1:] * dz[:-1] / (dz[1:] + dz[:-1])) * 200 / s.span * .4)       # an even wall unless the photos say otherwise
        r.append([v[-s.tail] * 200 / s.span * s.hold, max(0, R[0] - R[1]) * 200 / s.span * 3])        # no paper-thin flange at the very bottom
        if not s.closed:        # nothing is measured at the very top: carry the wall on
            r.append([(R[-1] - R[-2] - (R[-2] - R[-4]) / (z[-2] - z[-4]) * dz[-1]) * 200 / s.span * 3])
        return np.concatenate(r)

    def pattern(s, v):
        """structure known from the click problem, plus the rows of the wall"""
        s.rays, keep = s.rays, np.ones(len(s.uv), bool)
        full = s.rays
        s.rays = []
        super().pattern(v)
        S0 = s.S
        s.rays = full
        head, n, K = len(S0) - s.K - (not s.closed), sum(len(uv) for _, uv in full), s.tail
        S = np.zeros((len(S0) + n, len(v)), bool)
        S[:head] = S0[:head]
        S[head + n:] = S0[head:]
        k = head
        for i, uv in full:
            S[k:k + len(uv), 7 * i:7 * i + 7] = S[k:k + len(uv), -K:] = True
            k += len(uv)
        s.S, s.groups, busy = S, [], []
        for j in np.argsort(-S.sum(0)):
            for g, u in zip(s.groups, busy):
                if not (u & S[:, j]).any():
                    g.append(j)
                    u |= S[:, j]
                    break
            else:
                s.groups.append([j])
                busy.append(S[:, j].copy())


def first_guess(cams, lines, z):
    """radius per height from the closest approach of each ray to the axis; the narrower side wins, so a handle does not count"""
    got = []
    for n, uv in lines.items():
        if abs(cams[n].R[2, 2]) > .6:
            continue
        o, d = cams[n].ray(uv)
        t = -(o[:, :2] * d[:, :2]).sum(1) / (d[:, :2] ** 2).sum(1)
        q = o + t[:, None] * d
        rho, side = np.hypot(q[:, 0], q[:, 1]), np.sign(d[:, 0] * q[:, 1] - d[:, 1] * q[:, 0])
        half = np.ptp(z) / 30
        row = []
        for h in z:
            m = np.abs(q[:, 2] - h) < half
            a = [np.median(rho[m & (side == k)]) for k in (-1, 1) if (m & (side == k)).any()]
            row.append(min(a) if len(a) == 2 else np.nan)
        got.append(row)
    if not got or np.isnan(got).all():
        sys.exit("No photo shows both sides of the wall between these heights from a low angle. Check --bottom and --top (mm above z = 0) and the cameras.")
    with np.errstate(all="ignore"):
        import warnings
        warnings.simplefilter("ignore", RuntimeWarning)
        r = np.nanmedian(np.array(got), 0)
    ok = np.isfinite(r)
    return np.interp(z, z[ok], r[ok])


def place(cams, lines, lo, hi, count):
    """heights of the knots: fixed ones, then one at a time where straight stretches between them miss the wall most"""
    h = np.linspace(lo, hi, 181)
    r = np.convolve(np.pad(first_guess(cams, lines, h), 2, "edge"), np.ones(5) / 5, "valid")
    k = list(np.round(np.array(ENDS) * 180).astype(int)) if count >= len(ENDS) else list(np.linspace(0, 180, count).astype(int))
    z = [lo + (hi - lo) * e for e in ENDS] if count >= len(ENDS) else list(h[k])
    while len(z) < count:
        miss = np.abs(r - np.interp(h, np.sort(z), np.interp(np.sort(z), h, r)))
        miss[np.abs(h[:, None] - np.array(z)).min(1) < .015 * (hi - lo)] = 0
        if miss.max() <= 0:
            break
        z.append(h[miss.argmax()])
    z = np.sort(z)
    return z, np.interp(z, h, r)



def shape_line(cam, r, z, size):
    """outline of the solid as the camera sees it: union of the hulls of neighboring circles"""
    m = np.zeros((int(size[1]), int(size[0])), np.uint8)
    zz = np.linspace(z[0], z[-1], 90)
    rr = np.interp(zz, z, r)
    P = [cam.proj(RING * a + [0, 0, h]) for a, h in zip(rr, zz)]
    for a, b in zip(P, P[1:]):
        cv2.fillConvexPoly(m, cv2.convexHull(np.vstack([a, b]).astype(np.float32)).round().astype(np.int32), 1)
    return cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)[0]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--bottom", type=float, required=True)
    p.add_argument("--top", type=float, required=True)
    p.add_argument("--photos", default="")
    p.add_argument("--exclude", nargs="*", default=[])
    p.add_argument("--knots", type=int, default=20)
    p.add_argument("--closed-top", action="store_true")
    p.add_argument("--hold-bottom", action="store_true")
    p.add_argument("--keep-cameras", action="store_true")
    p.add_argument("--landmarks", default="landmarks.json")
    a = p.parse_args()
    if a.top <= a.bottom or a.knots < 4:
        sys.exit("--top must be above --bottom, and --knots at least 4")
    root = load_project()["root"]
    L = json.loads((root / a.landmarks).read_text(encoding="utf-8-sig"))
    D = json.loads((root / "cameras.json").read_text(encoding="utf-8"))
    if not L.get("circles") or not D.get("circles"):
        sys.exit("Needs at least one circle in landmarks.json (it puts the axis on x = y = 0), then run solve_cameras.py again.")
    cams, pts = load(root / "cameras.json")
    if set(cams) != set(L["photos"]) or set(D["points"]) != {k for k, v in L.get("points", {}).items() if v}:
        sys.exit("landmarks.json has changed since cameras.json was made, run solve_cameras.py first.")
    use = a.photos.split(",") if a.photos else list(cams)
    if set(use) - set(cams):
        sys.exit(f"Unknown photos: {', '.join(sorted(set(use) - set(cams)))}")
    ims = {n: on_white(imread(root / cams[n].file, cv2.IMREAD_UNCHANGED)) for n in use}
    lines, skipped = {}, []
    for n in use:
        o = outline(ims[n], max(1, round(max(ims[n].shape) / 300)))
        if o is None or len(o) < 20:
            skipped.append(n)
            continue
        for e in a.exclude:
            q, b = e.split(":", 1)
            if q not in cams:
                sys.exit(f"--exclude names an unknown photo: {q}")
            if q == n:
                x0, y0, x1, y1 = box(b)
                o = o[~((o[:, 0] > x0) & (o[:, 0] < x1) & (o[:, 1] > y0) & (o[:, 1] < y1))]
        lines[n] = o
    if not lines:
        sys.exit("No photo has an even background, the outline cannot be read. Shape the wall by hand and check it with compare.py.")
    z, r = place(cams, lines, a.bottom, a.top, a.knots)
    s = Body(L, {n: cams[n].size for n in cams}, z, a.closed_top, a.hold_bottom)
    v = s.load(cams, pts, D["circles"], r)
    start = v.copy()

    def choose(v, limit, most=110):
        rays, total = [], 0
        for n, uv in lines.items():
            i = s.ph.index(n)
            px, e = s.graze(v, i, uv, True)
            ok = (np.abs(px) < limit * s.scale) & (~e | s.closed)
            if ok.sum() >= 5:
                uv = uv[ok]
                uv = uv[np.linspace(0, len(uv) - 1, min(len(uv), most)).astype(int)]
                rays.append((i, uv))
                total += len(uv)
        if not total:
            sys.exit("No outline lies near the wall. Check --bottom, --top and the cameras.")
        s.rays, s.weight = rays, min(1.0, np.sqrt(400 / total))         # many outline points must not drown the clicks
    keep = np.ones(len(s.uv), bool)
    fixed = slice(0, len(v) - s.tail)
    for limit, soft, free in ((40, 10, False), (25, 4, True), (15, 2, True), (10, 1, True)):
        choose(v, limit)
        s.pattern(v)
        if free and not a.keep_cameras:
            v = least_squares(s.residual, v, s.jac, args=(keep, soft), x_scale="jac", max_nfev=15, ftol=1e-4, xtol=1e-6).x
        else:
            f = lambda q: s.residual(np.r_[v[fixed], q], keep, soft)
            v = np.r_[v[fixed], least_squares(f, v[-s.tail:], x_scale="jac", max_nfev=25, ftol=1e-5).x]
    choose(v, 6, 10 ** 6)
    if not a.keep_cameras:
        v = np.r_[s.face_front(v[:-s.tail], np.array([cams[n].R for n in s.ph])), v[-s.tail:]]
    (r, z), nums, rows = s.body(v), [], []
    c, X, Q = s.split(v[:-s.tail])
    for i, n in enumerate(s.ph):
        q = D["cameras"][n]
        q.update(R=Ro.from_rotvec(c[i, :3]).as_matrix().tolist(), t=[float(c[i, 3]), float(c[i, 4]), q["t"][2] if s.orth[i] else float(np.exp(c[i, 5]))], f=float(np.exp(c[i, 6])))
    for g, q in zip(s.circ, Q):
        D["circles"][g["name"]].update(diameter=float(2 * np.exp(q[0])), z=float(q[1]), round=float(np.exp(q[2])) if g.get("round") else 0.0)
    D["points"] = {n: X[i].tolist() for i, n in enumerate(s.nm)}
    if not a.keep_cameras:
        (root / "cameras.json").write_text(json.dumps(D, indent=1), encoding="utf-8")
    (root / "profile.json").write_text(json.dumps(dict(profile=np.round(np.c_[r, z], 3).tolist())), encoding="utf-8")
    from camera_math import Cam
    used = {i: uv for i, uv in s.rays}
    before, after = s.errors(start[:-s.tail]), s.errors(v[:-s.tail])
    print(f"{'photo':14s} {'used':>5s} {'median':>6s} {'95%':>6s}   clicks before / after, focal length")
    for n in lines:
        i = s.ph.index(n)
        im = ims[n].copy()
        for x, y in lines[n]:
            cv2.circle(im, (int(x), int(y)), 2, (170, 170, 170), -1)
        m = s.ci == i
        cl = f"{np.median(before[m]):.1f} / {np.median(after[m]):.1f}" if m.any() else "- / -"
        if i in used:
            e = np.abs(s.graze(v, i, used[i]))
            for x, y in used[i]:
                cv2.circle(im, (int(x), int(y)), 2, (220, 120, 0), -1)
            nums.append(np.median(e))
            print(f"{n:14s} {len(e):5d} {np.median(e):6.2f} {np.percentile(e, 95):6.2f}   {cl}, {np.exp(c[i, 6]) * 36 / s.size[i].max():.0f} mm")
        else:
            print(f"{n:14s} {0:5d}      -      -   {cl}")
        cv2.drawContours(im, shape_line(Cam(D["cameras"][n]), r, z, s.size[i]), -1, (0, 0, 255), 1)
        h = 640
        im = cv2.resize(im, (round(im.shape[1] * h / im.shape[0]), h), interpolation=cv2.INTER_AREA)
        cv2.putText(im, n, (8, 22), 0, .6, (0, 0, 0), 1, cv2.LINE_AA)
        rows.append(im)
    w = max(q.shape[1] for q in rows)
    rows = [cv2.copyMakeBorder(q, 0, 0, 0, w - q.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255)) for q in rows]
    rows += [np.full_like(rows[0], 255)] * (-len(rows) % 3)
    imwrite(root / "out" / "profile.jpg", np.vstack([np.hstack(rows[k:k + 3]) for k in range(0, len(rows), 3)]))
    print("radius, z:", "  ".join(f"{q:.1f},{h:.1f}" for q, h in zip(r, z)))
    for n in skipped:
        print(f"WARNING: photo {n} has no even background, not used")
    if len(after) and np.median(after) > 1.5 * np.median(before) + .5 * s.scale:
        print("WARNING: the clicks fit worse than before: something else than the wall is being followed, look at out/profile.jpg and use --exclude or other heights")
    if abs(z[0] - a.bottom) > .01 * (a.top - a.bottom):
        print(f"WARNING: the photos put the bottom at z = {z[0]:.1f}, not {a.bottom:g}. Check the given height and diameter; the model may simply follow the photos")
    if len(used) < 2:
        print("WARNING: only one photo shows this wall, a dent or an oval shape would go unnoticed")
    result(f"profile.json with {len(z)} radii from {sum(len(q) for q in used.values())} outline points in {len(used)} photos, error median {np.median(nums):.2f} px; cameras {'kept' if a.keep_cameras else 'updated'}. Now open out/profile.jpg and look.")


if __name__ == "__main__":
    main()
