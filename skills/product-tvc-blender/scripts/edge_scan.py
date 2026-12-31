# SPDX-License-Identifier: GPL-3.0-or-later
"""Measures inner edges: how far an opening, seam, label border or cap line of the model sits from the same edge in the photo, with direction.
python edge_scan.py front [--traces edges.json] [--tag _z0] [--box x0,y0,x1,y1]

compare.py only measures the outer edge. Here you name the inner ones: 4-8 short scans across every edge that matters. edges.json:
  {"front": [ {"name": "opening_left", "xy": [812, 640], "across": [1, 0], "kind": "rise"}, ... ]}
  xy: a point on the edge, in photo pixels. across: the direction of the scan, across the edge. kind, along that direction: rise = dark to light,
  fall = light to dark, ridge = a thin light line. "model": "fall" when the edge runs the other way in our render, because the light differs.
Scans with the same name are averaged; use one name per edge. It uses out/match/<photo><tag>.png, as compare.py does.
Prints the signed distance to move the model by, writes out/edges-<photo>.jpg. Not for reflections in metal or glass: they follow the light, not the shape."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from tvc_common import box, imread, load_project, on_white, result, write_small  # noqa: E402

REACH, STEP = 12, .25
T = np.arange(-REACH, REACH + STEP / 2, STEP)


def profile(g, xy, d):
    p = np.asarray(xy, np.float32)[None] + T[:, None].astype(np.float32) * d.astype(np.float32)
    v = cv2.remap(g, p[:, :1], p[:, 1:], cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE).ravel()
    return cv2.GaussianBlur(v.reshape(1, -1), (0, 0), 3).ravel()


def find(v, kind):
    """where along the scan the edge lies, in pixels; None when it is unclear"""
    if np.ptp(v) < 4:
        return None
    if kind == "ridge":
        w = np.maximum(v - (v.min() + .48 * np.ptp(v)), 0)
        return None if w[:4].any() and w[-4:].any() else float((w * T).sum() / w.sum())
    g = np.gradient(v, STEP) * (1 if kind == "rise" else -1)
    i = int(g.argmax())
    if g[i] <= 0 or i < 4 or i > len(g) - 5:
        return None
    rest = g.copy()
    rest[max(i - 10, 0):i + 11] = 0                 # a second edge as strong as the first: which one is meant?
    peaks = rest[1:-1][(rest[1:-1] > rest[:-2]) & (rest[1:-1] >= rest[2:])]
    if len(peaks) and peaks.max() > .6 * g[i]:
        return None
    a, b, c = g[i - 1:i + 2]
    return float(T[i] + STEP * (.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c else 0))


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("photo")
    p.add_argument("--traces", default="edges.json")
    p.add_argument("--tag", default="")
    p.add_argument("--box", help="when the render was made with match_render.py --box")
    a = p.parse_args()
    root = load_project()["root"]
    J = json.loads((root / a.traces).read_text(encoding="utf-8-sig"))
    if a.photo not in J:
        sys.exit(f"{a.traces} has no scans for {a.photo}, only for {', '.join(J)}")
    C = json.loads((root / "cameras.json").read_text(encoding="utf-8"))["cameras"][a.photo]
    photo = on_white(imread(root / C["file"], cv2.IMREAD_UNCHANGED))
    f = root / "out" / "match" / f"{a.photo}{a.tag}.png"
    if not f.exists():
        sys.exit(f"{f.name} is missing: run_blender.py match_render.py -- --photo {a.photo}" + (f" --tag {a.tag}" if a.tag else ""))
    H, W = photo.shape[:2]
    x0, y0, x1, y1 = box(a.box) if a.box else (0, 0, W, H)
    r = on_white(imread(f, cv2.IMREAD_UNCHANGED))
    if abs(r.shape[1] / r.shape[0] / ((x1 - x0) / (y1 - y0)) - 1) > .02:
        sys.exit(f"{f.name} does not have the shape of this crop. Render again with the same --box")
    r = cv2.resize(r, (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA if r.shape[1] > x1 - x0 else cv2.INTER_CUBIC)
    A, B = (cv2.cvtColor(q, cv2.COLOR_BGR2GRAY).astype(np.float32) for q in (photo, r))
    draw, found = photo.copy(), {}
    for t in J[a.photo]:
        d = np.asarray(t["across"], float)
        d /= np.linalg.norm(d)
        xy = np.asarray(t["xy"], float)
        if not (x0 <= xy[0] < x1 and y0 <= xy[1] < y1):
            continue
        kind = t.get("kind", "rise")
        s, m = find(profile(A, xy, d), kind), find(profile(B, xy - (x0, y0), d), t.get("model", kind))
        found.setdefault(t["name"], []).append((None if s is None or m is None else m - s, d))
        for v, c in ((s, (0, 160, 0)), (m, (0, 0, 255))):
            if v is not None:
                q = xy + d * v
                n = np.array([-d[1], d[0]]) * 7
                cv2.line(draw, tuple(np.round((q - n) * 8).astype(int).tolist()), tuple(np.round((q + n) * 8).astype(int).tolist()), c, 2, cv2.LINE_AA, 3)
    if not found:
        sys.exit("No scan lies inside this crop")
    bad = 0
    for n, V in found.items():
        ok = np.array([v for v, _ in V if v is not None])
        if not len(ok):
            print(f"{n}: UNCLEAR on all {len(V)} scans: move them, or name the kind of edge in our render with \"model\"")
            bad += 1
            continue
        d = V[0][1]
        way = ("right" if d[0] > 0 else "left") if abs(d[0]) >= abs(d[1]) else ("down" if d[1] > 0 else "up")
        other = dict(right="left", left="right", up="down", down="up")
        m = float(np.median(ok))
        print(f"{n}: model {abs(m):.1f} px too far {way if m > 0 else other[way]} (95%: {np.percentile(np.abs(ok), 95):.1f}), {len(ok)} scans, {len(V) - len(ok)} unclear")
    out = root / "out" / f"edges-{a.photo}{a.tag}.jpg"
    write_small(out, draw[y0:y1, x0:x1], 400)
    result(f"{len(found)} edges measured on {a.photo}, {bad} not measurable, drawn in out/{out.name}: green photo, red model", ok=bad < len(found))


if __name__ == "__main__":
    main()
