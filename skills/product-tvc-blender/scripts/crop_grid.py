# SPDX-License-Identifier: GPL-3.0-or-later
"""Cut a region out of a photo, enlarge it and draw a pixel-coordinate grid, for reading landmark positions.
python crop_grid.py photos/front.jpg 400,300,700,520 4 out/grid.jpg [--step 20]          1.5 and .5 work too; .jpg stays small enough to be opened"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
from tvc_common import box, imread, imwrite, on_white, result  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("photo")
p.add_argument("box", help="x0,y0,x1,y1 in pixels of the original photo")
p.add_argument("scale", type=float)
p.add_argument("out")
p.add_argument("--step", type=int, default=20)
a = p.parse_args()
im = on_white(imread(a.photo, cv2.IMREAD_UNCHANGED))
H, W = im.shape[:2]
x0, y0, x1, y1 = box(a.box)
x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
s = a.scale
v = cv2.resize(im[y0:y1, x0:x1], None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC if s > 1 else cv2.INTER_AREA)
for axis, lo, hi in ((0, x0, x1), (1, y0, y1)):
    for q in range((lo + a.step - 1) // a.step * a.step, hi, a.step):
        k = int((q - lo + .5) * s)      # the line goes through the center of pixel q
        big = q % (5 * a.step) == 0
        pt = ((k, 0), (k, v.shape[0])) if axis == 0 else ((0, k), (v.shape[1], k))
        cv2.line(v, *pt, (255, 120, 0) if big else (230, 200, 120), 1)
        cv2.putText(v, str(q), (k + 2, 11) if axis == 0 else (2, k - 2), 0, .4, (0, 0, 255), 1, cv2.LINE_AA)
imwrite(a.out, v)
result(f"{a.out}, photo {W}x{H}, region {x1 - x0}x{y1 - y0} enlarged {s:g}x, lines every {a.step} px")
