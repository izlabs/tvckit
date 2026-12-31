# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare brightness and color of our model with the real photo, region by region. Only once shape and camera match.
python measure_color.py front [--tag ""] [--regions regions.json]

regions.json: { "front": { "body": [[x0,y0,x1,y1], ...], "cap": [...] } }   3 to 5 small, matte, evenly lit regions per material
Polished metal and gems mirror the room, so read only their brightness steps, not region colors. NOT YET TRIED on a real product, no pass mark known."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from tvc_common import imread, load_project, on_white, result  # noqa: E402

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("photo")
p.add_argument("--tag", default="")
p.add_argument("--regions", default="regions.json")
a = p.parse_args()
root = load_project()["root"]
C = json.loads((root / "cameras.json").read_text(encoding="utf-8"))["cameras"]
ph = on_white(imread(root / C[a.photo]["file"], cv2.IMREAD_UNCHANGED))
r = imread(root / "out" / "match" / f"{a.photo}{a.tag}.png", cv2.IMREAD_UNCHANGED)
if abs(r.shape[1] / r.shape[0] / (ph.shape[1] / ph.shape[0]) - 1) > .02:
    sys.exit("Needs a render of the whole photo, not one made with --box")
r = cv2.resize(r, ph.shape[1::-1], interpolation=cv2.INTER_AREA)
m = cv2.erode((r[..., 3] > 250).astype(np.uint8), np.ones((5, 5))) > 0
if m.sum() < 500:
    sys.exit("The product area in our render is too small to measure")


def lab(im):
    return cv2.cvtColor(im.astype(np.float32) / 255, cv2.COLOR_BGR2LAB)


P, R = lab(ph), lab(r[..., :3])
q = (5, 25, 50, 75, 95)
u, v = np.percentile(P[m][:, 0], q), np.percentile(R[m][:, 0], q)
print("lightness L (0-100)  " + "  ".join(f"{k:>3d}%" for k in q))
print("real photo           " + "  ".join(f"{x:4.0f}" for x in u))
print("our model            " + "  ".join(f"{x:4.0f}" for x in v))
d = v - u
if np.ptp(d) < 6 and abs(d.mean()) > 3:
    print(f"Evenly off by about {d.mean():+.0f}: fix exposure first.")
elif abs(d[0]) > 6 or abs(d[-1]) > 6:
    print(f"Off at the ends ({d[0]:+.0f} in the darks, {d[-1]:+.0f} in the brights): light contrast or highlights.")
f, n = root / a.regions, 0
if f.exists():
    for name, bs in json.loads(f.read_text(encoding="utf-8-sig")).get(a.photo, {}).items():
        for x0, y0, x1, y1 in bs:
            if not (0 <= x0 < x1 <= ph.shape[1] and 0 <= y0 < y1 <= ph.shape[0]):
                sys.exit(f"{a.regions}: {name} [{x0}, {y0}, {x1}, {y1}] is not a box x0,y0,x1,y1 inside the photo, which is {ph.shape[1]}x{ph.shape[0]}")
        g = [(np.median(P[y0:y1, x0:x1].reshape(-1, 3), 0), np.median(R[y0:y1, x0:x1].reshape(-1, 3), 0)) for x0, y0, x1, y1 in bs]
        x, y = (np.median([k[i] for k in g], 0) for i in (0, 1))
        n += len(bs)
        print(f"{name:14s} real L{x[0]:4.0f} a{x[1]:+5.1f} b{x[2]:+5.1f}   ours L{y[0]:4.0f} a{y[1]:+5.1f} b{y[2]:+5.1f}   color off {np.hypot(*(y - x)[1:]):.1f}, lightness off {y[0] - x[0]:+.0f}")
if not n:
    print(f"NOT MEASURED, color: {a.regions} " + (f"has no regions for {a.photo}" if f.exists() else "does not exist") + ". Its format is at the top of measure_color.py")
print("Fix in this order: exposure, light color, material color, gloss. One thing per round.")
result(f"measured {int(m.sum())} pixels and {n} color regions of photo {a.photo}")
