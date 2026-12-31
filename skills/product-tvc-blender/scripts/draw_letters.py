# SPDX-License-Identifier: GPL-3.0-or-later
"""Small lettering and logos lifted from a photo come out blurred and lumpy. This draws them again as clean shapes and lays them exactly over the lifted ink.
python draw_letters.py front        after flatten_label.py front ... --inks ...

letters.json, next to project.json. Places are mm in the flat picture, from its top left corner:
  {"front": [
    {"ink": "red", "into": [14, 30, 22, 78], "shapes": [ [[266, 8, 1], [252, 34], [250, 72], ...], ... ]},
    {"ink": "black", "into": [10, 90, 70, 96], "text": "Trà sen vàng", "font": "segoeuib.ttf", "tracking": 0, "turn": 0} ]}
into: a window around the word that holds nothing else in this ink. The word is fitted into it: moved, stretched, slanted.
shapes: closed outlines traced on the largest clear picture of the same logo, in that picture's pixels (enlarge it, read the points off).
  [x, y] is a smooth point, [x, y, 1] a sharp corner; an outline inside another is a hole. All letters of a word share the same coordinates.
text: only when the typeface really is the same or a very close one; turn: 90 when it reads upwards, -90 downwards.

Rewrites tex/<name>_ink.png (the lifted ink stays in tex/<name>_ink-lifted.png), prints how much differs from the photo, and draws
out/label/<name>-letters.jpg: photo, lifted ink, redrawn. Go through it letter by letter: a viewer reads the package before looking at anything else.
The client's own vector logo is better than all of this: ask for it first."""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from scipy.optimize import minimize  # noqa: E402
from tvc_common import eight_bit, imread, imwrite, load_project, result, write_small  # noqa: E402


def outline(points, n=14):
    """a closed curve through the points; [x, y, 1] stays a sharp corner"""
    P = [q[:2] for q in points for _ in range(1 + (len(q) > 2 and bool(q[2])))]
    P, out = np.array(P, float), []
    for i in range(len(P)):
        a, b, c, d = P[i - 1], P[i], P[(i + 1) % len(P)], P[(i + 2) % len(P)]
        if np.allclose(b, c):
            continue
        t = np.linspace(0, 1, n, endpoint=False)[:, None]
        a, d = (b if np.allclose(a, b) else a), (c if np.allclose(c, d) else d)
        out.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t ** 2 + (3 * b - a - 3 * c + d) * t ** 3))
    return np.concatenate(out)


def drawn(word, tall):
    """the word as a mask, cropped to its ink, about `tall` pixels on its longer side"""
    if "shapes" in word:
        C = [outline(s) for s in word["shapes"]]
        lo, hi = np.min([c.min(0) for c in C], 0), np.max([c.max(0) for c in C], 0)
        k = tall / (hi - lo).max()
        m = np.zeros(np.ceil((hi - lo) * k).astype(int)[::-1] + 1, np.uint8)
        cv2.fillPoly(m, [np.round((c - lo) * k * 16).astype(np.int32) for c in C], 255, cv2.LINE_AA, 4)
        return m.astype(np.float32) / 255
    from finish_kit import text_mask
    m = text_mask(word["text"], word["font"], 200, word.get("tracking", 0), short=1080)
    m = text_mask(word["text"], word["font"], 200 * tall / max(m.shape), word.get("tracking", 0), short=1080)
    return np.rot90(m, round(word.get("turn", 0) / 90)).copy()


def lay(m, quad, w, h):
    # pixel centers count as whole numbers, so a picture reaches from -.5 to size - .5
    M = cv2.getPerspectiveTransform(np.float32([[0, 0], [m.shape[1], 0], [m.shape[1], m.shape[0]], [0, m.shape[0]]]) - .5, np.float32(quad).reshape(4, 2))
    return cv2.warpPerspective(m, M, (w, h), flags=cv2.INTER_AREA)


def fit(m, T, soft):
    """the four corners that lay the mask m over the lifted ink T best, and the misfit (share of the ink) before and after"""
    h, w = T.shape
    y, x = np.nonzero(T > .5)
    if len(x) < 12:
        return None
    (x0, x1), (y0, y1) = np.percentile(x, (.3, 99.7)), np.percentile(y, (.3, 99.7))
    p0 = np.array([x0, y0, x1 + 1, y0, x1 + 1, y1 + 1, x0, y1 + 1], float) - .5
    p, span = p0, max(w, h) / 40
    small = cv2.resize(m, None, fx=(k := min(1, 1.5 * max(w, h) / max(m.shape))), fy=k, interpolation=cv2.INTER_AREA)
    for s, step in ((2 * soft, span), (soft, span / 4)):          # coarse, then fine
        G = cv2.GaussianBlur(T, (0, 0), s)
        cost = lambda d: float(((cv2.GaussianBlur(lay(small, p + d * step, w, h), (0, 0), s) - G) ** 2).mean())         # noqa: B023
        p = p + step * minimize(cost, np.zeros(8), method="Powell", options=dict(maxiter=12, xtol=.01, ftol=1e-6)).x
    off = lambda q: float(np.abs(lay(small, q, w, h) - T).sum() / T.sum())
    return p, off(p0), off(p)


def main():
    if len(sys.argv) != 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    name, root = sys.argv[1], load_project()["root"]
    f, tex = root / "letters.json", root / "tex"
    words = json.loads(f.read_text(encoding="utf-8-sig")).get(name) if f.exists() else None
    if not words:
        sys.exit(f"letters.json has nothing for {name}. How to write it is at the top of draw_letters.py")
    meta = json.loads((tex / f"{name}.json").read_text(encoding="utf-8"))
    if "inks" not in meta:
        sys.exit(f"tex/{name}.json has no inks: run flatten_label.py {name} ... --inks first")
    inks, now, kept = [q[0] for q in meta["inks"]], tex / f"{name}_ink.png", tex / f"{name}_ink-lifted.png"
    if not kept.exists() or meta.get("letters") is None:        # flatten_label.py writes the json anew, so this ink is fresh from the photo
        shutil.copy(now, kept)
    A = imread(kept).astype(np.float32)[..., ::-1] / 255
    photo, new = eight_bit(imread(tex / f"{name}_print.png")), A.copy()
    H, W = A.shape[:2]
    ppm, rows, poor = W / meta["size_mm"][0], [], 0
    for i, word in enumerate(words):
        what = word.get("text", f"shape {i + 1}")
        if word["ink"] not in inks:
            sys.exit(f"{what}: no ink called {word['ink']}, there is {', '.join(inks)}")
        c = inks.index(word["ink"])
        x0, y0, x1, y1 = (int(np.clip(round(v * ppm), 0, g)) for v, g in zip(word["into"], (W, H, W, H)))
        T = A[y0:y1, x0:x1, c]
        if min(T.shape) < 8:
            sys.exit(f"{what}: the window {word['into']} lies outside the picture of {meta['size_mm']} mm")
        z = min(1.0, 260 / max(T.shape))
        m = drawn(word, 2 * max(T.shape))
        got = fit(m, cv2.resize(T, None, fx=z, fy=z, interpolation=cv2.INTER_AREA), max(ppm * z * .12, .8))
        if got is None:
            sys.exit(f"{what}: no {word['ink']} ink in the window {word['into']}")
        q, before, after = got
        full = lay(m, (q + .5) / z - .5, x1 - x0, y1 - y0)
        new[y0:y1, x0:x1, c] = full
        poor += after > .25
        print(f"{what}: differs from the lifted ink by {before:.1%} of its area, after fitting {after:.1%}" + ("  too much: other letter shapes, or something else in the window" if after > .25 else ""))
        k = min(900 / (3 * (x1 - x0)), 420 / (y1 - y0))
        ink = lambda v: cv2.cvtColor((255 - 225 * np.clip(v, 0, 1)).astype(np.uint8), cv2.COLOR_GRAY2BGR)        # noqa: E731
        r = np.hstack([np.pad(cv2.resize(v, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC), ((4, 4), (4, 4), (0, 0)), constant_values=128) for v in (photo[y0:y1, x0:x1], ink(T), ink(full))])
        rows.append(r)
    wide = max(r.shape[1] for r in rows)
    write_small(root / "out" / "label" / f"{name}-letters.jpg", np.vstack([np.pad(r, ((0, 0), (0, wide - r.shape[1]), (0, 0)), constant_values=255) for r in rows]), 380)
    imwrite(now, (np.clip(new, 0, 1)[..., ::-1] * 255 + .5).astype(np.uint8))
    meta["letters"] = len(words)
    (tex / f"{name}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    result(f"{len(words)} words redrawn in tex/{name}_ink.png, {poor} do not match. Compare every letter in out/label/{name}-letters.jpg: photo, lifted, redrawn")


if __name__ == "__main__":
    main()
