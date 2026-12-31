# SPDX-License-Identifier: GPL-3.0-or-later
"""Cartons, tubs and boxes: size, taper and camera from the corners you click in one or more photos.
python fit_box.py [box_clicks.json]        writes cameras.json and box.json (mm), draws out/box.jpg

box_clicks.json:
{ "known": {"height": 120},                      at least one real dimension, mm: height, width_top, width_base, depth_top or depth_base
  "photos": { "angled": {"file": "photos/angled.jpg", "az": -30, "el": 18,        angles by eye, 20 degrees off is fine; az 0 = front, 90 = from the right;
                          "roll": 0, "focal_mm": 85,                              el > 0 looks down. If unsure of az leave it out: several are tried
                          "points": {"FTL": [588, 555], "FTR": [811, 580], "BTR": [884, 537], "FBL": [627, 930], "FBR": [792, 950], "BBR": [847, 898]}} } }

Corners are named front/back, top/bottom, left/right: FTL = front top left, BBR = back bottom right. FTM = the middle of the front's upper edge, when it
dips or bulges out. Click at least 6 corners in one photo or 4 in each of several; one photo must show a second side, or the depth is only a guess.
Click where the straight edges would meet, not on the rounding or on a bent flap. Read the coordinates with crop_grid.py.

Axes: x right, y into the picture, z up, base at z = 0, axis of the box at x = y = 0. A box that is not tapered comes out with equal numbers at top and base.
Results: box.json {"width_top", "width_base", "depth_top", "depth_base", "height", "dip", "bulge"} for the part file and for flatten_label.py --box front."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from scipy.optimize import least_squares  # noqa: E402
from scipy.spatial.transform import Rotation as Ro  # noqa: E402
from camera_math import look  # noqa: E402
from tvc_common import eight_bit, imread, load_project, result, write_small  # noqa: E402

DIMS = ("width_top", "width_base", "depth_top", "depth_base", "height", "dip", "bulge")


def corners(b):
    """{name: (x, y, z)} of a box given as a dict with DIMS"""
    out = {}
    for i, y in (("F", -1), ("B", 1)):
        for j, x in (("L", -1), ("R", 1)):
            out[f"{i}T{j}"] = (x * b["width_top"] / 2, y * b["depth_top"] / 2, b["height"])
            out[f"{i}B{j}"] = (x * b["width_base"] / 2, y * b["depth_base"] / 2, 0.0)
    k = b["dip"] / b["height"]
    out["FTM"] = (0.0, -(b["depth_top"] * (1 - k) + b["depth_base"] * k) / 2 - b["bulge"], b["height"] - b["dip"])
    return {n: np.array(v) for n, v in out.items()}


def project(cam, X, size):
    q = cam[0] @ X + cam[1]
    return cam[2] * q[:2] / q[2] + np.array(size) / 2


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("clicks", nargs="?", default="box_clicks.json")
    a = p.parse_args()
    root = load_project()["root"]
    L = json.loads((root / a.clicks).read_text(encoding="utf-8-sig"))
    known = {k: float(v) for k, v in L.get("known", {}).items()}
    if set(known) - set(DIMS) or not set(known) & set(DIMS[:5]):
        sys.exit(f'"known" needs at least one real dimension in mm: {", ".join(DIMS[:5])}')
    P = L["photos"]
    names, seen = list(P), set()
    for n in names:
        q = P[n]
        im = imread(root / q["file"])
        q["size"] = [im.shape[1], im.shape[0]]
        bad = set(q["points"]) - set(corners(dict.fromkeys(DIMS, 1.0)))
        need = 6 if len(names) == 1 else 4
        if bad or len(set(q["points"]) - {"FTM"}) < need:
            sys.exit(f"{n}: " + (f"unknown corner names {', '.join(sorted(bad))}" if bad else f"click at least {need} corners" + (" when there is only one photo: with fewer, size and tilt cannot be told apart" if need == 6 else "")))
        seen |= {k for k in q["points"]}
    free = [d for d in DIMS if d not in known and (d not in ("dip", "bulge") or "FTM" in seen)]
    rows = sum(2 * len(q["points"]) for q in P.values())
    if rows < 6 * len(names) + len(free) - 2:
        sys.exit(f"{rows // 2} clicks cannot settle {len(free)} dimensions and {len(names)} cameras: click more corners, or measure more")

    def unpack(x):
        b = dict(dip=0.0, bulge=0.0) | known
        for d, v in zip(free, x):
            b[d] = v * 100
        cams = []
        for i, n in enumerate(names):
            q, w = P[n], x[len(free) + 7 * i:]
            R = Ro.from_rotvec(w[:3]).as_matrix() @ look(q["az"], q.get("el", 5), q.get("roll", 0))
            cams.append((R, w[4:7] * 100, q.get("focal_mm", 85) / 36 * max(q["size"]) * np.exp(w[3])))
        return b, cams

    def errors(b, cams):
        C = corners(b)
        return {(n, k): project(c, C[k], P[n]["size"]) - uv for n, c in zip(names, cams) for k, uv in P[n]["points"].items()}

    def res(x):
        b, cams = unpack(x)
        # held loosely: focal length as guessed, depth tapering like the width, bulge near zero. They only decide what the clicks leave open
        soft = [x[len(free) + 7 * i + 3] / .25 for i in range(len(names))]
        soft += [(b["depth_base"] / b["depth_top"] - b["width_base"] / b["width_top"]) / .04, b["bulge"] / 4, (b["depth_top"] / b["width_top"] - .8) / 1.0]
        return np.r_[np.concatenate(list(errors(b, cams).values())), soft]

    def start(az):
        s = known.get("height") or 1.4 * next(iter(known.values()))
        g = dict(width_top=.6 * s, width_base=.55 * s, depth_top=.5 * s, depth_base=.45 * s, height=s, dip=.05 * s, bulge=0.0)
        x = [g[d] / 100 for d in free]
        for n in names:
            q = P[n]
            q["az"] = az[n]
            uv = np.array(list(q["points"].values()), float)
            f = q.get("focal_mm", 85) / 36 * max(q["size"])
            C = np.array([corners(g | known)[k] for k in q["points"]]) @ look(q["az"], q.get("el", 5), q.get("roll", 0)).T
            z = f * np.ptp(C[:, :2], 0).max() / np.ptp(uv, 0).max()
            u = (uv.mean(0) - np.array(q["size"]) / 2) * z / f
            x += [0, 0, 0, 0, *(np.array([u[0] - C[:, 0].mean(), u[1] - C[:, 1].mean(), z]) / 100)]
        return np.array(x)
    given = {n: P[n].get("az") for n in names}
    tries = [{n: given[n] if given[n] is not None else v for n in names} for v in ((-55, -35, -15, 15, 35, 55) if None in given.values() else (0,))]
    if None not in given.values():
        tries += [{n: v + d for n, v in given.items()} for d in (-12, 12)]
    best = None
    for az in tries:
        try:
            s = least_squares(res, start(az), loss="soft_l1", f_scale=2, x_scale="jac", max_nfev=4000)
        except ValueError:
            continue
        b, cams = unpack(s.x)
        if min(b[d] for d in DIMS[:5]) > 0 and all(t[2] > 0 for _, t, _ in cams) and (best is None or s.cost < best[0]):
            best = (s.cost, s.x, dict(az))
    if best is None:
        sys.exit("No box fits these clicks: check the corner names (left and right as seen from the front) and the angles")
    for n in names:
        P[n]["az"] = best[2][n]
    b, cams = unpack(best[1])
    E = errors(b, cams)
    worst = sorted(E, key=lambda k: -np.linalg.norm(E[k]))
    C = corners(b)
    cj = {n: dict(file=P[n]["file"], R=R.tolist(), t=t.tolist(), f=float(f), center=[P[n]["size"][0] / 2, P[n]["size"][1] / 2], size=P[n]["size"], model="persp") for n, (R, t, f) in zip(names, cams)}
    (root / "cameras.json").write_text(json.dumps(dict(cameras=cj, points={k: v.tolist() for k, v in C.items() if k in seen or k != "FTM"}), indent=1), encoding="utf-8")
    (root / "box.json").write_text(json.dumps({k: round(float(b[k]), 3) for k in DIMS}, indent=1), encoding="utf-8")

    import cv2
    tiles = []
    for n, (R, t, f) in zip(names, cams):
        im = eight_bit(imread(root / P[n]["file"], cv2.IMREAD_UNCHANGED)).copy()
        w = max(round(max(im.shape) / 500), 1)
        uv = {k: tuple(int(round(v)) for v in project((R, t, f), C[k], P[n]["size"])) for k in C}
        for i in ("FTL FTR", "FTR BTR", "BTR BTL", "BTL FTL", "FBL FBR", "FBR BBR", "BBR BBL", "BBL FBL", "FTL FBL", "FTR FBR", "BTR BBR", "BTL BBL"):
            cv2.line(im, *(uv[k] for k in i.split()), (0, 0, 255), w, cv2.LINE_AA)
        for k, q in P[n]["points"].items():
            cv2.circle(im, tuple(int(round(v)) for v in q), 4 * w, (255, 160, 0), w, cv2.LINE_AA)
        s = 900 / im.shape[0]
        tiles.append(cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA))
        c = -R.T @ t
        print(f"{n}: camera az {np.degrees(np.arctan2(c[0], -c[1])):.1f}, el {np.degrees(np.arctan2(c[2] - b['height'] / 2, np.hypot(c[0], c[1]))):.1f}, focal {f * 36 / max(P[n]['size']):.0f} mm")
    write_small(root / "out" / "box.jpg", np.hstack(tiles))
    print("worst clicks: " + ", ".join(f"{n} {k} {np.linalg.norm(E[n, k]):.1f} px" for n, k in worst[:5]))
    seen = [{k for k in P[n]["points"] if k != "FTM"} for n in names]
    both = lambda i: any(len({k[i] for k in q}) > 1 for q in seen)          # noqa: E731  one photo must show both ends: a front and a back photo together say nothing about the depth
    open_ = [d for i, dims in ((0, ("depth_top", "depth_base")), (2, ("width_top", "width_base"))) if not both(i) for d in dims]
    open_ += [] if both(1) else ["height", *(("width_base", "depth_base") if all(k[1] == "T" for q in seen for k in q) else ("width_top", "depth_top"))]
    open_ = [d for d in dict.fromkeys(open_) if d not in known]
    if open_:
        print(f"WARNING: no single photo shows corners on both ends of these, they are a guess: {', '.join(open_)}. Measure them, or click a photo from another side")
    rms = float(np.sqrt(np.mean([e @ e for e in E.values()])))
    result(f"box {b['width_top']:.1f} x {b['depth_top']:.1f} mm at the top, {b['width_base']:.1f} x {b['depth_base']:.1f} at the base, {b['height']:.1f} high, clicks off by {rms:.1f} px on average. Open out/box.jpg: the red edges must lie on the box")


if __name__ == "__main__":
    main()
