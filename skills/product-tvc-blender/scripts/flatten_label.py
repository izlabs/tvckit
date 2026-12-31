# SPDX-License-Identifier: GPL-3.0-or-later
"""Take the printing off the photos: flattens a label or a printed panel, merges several photos, removes the light, and cuts clean ink edges.
Three ways to say where the print is:
  --box front                    a side of the box fitted by fit_box.py (front, back, left, right, top)
  --round -60,60,12,88           round product solved by solve_cameras.py: from azimuth -60 to 60 (0 = front), between the heights 12 and 88 mm;
                                 radius from profile.json (fit_profile.py) or --radius 32.5
  --quad "x,y x,y x,y x,y" --mm 60x90 --photo photos/a.jpg     any flat panel without a solved camera: corners TL TR BR BL and its real size
python flatten_label.py front --box front [--photos poster,angled] [--inks "black:#1c1a19,red:#de111c"] [--paper "#f6f4ef"] [--px-per-mm 40]
    --hide poster:0,5,14,50      a sticker, a hand or a glare in one photo: do not use that photo there (mm in the flat picture from its top left corner)
    --keep 6,14,68,106           only this window holds printing, the rest is bare paper; repeat either option for more windows

A dark or colored board: read its color from the photo and give it with --paper from the first run on, the script cannot tell it from the light.
First run it without --inks and open out/label/<name>.jpg: every photo flattened, then merged. Pick the ink colors there, run again with --inks.
Writes tex/<name>_print.png   printing as a picture, lit evenly (labels with photos or gradients: use this one)
       tex/<name>_ink.png     with --inks: one ink per channel (R, G, B = first, second, third ink), edges clean at any distance (letters, logos, flat colors)
       tex/<name>.json        size in mm, colors, and where the picture sits: scene_kit.printed() reads it

The picture is flat and true to scale: a tapered panel is a trapezoid in it, a round label is unrolled at its mean radius.
Small letters stay soft when the photo has fewer than about 5 pixels per letter stroke, and viewers see it at once. No filter brings them back:
draw_letters.py draws them again and fits them over the lifted ink. Never let an image generator write them."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from camera_math import load  # noqa: E402
from tvc_common import eight_bit, imread, imwrite, load_project, result, write_small  # noqa: E402

LUM = np.array([.114, .587, .299], np.float32)        # B, G, R


def color(text):
    h = text.strip().lstrip("#")
    if len(h) != 6:
        sys.exit(f"Colors are written like #de111c, got {text}")
    return np.array([int(h[i:i + 2], 16) for i in (4, 2, 0)], np.float32) / 255


def box_side(b, side):
    """(width at the top, width at the base, length along the panel, function(u, v) -> 3D) of one side; u from its middle to the right, v down from its top, mm"""
    H, turn = b["height"], dict(front=0, right=1, back=2, left=3)
    if side == "top":
        w, d = b["width_top"], b["depth_top"]
        return w, w, d, lambda u, v: np.stack([u, d / 2 - v, np.full_like(u, H)], -1)
    if side not in turn:
        sys.exit("--box takes front, back, left, right or top")
    k = turn[side]
    wt, wb, dt, db = (b[q] for q in (("width_top", "width_base", "depth_top", "depth_base") if k % 2 == 0 else ("depth_top", "depth_base", "width_top", "width_base")))
    L = float(np.hypot(H, (dt - db) / 2))
    c, s = [(1, 0), (0, 1), (-1, 0), (0, -1)][k]

    def at(u, v):
        t = v / L
        out = (dt + (db - dt) * t) / 2           # distance from the axis
        return np.stack([c * u + s * out, s * u - c * out, H * (1 - t)], -1)
    return wt, wb, L, at


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("name")
    p.add_argument("--box")
    p.add_argument("--round", dest="around")
    p.add_argument("--radius", type=float)
    p.add_argument("--quad")
    p.add_argument("--mm")
    p.add_argument("--photo")
    p.add_argument("--photos")
    p.add_argument("--hide", action="append", default=[])
    p.add_argument("--keep", action="append", default=[])
    p.add_argument("--inks")
    p.add_argument("--paper")
    p.add_argument("--px-per-mm", type=float, default=40)
    p.add_argument("--level", type=float, default=.5, help="how dense an ink pixel must be to count, .3-.7; lower keeps thin lines")
    a = p.parse_args(sys.argv[1:] if "--round" not in sys.argv else [q if q != "--round" else "--round=" + sys.argv[i + 1] for i, q in enumerate(sys.argv[1:], 1) if sys.argv[i - 1] != "--round"])
    if sum(bool(q) for q in (a.box, a.around, a.quad)) != 1:
        sys.exit("Say where the print is with exactly one of --box, --round, --quad")
    root = load_project()["root"]
    cams = {} if a.quad else load(root / "cameras.json")[0]

    # ---- the flat picture and the 3D place of each of its pixels
    meta = dict(name=a.name)
    if a.box:
        b = json.loads((root / "box.json").read_text(encoding="utf-8"))
        wt, wb, L, at = box_side(b, a.box)
        meta |= dict(kind="box", side=a.box, width_top=wt, width_base=wb)
        W = max(wt, wb)
    elif a.around:
        try:
            a0, a1, z0, z1 = (float(q) for q in a.around.split(","))
        except ValueError:
            sys.exit("--round takes azimuth from, azimuth to, lowest z, highest z: -60,60,12,88")
        if a.radius:
            R = lambda z: np.full_like(z, a.radius)                               # noqa: E731
        else:
            q = np.array(json.loads((root / "profile.json").read_text(encoding="utf-8"))["profile"])
            q = q[np.argsort(q[:, 1])]
            R = lambda z: np.interp(z, q[:, 1], q[:, 0])                          # noqa: E731
        zz = np.linspace(z1, z0, 400)
        rm = float(R(zz).mean())
        way = np.r_[0, np.cumsum(np.hypot(np.diff(zz), np.diff(R(zz))))]
        W, L = np.radians(a1 - a0) * rm, float(way[-1])

        def at(u, v):
            t, z = np.radians((a0 + a1) / 2) + u / rm, np.interp(v, way, zz)
            r = R(z)
            return np.stack([r * np.sin(t), -r * np.cos(t), z], -1)
        wt = wb = W
        meta |= dict(kind="round", azimuth=[a0, a1], z=[z0, z1], mean_radius=rm)
    else:
        if not (a.mm and a.photo):
            sys.exit("--quad also needs --mm WIDTHxHEIGHT and --photo")
        W, L = (float(q) for q in a.mm.lower().split("x"))
        wt = wb = W
        c = np.float32([[float(v) for v in q.split(",")] for q in a.quad.split()])
        if c.shape != (4, 2):
            sys.exit("--quad takes four corners: top left, top right, bottom right, bottom left")
        M = cv2.getPerspectiveTransform(np.float32([[-W / 2, 0], [W / 2, 0], [W / 2, L], [-W / 2, L]]), c)
        meta |= dict(kind="flat")
    ppm = min(a.px_per_mm, 8000 / max(W, L), (15e6 / (W * L)) ** .5)              # more than 15 million pixels need more than 5 GB of memory
    if ppm < a.px_per_mm:
        print(f"a panel of {W:.0f} x {L:.0f} mm is written with {ppm:.0f} pixels per mm instead of {a.px_per_mm:.0f}")
    w, h = round(W * ppm), round(L * ppm)
    u, v = np.meshgrid((np.arange(w, dtype=np.float64) + .5) / ppm - W / 2, (np.arange(h, dtype=np.float64) + .5) / ppm)
    inside = np.abs(u) <= (wt + (wb - wt) * v / L) / 2 + .5 / ppm

    # ---- every photo flattened, with how squarely and how finely it sees each spot
    names = [a.photo] if a.quad else a.photos.split(",") if a.photos else list(cams)
    flat, weight, sharp, hidden = [], [], [], []
    for q in a.hide:
        who, _, where = q.rpartition(":")
        hit = [n for n in names if who in (n, Path(n).name, Path(n).stem) or a.quad and not who]
        if not hit:
            sys.exit(f"--hide {q}: no photo is called '{who}'. Photos: {', '.join(names)}")
        hidden += [(n, [float(c) for c in where.split(",")]) for n in hit]
    for n in names:
        if not a.quad and n not in cams:
            sys.exit(f"No solved camera for photo {n}. Available: {', '.join(cams)}")
        im = eight_bit(imread(root / (n if a.quad else cams[n].file), cv2.IMREAD_UNCHANGED)).astype(np.float32) / 255
        if a.quad:
            uv = cv2.perspectiveTransform(np.stack([u, v], -1).reshape(-1, 1, 2), M.astype(np.float64)).reshape(h, w, 2)
            face = np.ones((h, w))
        else:
            X = at(u, v)
            uv = cams[n].proj(X)
            o, d = cams[n].ray(uv)
            N = np.cross(np.gradient(X, axis=1), -np.gradient(X, axis=0))
            face = -(N * d).sum(-1) / (np.linalg.norm(N, axis=-1) * np.linalg.norm(d, axis=-1) + 1e-12)
            face = -face if (a.around or a.box) and np.median((N * X * [1, 1, 0]).sum(-1)) < 0 and a.box != "top" else face
        for who, (x0, y0, x1, y1) in hidden:
            if who == n:
                face = np.where((u + W / 2 >= x0) & (u + W / 2 <= x1) & (v >= y0) & (v <= y1), 0, face)
        seen = inside & (face > .2) & (uv[..., 0] > 1) & (uv[..., 1] > 1) & (uv[..., 0] < im.shape[1] - 2) & (uv[..., 1] < im.shape[0] - 2)
        if seen.mean() < .05:
            print(f"{n}: does not show this side, left out")
            continue
        res = np.sqrt(np.abs(np.linalg.det(np.stack([np.gradient(uv, axis=1), np.gradient(uv, axis=0)], -1)))) * ppm        # photo pixels per mm
        flat.append(cv2.remap(im, uv[..., 0].astype(np.float32), uv[..., 1].astype(np.float32), cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE).clip(0, 1))
        weight.append(np.where(seen, (np.clip(face, 0, 1) * res) ** 2, 0).astype(np.float32))
        sharp.append(float(np.median(res[seen])))
        print(f"{n}: {sharp[-1]:.1f} photo pixels per mm, sees {seen.sum() / inside.sum():.0%} of the panel")
    if not flat:
        sys.exit("None of the photos shows this side")
    order = np.argsort([-float(q.sum()) for q in weight])
    flat, weight, sharp = [flat[i] for i in order], [weight[i] for i in order], [sharp[i] for i in order]

    # ---- even light: the paper around the print should be equally bright everywhere
    mm = lambda x: max(x * ppm, .3)                                              # noqa: E731
    if a.paper:
        paper = color(a.paper)
    else:
        q = flat[0][weight[0] > 0]
        k = q @ LUM
        paper = np.median(q[k >= np.percentile(k, 60)], 0)
        if paper.max() > .6:
            paper = paper / float(paper.max()) * .95
        else:
            print(f"WARNING: this looks like a dark or colored board (#{''.join('%02x' % int(c * 255) for c in paper[::-1])} in the photo). Read its color from the photo and give it with --paper, or light ink on it is lost")
    even = []
    s = min(1.0, 400 / max(w, h))
    small = lambda q: cv2.resize(q.astype(np.float32), None, fx=s, fy=s, interpolation=cv2.INTER_AREA)        # noqa: E731
    for x, g in zip(flat, weight):
        near = (((x / (x @ LUM + 1e-3)[..., None]) - paper / float(paper @ LUM)) ** 2).sum(-1) < .15         # only bare paper speaks for the light: it has the
        k = x @ (paper / float(paper @ paper))                                                             # paper's hue and about its brightness
        bare = near & (g > 0)
        about = bare & (np.abs(k - 1) < .6)
        typ = float(np.median(k[about]) if a.paper and about.any() else np.percentile(k[bare], 80) if bare.any() else 1.0)
        # paper grows from places as bright as the typical paper across soft changes of brightness, so the shaded side of a round label belongs to it
        # and a large black or grey panel, which begins at a sharp edge, does not
        cell, e = small(np.where(bare & (k < 1.5 * typ), k, 0)), np.ones((3, 3), np.uint8)
        d = max(int(1.5 * ppm * s), 1) | 1
        top = cv2.blur(cv2.dilate(cell, np.ones((d, d), np.uint8)), (3, 3))                         # closes thin lettering
        hi, lo = cv2.dilate(top, e), cv2.erode(top, e)
        n, part = cv2.connectedComponents(((hi - lo < .1 * hi + .004) & (lo > .02)).astype(np.uint8), connectivity=4)
        paperlike = np.isin(part, [i for i in np.unique(part[cell > .6 * typ]) if i])
        near_it = cv2.dilate(paperlike.astype(np.uint8), np.ones((d + 4, d + 4), np.uint8)).astype(np.float32)
        d = max(int(12 * ppm * s), 3) | 1
        beside = cv2.blur(cv2.dilate(top * paperlike, np.ones((d, d), np.uint8)), (d, d)) / np.maximum(cv2.blur(cv2.dilate(paperlike.astype(np.float32), np.ones((d, d), np.uint8)), (d, d)), 1e-3)
        up = lambda q: cv2.resize(q, (w, h), interpolation=cv2.INTER_LINEAR)                         # noqa: E731
        bare &= (up(near_it) > .5) & (k > .7 * up(beside)) & (k < 1.5 * typ)
        r = max(6 * ppm * s, 2)
        lit, there = small(k * bare), small(bare)
        light, got = np.full(lit.shape, typ, np.float32), np.zeros(lit.shape, bool)
        for m in (1, 2, 4, 8, 16):                      # the paper close by speaks first, paper farther away only where there is none
            c = cv2.GaussianBlur(there, (0, 0), r * m)
            fill = ~got & (c > .05)
            light[fill], got = (cv2.GaussianBlur(lit, (0, 0), r * m) / np.maximum(c, 1e-6))[fill], got | fill
            if m == 2:
                far = float((~got & (small(g > 0) > .5)).mean())
        if far > .25:
            print(f"note: {far:.0%} of the panel has no bare paper within about 20 mm. The light there is guessed from farther away: compare the colors with the photo")
        light = cv2.resize(cv2.GaussianBlur(light, (0, 0), r), (w, h), interpolation=cv2.INTER_CUBIC)
        even.append(np.clip(x / np.maximum(light, .05)[..., None], 0, 1.2))

    # ---- paper is never perfectly flat: shift the other photos until their print lies on the best one, then average
    total, merged = weight[0][..., None] + 1e-6, even[0] * (weight[0][..., None] + 1e-6)
    for x, g, sh in zip(even[1:], weight[1:], sharp[1:]):
        z = min(1.0, 900 / max(w, h))
        S = lambda q: (np.clip(cv2.GaussianBlur(cv2.resize(q @ LUM, None, fx=z, fy=z, interpolation=cv2.INTER_AREA), (0, 0), 2), 0, 1) * 255).astype(np.uint8)      # noqa: E731
        F = cv2.calcOpticalFlowFarneback(S(even[0]), S(x), None, .5, 6, 61, 8, 7, 1.5, cv2.OPTFLOW_FARNEBACK_GAUSSIAN)
        both = cv2.resize(((g > 0) & (weight[0] > 0)).astype(np.float32), (F.shape[1], F.shape[0]), interpolation=cv2.INTER_AREA)
        F = cv2.GaussianBlur(F * both[..., None], (0, 0), 22) / np.maximum(cv2.GaussianBlur(both, (0, 0), 22), .02)[..., None]
        F = cv2.resize(F, (w, h)) / z
        jj, ii = np.mgrid[:h, :w].astype(np.float32)
        m = lambda q: cv2.remap(q, ii + F[..., 0], jj + F[..., 1], cv2.INTER_LINEAR)                                                                        # noqa: E731
        shift = np.hypot(F[..., 0], F[..., 1])[(g > 0) & (weight[0] > 0)]
        x, g = m(x), m(g)[..., None] * min(1.0, (sh / sharp[0]) ** 2)
        diff = np.abs((x - even[0]) @ LUM)
        far = float(np.percentile(shift, 95)) / ppm if len(shift) else 0
        print(f"second photo laid over the first: moved by up to {far:.2f} mm" + ("; that is a lot, check it in the picture" if far > 1.5 else ""))
        g = g * np.where(weight[0] > 0, np.clip(1.4 - 3 * cv2.GaussianBlur(diff.astype(np.float32), (0, 0), mm(.5)), 0, 1), 1)[..., None]      # a hand or a sticker over the print in one photo only
        merged += x * g
        total += g
    for who, (x0, y0, x1, y1) in hidden:
        if (inside & (total[..., 0] < 1e-5) & (u + W / 2 >= x0) & (u + W / 2 <= x1) & (v >= y0) & (v <= y1)).any():
            print(f"WARNING: no other photo shows the area hidden in {who} ({x0:g},{y0:g},{x1:g},{y1:g}): what you wanted to hide is still in the print")
    merged = np.clip(merged / total, 0, 1)
    merged[~inside] = paper
    if a.keep:
        window = np.zeros((h, w), np.float32)
        for q in a.keep:
            x0, y0, x1, y1 = (round(float(c) * ppm) for c in q.split(","))
            window[max(y0, 0):y1, max(x0, 0):x1] = 1
        merged = paper + (merged - paper) * cv2.GaussianBlur(window, (0, 0), mm(.3))[..., None]
    scale = 1 / sharp[0]                                                          # mm covered by one photo pixel
    fine = cv2.GaussianBlur(merged, (0, 0), mm(.45 * scale))
    fine = np.clip(fine + .9 * (fine - cv2.GaussianBlur(merged, (0, 0), mm(1.3 * scale))), 0, 1)
    imwrite(root / "tex" / f"{a.name}_print.png", (fine * 255 + .5).astype(np.uint8))
    tiles = [*even[:3], fine]
    meta |= dict(size_mm=[round(W, 3), round(L, 3)], width_top=round(wt, 3), width_base=round(wb, 3), paper="#%02x%02x%02x" % tuple(int(q * 255 + .5) for q in paper[::-1]), print=f"tex/{a.name}_print.png")

    # ---- inks: which one from the smoothed color, where its edge runs from the brightness (JPEG smears color but keeps brightness sharp)
    if a.inks:
        inks = [q.split(":") for q in a.inks.split(",")]
        if any(len(q) != 2 for q in inks) or len(inks) > 3:
            sys.exit('--inks takes one to three colors: "black:#1c1a19,red:#de111c"')
        C = np.array([color(q[1]) for q in inks])
        K = np.stack([LUM * 2.2, [.5, -.33, -.17], [-.08, -.42, .5]]).astype(np.float32)         # brightness counts more than the two color differences
        soft = cv2.GaussianBlur(merged, (0, 0), mm(.8 * scale))
        D, miss = [], []
        for c in C:
            e = K @ (paper - c)
            d = ((paper - soft) @ K.T @ e) / (e @ e)
            miss.append(cv2.GaussianBlur((((paper - soft) @ K.T - np.clip(d, 0, 1.1)[..., None] * e) ** 2).sum(-1).astype(np.float32), (0, 0), mm(2.2 * scale)))
            dl = float((paper - c) @ LUM)
            crisp = ((paper - fine) @ LUM) / dl if abs(dl) > .18 else ((paper - fine) @ K.T @ e) / (e @ e)
            D.append(np.clip(crisp, 0, 1).astype(np.float32))
        own = np.argmin(miss, 0)
        out, step = np.zeros((h, w, 3), np.float32), max(.10, min(.3, 2.0 / max(ppm * scale, 1e-3)))
        for i, d in enumerate(D):
            keep = cv2.GaussianBlur((own == i).astype(np.float32), (0, 0), mm(.3 * scale)) if len(D) > 1 else 1.0
            t = np.clip((cv2.GaussianBlur(d * keep, (0, 0), mm(.30 * scale)) - a.level) / step + .5, 0, 1)
            t = t * t * (3 - 2 * t) * inside
            n, lab, st, _ = cv2.connectedComponentsWithStats((t > .5).astype(np.uint8))
            small = np.r_[False, st[1:, 4] < (1.6 * scale * ppm) ** 2]                    # specks smaller than about 1.6 photo pixels are noise
            t[cv2.dilate(small[lab].astype(np.uint8), np.ones((5, 5), np.uint8)) > 0] = 0
            out[..., i] = t
            if not .0005 < t[inside].mean() < .6:
                print(f"WARNING: {inks[i][0]} covers {t[inside].mean():.1%} of the panel. Is the paper color right? Give it with --paper, read from the photo")
            print(f"{inks[i][0]}: covers {t[inside].mean():.1%} of the panel in {n - 1 - int(small.sum())} pieces, {int(small.sum())} specks dropped")
        imwrite(root / "tex" / f"{a.name}_ink.png", (out[..., ::-1] * 255 + .5).astype(np.uint8))
        drawn = np.broadcast_to(paper, (h, w, 3)).copy()
        for i in range(len(D)):
            drawn = drawn * (1 - out[..., i:i + 1]) + C[i] * out[..., i:i + 1]
        tiles.append(drawn)
        meta |= dict(inks=[[n, "#" + c.strip().lstrip("#")] for n, c in inks], ink=f"tex/{a.name}_ink.png")
    (root / "tex" / f"{a.name}.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    z = 900 / h if h > w else 620 / w
    T = [np.pad(cv2.resize((np.clip(q, 0, 1) * 255).astype(np.uint8), None, fx=z, fy=z, interpolation=cv2.INTER_AREA), ((0, 0), (0, 6), (0, 0)), constant_values=255) for q in tiles]
    write_small(root / "out" / "label" / f"{a.name}.jpg", np.hstack(T), 380)
    result(f"{a.name}: {W:.1f} x {L:.1f} mm, {w} x {h} px from {len(flat)} photo{'s' * (len(flat) > 1)}. Open out/label/{a.name}.jpg: flattened photos, merged print" + (", clean inks. Compare every letter with the photo" if a.inks else ""))


if __name__ == "__main__":
    main()
