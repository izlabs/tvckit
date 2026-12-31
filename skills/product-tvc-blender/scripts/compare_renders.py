# SPDX-License-Identifier: GPL-3.0-or-later
"""Did a change alter only what it was meant to alter, and is a faster setting really as good? Compares two renders, or two folders of frames.
python compare_renders.py old.png new.png [--same again.png] [--out out/difference.jpg]
python compare_renders.py out/versions/a out/still [--blind] [--name shoe]

Prints the mean difference, the 99% value and the worst 128 px square, and draws both next to a difference picture (8 times stronger).
--same: a second render of the old settings with another noise pattern. Its difference is plain noise; a change that is not larger means nothing.
--blind: also writes a sheet with the pairs in random order, sides named X and Y, and the key in a separate file, for an honest choice by eye.
Never compare the files themselves: Blender writes the date and the render time into every PNG."""
import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from contact_sheet import sheet, tile  # noqa: E402
from tvc_common import eight_bit, imread, result, write_small  # noqa: E402


def differ(a, b):
    """(mean, 99%, worst 128 px square's mean, its corner), in steps of 255"""
    d = np.abs(a.astype(np.float32) - b.astype(np.float32)).mean(-1)
    s = max(min(128, *d.shape), 1)
    q = cv2.boxFilter(d, -1, (s, s), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)[:d.shape[0] - s + 1, :d.shape[1] - s + 1]
    y, x = np.unravel_index(q.argmax(), q.shape)
    return float(d.mean()), float(np.percentile(d, 99)), float(q[y, x]), (int(x), int(y), s)


def same_picture(a, b):
    m, p, w, _ = differ(a, b)
    return m < 1 and p <= 4 and w < 3


def pairs(a, b):
    a, b = Path(a), Path(b)
    if a.is_dir():
        P = [(q, b / q.name) for q in sorted(a.glob("*.png")) if q.stem.isdigit() and (b / q.name).exists()]
        if not P:
            sys.exit(f"{a} and {b} have no frame in common")
        return P
    return [(a, b)]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("old")
    p.add_argument("new")
    p.add_argument("--same")
    p.add_argument("--out", default="out/difference.jpg")
    p.add_argument("--blind", action="store_true")
    p.add_argument("--name", default="blind")
    a = p.parse_args()
    P, rows, hit = pairs(a.old, a.new), [], 0
    noise = None
    if a.same:
        noise = differ(*(eight_bit(imread(q, cv2.IMREAD_UNCHANGED)) for q in (P[0][0], a.same)))
        print(f"noise alone: mean {noise[0]:.2f}, 99% {noise[1]:.1f}, worst square {noise[2]:.1f}")
    blind, key, rnd = [], {}, random.Random()
    for x, y in P:
        A, B = (eight_bit(imread(q, cv2.IMREAD_UNCHANGED)) for q in (x, y))
        if A.shape != B.shape:
            sys.exit(f"{x.name}: {A.shape[1]}x{A.shape[0]} against {B.shape[1]}x{B.shape[0]}")
        m, q, w, (u, v, s) = differ(A, B)
        real = (w > 1.5 * noise[2] or m > 1.5 * noise[0]) if noise else not same_picture(A, B)
        hit += real
        print(f"{x.stem}: mean {m:.2f}, 99% {q:.1f}, worst square {w:.1f} at x {u} y {v}: " + ("DIFFERENT" if real else "the same picture"))
        D = np.clip(np.abs(A.astype(int) - B) * 8, 0, 255).astype(np.uint8)
        if len(rows) < 24:
            rows += [tile(c, n, 420) for c, n in ((A, f"{x.stem} old"), (B, "new"), (D, "difference x8"))]
            rows += [tile(c[v:v + s, u:u + s], n, 236) for c, n in ((A, "old, worst square"), (B, "new"))]
        if a.blind:
            turn = rnd.random() < .5
            key[x.stem] = dict(X="new" if turn else "old", Y="old" if turn else "new")
            blind += [tile(c, f"{len(key)} {n}", 640) for c, n in (((B, "X"), (A, "Y")) if turn else ((A, "X"), (B, "Y")))]
    out = Path(a.out)
    write_small(out, sheet(rows, 5), 400)
    if a.blind:
        write_small(out.with_name(f"{a.name}-choose.jpg"), sheet(blind, 2), 800)
        out.with_name(f"{a.name}-key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
        print(f"{a.name}-choose.jpg: ask someone to pick X or Y for each pair before anyone opens {a.name}-key.json")
    result(f"{len(P)} pairs, {hit} really different, drawn in {out}")


if __name__ == "__main__":
    main()
