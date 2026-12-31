# SPDX-License-Identifier: GPL-3.0-or-later
"""Compares a finished frame with the maker's own picture by numbers: how light the ground, the shadow and the product are in the same places of both, how
high the lamp stands, and how large it is (which decides how soft a shadow's edge gets). "It looks like the brand's picture" is a feeling; this is what to change.
python brand_match.py brand.json            writes out/brand-match.jpg with every place that was measured. Look at it before using a number

brand.json, pixels of each picture (crop_grid.py reads them off); film frames after finish.py (out/still-graded/0030.png), not the raw render:
{ "brand": { "file": "photos/brand-top.png",
             "tones": { "ground": [200, 1700], "shadow, middle": [560, 1000], "metal": [[960, 800], [1000, 1010]] },     the same names in both pictures
             "scale": [713, 1000, 1284, 1000, 43.0],              two points on the ground with a known distance between them, mm
             "height": 16.0,                                      how high the edge that throws the shadow stands above the ground, mm
             "reach": [713, 716, 435, 641],                       from the foot of a corner to where the shadow of that same corner ends
             "edges": { "side": [[535, 760, 335, 760], ...] } },  lines at right angles to the shadow's edge, 5 or more, longer than its soft zone
  "film": { "file": "out/still-graded/0030.png", ... } }
Everything but "file" may be left out. Best on a picture taken from straight above; perspective is not taken into account.

Match the width of the lamp in degrees, not the softness in millimeters: the same lamp gives a wider edge when it stands lower. Blender wants radians:
light.angle = math.radians(5.1).
Tried on one film, where the truth was known (a lamp 5 degrees wide): it gave 5.1 and 5.4. No pass mark is known; the owner's eye decides."""
import argparse
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from scipy.ndimage import map_coordinates  # noqa: E402
from tvc_common import eight_bit, imread, imwrite, load_project, result  # noqa: E402


def across(g, line):
    """(width of the soft edge in pixels, where on the line it is steepest 0-1) of a line that crosses it. The levels are read close to both sides of the steepest
    place, because a shadow gets darker towards the thing that throws it; read at the ends of the line they make the edge far too wide"""
    x0, y0, x1, y1 = map(float, line)
    n = int(math.hypot(x1 - x0, y1 - y0))
    if n < 24:
        return None, .5
    t, side = np.linspace(0, 1, n), np.arange(-6, 7)
    X, Y = x0 + (x1 - x0) * t[None] - (y1 - y0) / n * side[:, None], y0 + (y1 - y0) * t[None] + (x1 - x0) / n * side[:, None]
    v = cv2.GaussianBlur(map_coordinates(g, [Y, X], order=1, mode="nearest").mean(0).astype(np.float32)[None], (0, 0), 1.0)[0]
    d = cv2.GaussianBlur(np.gradient(v)[None], (0, 0), max(n / 40, 1))[0]
    k = int(np.abs(d).argmax())
    r = min(k, n - k)
    if r < 12:
        return None, k / n
    w = None
    for _ in range(4):                          # the window shrinks until it is about three times the soft zone
        s = v[k - r:k + r]
        s = s if s[-1] > s[0] else s[::-1]
        q = max(r * 3 // 10, 2)
        lo, hi = float(s[:q].mean()), float(s[-q:].mean())
        if hi - lo < 4:
            return None, k / n
        u = np.maximum.accumulate((s - lo) / (hi - lo))
        x = np.arange(len(u))
        w = float(np.interp(.9, u, x) - np.interp(.1, u, x))
        if r <= 1.6 * w or r <= 12:
            break
        r = max(int(1.5 * w), 12)
    return w, k / n


def lamp(width, height, sun, p):
    """how wide the lamp is, in degrees, from the softness of an edge (mm). sun: its height in degrees. p: angle on the ground between the light and the line
    that crosses the edge. .687 of a round lamp's image lies between 10 and 90 percent of its area"""
    e, p = math.radians(sun), math.radians(p)
    return math.degrees(width / (.687 * height / math.sin(e) * math.hypot(math.cos(p) / math.sin(e), math.sin(p))))


def study(root, k, d):
    im = eight_bit(imread(root / d["file"], cv2.IMREAD_UNCHANGED))
    g, show, out = im.astype(np.float32).mean(2), im.copy(), dict(tones={}, lamp=[])
    r = max(min(g.shape) // 80, 4)
    for name, at in d.get("tones", {}).items():
        at = at if isinstance(at[0], (list, tuple)) else [at]
        at = [(round(x), round(y)) for x, y in at]
        for x, y in at:
            cv2.rectangle(show, (x - r, y - r), (x + r, y + r), (255, 60, 0), max(r // 6, 1))
        out["tones"][name] = float(np.mean([np.median(g[max(y - r, 0):y + r, max(x - r, 0):x + r]) for x, y in at]))
    mm = sun = None
    if "scale" in d:
        *q, far = d["scale"]
        x0, y0, x1, y1 = map(round, q)
        mm = far / math.hypot(x1 - x0, y1 - y0)
        cv2.line(show, (x0, y0), (x1, y1), (0, 160, 0), 2)
    if mm and "reach" in d and "height" in d:
        x0, y0, x1, y1 = map(round, d["reach"])
        sun = math.degrees(math.atan2(d["height"], math.hypot(x1 - x0, y1 - y0) * mm))
        cv2.arrowedLine(show, (x0, y0), (x1, y1), (0, 200, 220), 2)
        print(f"{k}: the light stands about {sun:.0f} degrees above the ground")
    for name, lines in d.get("edges", {}).items():
        W, at_ = [], []
        for q in lines:
            w, t = across(g, q)
            cv2.line(show, (round(q[0]), round(q[1])), (round(q[2]), round(q[3])), (0, 0, 230), 1)
            if w:
                W.append(w)
                at_.append((q[0] + (q[2] - q[0]) * t, q[1] + (q[3] - q[1]) * t))
                cv2.circle(show, (round(q[0] + (q[2] - q[0]) * t), round(q[1] + (q[3] - q[1]) * t)), r // 2, (0, 0, 230), 2)
        if not W:
            print(f"{k}: {name}: no edge found on these lines. They must cross it, and reach well past the soft zone on both sides")
            continue
        w, unit = float(np.median(W)), "px"
        text = f"{k}: {name}: soft edge " + " ".join(f"{x * (mm or 1):.1f}" for x in W) + (" mm" if mm else " px")
        if sun:
            q, a = lines[0], d["reach"]
            at = np.array(at_)
            if len(at) > 2 and np.ptp(at, axis=0).max() > 8:          # the edge runs through the steepest places; a line that slants across it makes the soft zone look wider
                e = np.linalg.svd(at - at.mean(0))[2][0]
                off = abs(math.degrees(math.asin(np.clip(abs(e @ (np.array(q[2:]) - q[:2])) / math.hypot(q[2] - q[0], q[3] - q[1]), 0, 1))))
                if off > 10:
                    text += f"\n  CHECK: these lines cross the edge {off:.0f} degrees off a right angle, which makes it look wider than it is. Turn them"
            turn = abs(math.degrees(math.atan2(q[3] - q[1], q[2] - q[0]) - math.atan2(a[3] - a[1], a[2] - a[0]))) % 180
            out["lamp"].append(lamp(w * mm, d["height"], sun, min(turn, 180 - turn)))
            text += f": a lamp {out['lamp'][-1]:.1f} degrees wide"
        print(text)
        if len(W) < 5:
            print(f"  CHECK: only {len(W)} lines. Five or more tell whether the number can be trusted")
        elif max(W) > 1.33 * min(W):
            print("  CHECK: the lines disagree by more than a third: something else lies on some of them (a second shadow, a reflection, print). Look at the picture before using this")
    return show, out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("places", nargs="?", default="brand.json")
    a = p.parse_args()
    root = load_project()["root"]
    D = json.loads((root / a.places).read_text(encoding="utf-8-sig"))
    got = {k: study(root, k, d) for k, d in D.items()}
    names = list(dict.fromkeys(n for _, o in got.values() for n in o["tones"]))
    if names:
        w = max(map(len, names)) + 2
        print(f"{'tones, 0-255':{w}}" + "".join(f"{k:>10}" for k in got) + ("    difference" if len(got) == 2 else ""))
        for n in names:
            v = [o["tones"].get(n) for _, o in got.values()]
            print(f"{n:{w}}" + "".join(f"{x:10.0f}" if x is not None else f"{'-':>10}" for x in v) + (f"{v[1] - v[0]:+14.0f}" if len(v) == 2 and None not in v else ""))
    h = 1000
    imwrite(root / "out" / "brand-match.jpg", np.hstack([cv2.resize(s, (round(s.shape[1] * h / s.shape[0]), h), interpolation=cv2.INTER_AREA) for s, _ in got.values()]), 88)
    lamps = "; ".join(f"{k}: lamp {np.mean(o['lamp']):.1f} degrees wide" for k, (_, o) in got.items() if o["lamp"])
    result(f"compared {len(got)} pictures in {len(names)} places{'; ' + lamps if lamps else ''}. out/brand-match.jpg shows where; open it")


if __name__ == "__main__":
    main()
