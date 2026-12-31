# SPDX-License-Identifier: GPL-3.0-or-later
"""Puts the real photo beside our model in the same crop, plus the photo with our model's lines drawn over it, and measures the outer edge.
python compare.py front back                                     whole photos
python compare.py front:_z0:400,300,700,520 [--height 620]       a crop, saved to out/compare.jpg unless --out says otherwise

Each item is photo, photo:tag:box or photo:box. It uses out/match/<photo><tag>.png, rendered before by match_render.py with that very --box and --tag:
    python run_blender.py --warm match_render.py -- --photo front --box 400,300,700,520 --tag _z0 --zoom 3
Give crops a tag, otherwise they overwrite the whole view of that photo.
--hide "300,900,800,1000;120,40,200,90"     areas of the photo (its own pixels) in which the edge is not measured: a cast shadow, a cable, a hand. In quotes,
otherwise the shell cuts at the semicolon
Column 1 real photo, column 2 our model, column 3 real photo + our lines (red: outer edge, green: inner edges).
The number covers the outer edge only, and only on an even background. A small number is not likeness: check inner edges, holes and steps in column 3."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from scipy.ndimage import distance_transform_edt  # noqa: E402
from tvc_common import box, imread, imwrite, load_project, on_white, result  # noqa: E402


def photo_mask(im):
    """separate the product from an even background; None when the background is uneven"""
    b = np.concatenate([im[:3].reshape(-1, 3), im[-3:].reshape(-1, 3), im[:, :3].reshape(-1, 3), im[:, -3:].reshape(-1, 3)]).astype(float)
    bg = np.median(b, 0)
    if (np.abs(b - bg).max(1) > 14).mean() > .25:
        return None
    m = (np.abs(cv2.GaussianBlur(im, (0, 0), .8).astype(float) - bg).max(2) > 12).astype(np.uint8)
    n, lab, st, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return None
    m = np.isin(lab, 1 + np.flatnonzero(st[1:, 4] > .02 * st[1:, 4].max())).astype(np.uint8)
    # white product areas can melt into the background: fill small holes, keep large ones, they may be real
    n, lab, st, _ = cv2.connectedComponentsWithStats(1 - m)
    small = 1 + np.flatnonzero(st[1:, 4] < .002 * m.size)
    m[np.isin(lab, small)] = 1
    return m


def edge(m):
    return cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)) > 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("items", nargs="+")
    p.add_argument("--height", type=int, default=620)
    p.add_argument("--out", default="out/compare.jpg")
    p.add_argument("--hide", default="", help='"x0,y0,x1,y1;..." areas that are not measured, in quotes. With several photos: "front=x0,y0,x1,y1;back=..."')
    a = p.parse_args()
    root = load_project()["root"]
    C = json.loads((root / "cameras.json").read_text(encoding="utf-8"))["cameras"]
    rows, nums = [], []
    for it in a.items:
        n, tag, b = (it.split(":") + ["", ""])[:3]
        if tag.count(",") == 3 and not b:
            tag, b = "", tag
        if n not in C:
            sys.exit(f"No solved camera for photo {n}")
        full = on_white(imread(root / C[n]["file"], cv2.IMREAD_UNCHANGED))
        H, W = full.shape[:2]
        x0, y0, x1, y1 = box(b) if b else (0, 0, W, H)
        f = root / "out" / "match" / f"{n}{tag}.png"
        if not f.exists():
            sys.exit(f"{f} is missing. Render it first: python run_blender.py --warm match_render.py -- --photo {n}" + (f" --box {b}" if b else "") + (f" --tag {tag}" if tag else ""))
        r = imread(f, cv2.IMREAD_UNCHANGED)
        want = (x1 - x0) / (y1 - y0)
        if abs(r.shape[1] / r.shape[0] / want - 1) > .02:
            sys.exit(f"{f.name} is {r.shape[1]}x{r.shape[0]}, the crop is {x1 - x0}x{y1 - y0}. Render again with the same --box.")
        h = a.height
        w = round(h * want)
        ph = cv2.resize(full[y0:y1, x0:x1], (w, h), interpolation=cv2.INTER_CUBIC if h > y1 - y0 else cv2.INTER_AREA)
        rr = cv2.resize(r, (w, h), interpolation=cv2.INTER_AREA if r.shape[0] > h else cv2.INTER_CUBIC)
        rgb, al = on_white(rr), rr[..., 3] > 127
        ov = ph.copy()
        g = cv2.GaussianBlur(cv2.cvtColor(rgb, cv2.COLOR_BGR2GRAY), (0, 0), 1.2)
        rim = cv2.dilate(edge(al).astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
        ov[(cv2.Canny(g, 25, 60) > 0) & ~rim & al] = (60, 200, 0)
        ov[edge(al)] = (0, 0, 255)
        txt = n
        pm = photo_mask(full)
        if pm is not None and al.any():
            # compare in pixels of the original photo, ignoring the crop border
            q = cv2.resize(rr[..., 3], (x1 - x0, y1 - y0), interpolation=cv2.INTER_AREA) > 127
            ea, eb = edge(pm[y0:y1, x0:x1]), edge(q)
            for e in (ea, eb):
                e[:2], e[-2:], e[:, :2], e[:, -2:] = 0, 0, 0, 0
                for q in filter(None, a.hide.split(";")):
                    which, _, q = q.rpartition("=")
                    if which in ("", n):
                        u0, v0, u1, v1 = box(q)
                        e[max(v0 - y0, 0):max(v1 - y0, 0), max(u0 - x0, 0):max(u1 - x0, 0)] = 0
            if ea.any() and eb.any():
                d = np.r_[distance_transform_edt(~ea)[eb], distance_transform_edt(~eb)[ea]]
                txt = f"{n}: outer edge median {np.median(d):.1f}, 95% {np.percentile(d, 95):.1f} px"
                nums.append(f"{n} median {np.median(d):.1f}, 95% {np.percentile(d, 95):.1f}")
            else:
                nums.append(f"{n} crop contains no outer edge")
        else:
            nums.append(f"{n} uneven photo background, edge not measurable")
        gap = np.full((h, 6, 3), 255, np.uint8)
        row = np.hstack([ph, gap, rgb, gap, ov])
        bar = np.full((24, row.shape[1], 3), 255, np.uint8)
        cv2.putText(bar, f"{txt}  |  real photo - model - model lines over the photo", (4, 17), 0, .48, (0, 0, 0), 1, cv2.LINE_AA)
        rows.append(np.vstack([bar, row]))
    w = max(r.shape[1] for r in rows)
    imwrite(root / a.out, np.vstack([cv2.copyMakeBorder(r, 0, 8, 0, w - r.shape[1], cv2.BORDER_CONSTANT, value=(255, 255, 255)) for r in rows]))
    result(f"{len(rows)} pairs in {a.out}. Outer edge error (px of the photo): {'; '.join(nums)}. Now open the image and look.")


if __name__ == "__main__":
    main()
