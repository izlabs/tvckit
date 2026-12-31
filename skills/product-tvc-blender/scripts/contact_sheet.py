# SPDX-License-Identifier: GPL-3.0-or-later
"""Put many images on one labeled sheet, small enough to open anywhere.
python contact_sheet.py out/preview/*.png --out out/sheet.jpg [--cols 6] [--width 320] [--every 12] [--crop 400,900,800,1300] [--max-kb 240]

--crop cuts the same box (x0,y0,x1,y1 in pixels of the originals) out of every image first. Works on 16-bit renders."""
import argparse
import glob
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from tvc_common import box, eight_bit, imread, result, write_small  # noqa: E402


def tile(im, label, width):
    im = cv2.resize(im, (width, max(round(width * im.shape[0] / im.shape[1]), 1)), interpolation=cv2.INTER_AREA if im.shape[1] > width else cv2.INTER_CUBIC)
    bar = np.full((18, width, 3), 255, np.uint8)
    cv2.putText(bar, label, (3, 13), 0, .42, (0, 0, 0), 1, cv2.LINE_AA)
    return np.vstack([bar, im])


def sheet(tiles, cols):
    h = max(t.shape[0] for t in tiles)
    T = [cv2.copyMakeBorder(t, 0, h - t.shape[0], 0, 4, cv2.BORDER_CONSTANT, value=(255, 255, 255)) for t in tiles]
    c = min(cols, len(T))
    T += [np.full_like(T[0], 255)] * (-len(T) % c)
    return np.vstack([np.hstack(T[i:i + c]) for i in range(0, len(T), c)])


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("images", nargs="+")
    p.add_argument("--out", required=True)
    p.add_argument("--cols", type=int, default=6)
    p.add_argument("--width", type=int, default=320)
    p.add_argument("--every", type=int, default=1)
    p.add_argument("--crop")
    p.add_argument("--max-kb", type=int, default=240)
    a = p.parse_args()
    F = [f for x in a.images for f in (sorted(glob.glob(x)) if any(c in x for c in "*?") else [x])][::a.every]
    if not F:
        sys.exit("No images match")
    T = []
    for f in F:
        im = eight_bit(imread(f, cv2.IMREAD_UNCHANGED))
        if a.crop:
            x0, y0, x1, y1 = box(a.crop)
            if x1 > im.shape[1] or y1 > im.shape[0]:
                sys.exit(f"--crop reaches outside {f}, which is {im.shape[1]}x{im.shape[0]}")
            im = im[y0:y1, x0:x1]
        T.append(tile(im, Path(f).stem, a.width))
    w, h, kb = write_small(a.out, sheet(T, a.cols), a.max_kb)
    result(f"{len(F)} images in {a.out}, {w}x{h}, {kb} KB")


if __name__ == "__main__":
    main()
