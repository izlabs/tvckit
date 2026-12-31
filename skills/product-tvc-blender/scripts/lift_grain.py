# SPDX-License-Identifier: GPL-3.0-or-later
"""Lifts the surface grain (leather, fabric, stone, brushed metal, crust) off a product photo as a tile that repeats without a seam.
python lift_grain.py photos/side.jpg --box 820,410,1180,770 --name leather --mm 24 [--detail 2.5] [--size 1024]

--box: an evenly lit, flat, sharp piece of the material, no seam, no print, no strong highlight. --mm: how wide that piece is in reality.
The light is divided out (picture / its own blur), so only the grain is left, not the shading. Writes tex/<name>-grain.png (16 bit, .5 = level),
tex/<name>-grain.json with the size in mm, and out/<name>-grain.jpg: the tile repeated 3 x 3. A repeat you can see at a glance is no good.
Brightness is not height: in leather and knit the hollows are dark, which works; in printed or speckled material it does not.
In materials.py: scene_kit.lifted(material, "leather", depth_mm=.08) wires it in, seen from three sides, so it needs no uv."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from tvc_common import box, imread, imwrite, load_project, result, write_small  # noqa: E402


def level(g, cells):
    """divide out the light: what is left is the grain around 1"""
    return g / np.maximum(cv2.GaussianBlur(g, (0, 0), g.shape[1] / cells, borderType=cv2.BORDER_REFLECT_101), 1e-4)


def seamless(x, lap=.22):
    """blend each side into the opposite one; the overlap keeps the contrast of the middle"""
    for _ in range(2):
        n = int(x.shape[1] * lap)
        t = np.linspace(0, np.pi / 2, n, dtype=np.float32)
        m = x.mean()
        a = (x[:, :n] - m) * np.sin(t) + (x[:, -n:] - m) * np.cos(t) + m
        x = np.concatenate([a, x[:, n:-n]], 1).T
    return x


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("photo")
    p.add_argument("--box", required=True)
    p.add_argument("--name", required=True)
    p.add_argument("--mm", type=float, required=True)
    p.add_argument("--detail", type=float, default=6, help="how many times the light may vary across the piece; higher keeps only finer grain")
    p.add_argument("--size", type=int, default=1024)
    a = p.parse_args()
    root = load_project()["root"]
    im = imread(root / a.photo if (root / a.photo).exists() else a.photo)
    x0, y0, x1, y1 = box(a.box)
    if x1 > im.shape[1] or y1 > im.shape[0]:
        sys.exit(f"--box reaches outside the photo, which is {im.shape[1]}x{im.shape[0]}")
    s = min(x1 - x0, y1 - y0)
    g = im[y0:y0 + s, x0:x0 + s].astype(np.float32) / 255
    g = np.where(g <= .04045, g / 12.92, ((g + .055) / 1.055) ** 2.4) @ np.array([.0722, .7152, .2126], np.float32)
    if (g > .92).mean() > .01:
        print("CHECK: part of this piece is burnt out, there is no grain to read there")
    t = seamless(level(g, a.detail))
    mm = a.mm * t.shape[1] / (x1 - x0)
    lo, hi = np.percentile(t, (.5, 99.5))
    k = max(1 - lo, hi - 1, 1e-4)
    t = np.clip((t - 1) / (2 * k) + .5, 0, 1)
    if t.shape[0] < a.size:
        print(f"note: the piece is only {s} px wide, {(x1 - x0) / a.mm:.0f} px per mm. A close-up shows {a.size / mm:.0f} px per mm, so finer grain must be added in the material")
    big = cv2.resize(np.tile(t, (3, 3)), (3 * a.size, 3 * a.size), interpolation=cv2.INTER_CUBIC)[a.size:2 * a.size, a.size:2 * a.size]
    (root / "tex").mkdir(exist_ok=True)
    imwrite(root / "tex" / f"{a.name}-grain.png", (np.clip(big, 0, 1) * 65535 + .5).astype(np.uint16))
    (root / "tex" / f"{a.name}-grain.json").write_text(json.dumps(dict(image=f"tex/{a.name}-grain.png", mm=round(mm, 3), contrast=round(float(k), 4), photo=str(a.photo), box=[x0, y0, x0 + s, y0 + s]), indent=1), encoding="utf-8")
    write_small(root / "out" / f"{a.name}-grain.jpg", cv2.resize((np.tile(t, (3, 3)) * 255).astype(np.uint8), (900, 900), interpolation=cv2.INTER_AREA))
    result(f"tex/{a.name}-grain.png is {mm:.1f} mm wide and repeats; look at out/{a.name}-grain.jpg for a visible pattern")


if __name__ == "__main__":
    main()
