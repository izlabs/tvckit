# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-frame finishing in numpy: glow, vignette, grain, text, fades. Images are float RGB arrays, 0-1.
Use in the project's finish.py. Text, logos and brand colors go on here, AFTER the view transform, so their color codes stay exact.
Sizes are in pixels of a frame whose SHORT side is 1080, so 64 looks the same in a landscape and in a phone film."""
import os
import unicodedata
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont


def ease(x):
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def ramp(f, a, b):
    return float(ease((f - a) / (b - a)))


def rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], np.float32) / 255


def size_of(a):
    """how many of this frame's pixels one pixel of a 1080 short side is"""
    return min(a.shape[:2]) / 1080


def glow(a, threshold=.8, amount=.35, radius=14):
    """very light glow around the brightest areas"""
    k = size_of(a)
    return a + cv2.GaussianBlur(np.maximum(a - threshold, 0), (0, 0), radius * k) * amount


def thin_glow(a, threshold=.8, width=17, color=(1, .56, .07), amount=1.0, warm=False):
    """a glow round thin bright things only: lightning, sparks, fine glowing lines. A glow taken from everything bright floods a picture with large bright faces
    (gold, a white pack); here what is wider than `width` pixels does not count. color: of the light around them. warm: only from bright spots that lean to red"""
    k = size_of(a)
    hot = np.clip((np.minimum(a[..., 0], a[..., 1]) - threshold) / .15, 0, 1)
    if warm:
        hot = hot * np.clip((a[..., 0] - a[..., 2]) * 3 + .25, 0, 1)
    n = max(3, int(round(width * k)) | 1)
    thin = np.clip(hot - cv2.morphologyEx(hot, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (n, n))), 0, 1).astype(np.float32)
    ring = sum(cv2.GaussianBlur(thin, (0, 0), r * k) * w for r, w in ((3, .28), (10, .80), (30, 1.0), (85, .60)))
    return a + (ring * amount)[..., None] * np.array(color, np.float32)


def hold_colors(a, colors, amount=.6, reach=24, keep=()):
    """brings the picture's loud colors back to the brand's own hue. The view transform bends them: a bright red turns pink, gold in the shade turns olive.
    colors: the brand's color codes. Whatever lies within `reach` degrees of one of their hues is turned towards it and gets back the strength it lost in
    the lights; brightness stays. keep: color codes that must not be touched (skin, fruit), protected within the same reach. Look at the product's own
    printing before and after: a pack that was right already needs none of this."""
    def split(x):                                   # brightness, and how far the color is from grey, on two axes
        y = x @ np.array([.2126, .7152, .0722], np.float32)
        d = x - y[..., None]
        return y, d @ np.array([.7071, -.7071, 0], np.float32), d @ np.array([.4082, .4082, -.8165], np.float32)
    a = np.clip(a, 0, 1).astype(np.float32)
    y, u, v = split(a)
    hue, much = np.degrees(np.arctan2(v, u)), np.hypot(u, v)
    turn, wsum, free = np.zeros_like(y), np.zeros_like(y) + 1e-6, np.ones_like(y)
    near = lambda h: np.clip(1.5 - 1.5 * np.abs((hue - h + 180) % 360 - 180) / reach, 0, 1)          # noqa: E731
    want = []
    for c in colors:
        cy, cu, cv_ = (float(q) for q in split(rgb(c)))
        want.append((np.degrees(np.arctan2(cv_, cu)), np.hypot(cu, cv_) / max(cy, 1e-3)))
    for c in keep:
        _, cu, cv_ = (float(q) for q in split(rgb(c)))
        free *= 1 - near(np.degrees(np.arctan2(cv_, cu)))
    lift = np.zeros_like(y)
    for h, strong in want:
        w = near(h) * free
        turn += w * ((h - hue + 180) % 360 - 180)
        lift += w * np.clip(strong * y / np.maximum(much, 1e-4) - 1, 0, .8) * np.clip((much - .06) / .12, 0, 1)          # a grey stays grey
        wsum += w
    top = np.clip(wsum, 0, 1) * amount
    ang, m = np.radians(turn / wsum * top), much * (1 + lift / wsum * top)
    c, s = np.cos(ang), np.sin(ang)
    k = m / np.maximum(much, 1e-6)
    U, V = (u * c - v * s) * k, (u * s + v * c) * k
    # back from the two axes: solve d = U e1 + V e2 with the brightness of d being 0
    e = np.linalg.inv(np.array([[.2126, .7152, .0722], [.7071, -.7071, 0], [.4082, .4082, -.8165]], np.float32))
    d = np.stack([np.zeros_like(U), U, V], -1) @ e.T.astype(np.float32)
    x = y[..., None] + d
    over = np.maximum(x.max(-1), 1)[..., None]          # out of range: a little less color, not another hue
    return np.where(over > 1, y[..., None] + d * ((1 - y[..., None]) / np.maximum(over - y[..., None], 1e-4)), np.maximum(x, 0))


def vignette(a, amount=.2):
    h, w = a.shape[:2]
    y, x = np.mgrid[:h, :w].astype(np.float32)
    return a * (1 - amount * ease((np.hypot((x / w - .5) / .75, (y / h - .5) / .72) - .5) / .75))[..., None]


def grain(a, f, amount=.008, size=1.5):
    """Film grain in clumps of about size pixels, which also keeps dark gradients from breaking into stripes when the film is compressed.
    Below about .008 the encoder flattens it into plateaus and the stripes get WORSE than without grain (measured at the preview's quality);
    .012 for a dark film that goes to social platforms, they compress it once more. check_film.py measures the stripes."""
    n = np.random.default_rng(f).normal(0, 1, a.shape[:2]).astype(np.float32)
    if size > 1:
        n = cv2.GaussianBlur(n, (0, 0), size / 2.355)
        n /= n.std()
    top = np.clip((1 - a.mean(-1)) / .08, 0, 1)          # clean highlights stay clean
    return a + (n * amount * top)[..., None]


def to_light(x):
    """from picture values to amounts of light: things that let light through or give off light are laid over a picture in these"""
    x = np.clip(x, 0, 1)
    return np.where(x <= .04045, x / 12.92, ((x + .055) / 1.055) ** 2.4).astype(np.float32)


def to_picture(x):
    x = np.maximum(x, 0)
    return np.where(x <= .0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - .055).astype(np.float32)


@lru_cache(4)
def _steam(root, folder):
    """[(first film frame, last, shot, what changed since, only a trial?)], the newest last"""
    import json

    from tvc_common import stale
    out = []
    for j in sorted((root / folder).glob("*.json"), key=lambda q: q.stat().st_mtime):
        r, new = json.loads(j.read_text(encoding="utf-8")), stale(root, j)
        out.append((r["first"], r["last"], j.stem, "without a record of its shot (files in its .json)" if new is None else f"before {', '.join(new[:3])} changed" if new else "", r.get("trial")))
    return out


def mist(a, f, gain=1.0, color=(.60, .72, .80), shade=.55, folder="out/steam"):
    """steam over frame f, if out/steam holds a picture of it: it takes a little of the picture behind it and gives back the light of the room. color: that light.
    The picture is <shot>-<frame inside the shot, from 0000>.png, one gray channel of 16 bits, brighter = denser. <shot>.json beside it holds first and last, the shot's
    frames in the film, and files, {"shots.py": tvc_common.sha(its path)}: what the steam has to be made again for"""
    from tvc_common import load_project
    root = load_project()["root"]
    on = [q for q in _steam(root, folder) if q[0] <= f <= q[1]]
    if not on:
        return a
    first, _, n, late, trial = on[-1]
    if late:
        NOTES[n, "steam"] = f"the steam of shot {n} was made {late}: make its pictures in out/steam again or take mist() out of finish.py, or it hangs beside its source"
    q = root / folder / f"{n}-{f - first:04d}.png"
    if not q.exists():
        if trial:
            NOTES[n, "steam", "gap"] = f"shot {n} has steam on some frames only: make the other pictures in out/steam too"
        return a
    m = cv2.imdecode(np.fromfile(str(q), np.uint8), cv2.IMREAD_UNCHANGED).astype(np.float32) / 65535 * 2
    m = 1 - np.exp(-2.2 * gain * np.maximum(cv2.resize(m, a.shape[1::-1], interpolation=cv2.INTER_CUBIC), 0))[..., None]
    return to_picture(to_light(a) * (1 - shade * m) + m * np.asarray(color, np.float32))


def contrast(a, amount=.2):
    a = np.clip(a, 0, 1)
    return a * (1 - amount) + a * a * (3 - 2 * a) * amount


def font_path(name):
    """a font file name (e.g. 'segoeui.ttf'), a path inside the project, or a full path. Check the font license before using it in a commercial film."""
    for d in ("", os.environ.get("TVC_PROJECT", ""), "C:/Windows/Fonts", os.path.expanduser("~/AppData/Local/Microsoft/Windows/Fonts"), "/Library/Fonts", "/System/Library/Fonts", "/usr/share/fonts/truetype"):
        q = Path(d) / name
        if q.is_file():
            return str(q)
    for d in ("/usr/share/fonts", os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts"), os.path.expanduser("~/Library/Fonts"), "/System/Library/Fonts"):         # other systems keep them in subfolders
        q = next(iter(sorted(Path(d).rglob(name))), None) if Path(d).is_dir() and "/" not in name else None
        if q:
            return str(q)
    raise SystemExit(f"Font not found: {name}")


@lru_cache(64)
def lacks(font, text):
    """letters of text that the font does not have. It would draw an empty box, or nothing: several handsome free fonts have no \u1ebb, \u01a1 or \u0111"""
    f = ImageFont.truetype(font_path(font), 64)

    def shape(c):
        m = f.getmask(c)
        return m.size, bytes(m)
    none = shape("\U0010fffd")
    return [c for c in dict.fromkeys(unicodedata.normalize("NFC", text)) if not c.isspace() and unicodedata.category(c)[0] in "LNPS" and shape(c) in (none, ((0, 0), b""))]


@lru_cache(64)
def text_mask(text, font, size, tracking=0.0, *, short):
    """sharp text mask 0-1 for one line; pass short=min(a.shape[:2]), the frame's short side. Accents are kept. line() does all of this for you"""
    text = unicodedata.normalize("NFC", text)       # names copied from macOS carry separate accents
    if "\n" in text:
        raise SystemExit("text_mask draws one line; call it once per line")
    if lacks(font, text):
        raise SystemExit(f"{font} has no {', '.join(lacks(font, text))}: '{text}' needs another font. finish_kit.lacks(font, text) tells beforehand")
    k = short / 1080
    s = 3
    f = ImageFont.truetype(font_path(font), max(int(round(size * k * s)), 1))
    gap = tracking * k * s
    w = int(sum(f.getlength(c) for c in text) + gap * (len(text) - 1) + 2 * size * k * s)
    im = Image.new("L", (w, int(size * k * s * 2)), 0)
    d = ImageDraw.Draw(im)
    x = size * k * s
    if tracking:
        for c in text:
            d.text((x, size * k * s * .4), c, 255, font=f)
            x += f.getlength(c) + gap
    else:
        d.text((x, size * k * s * .4), text, 255, font=f)       # without tracking, let the font do its own kerning
    im = im.crop(im.getbbox())
    return np.asarray(im.resize((max(im.width // s, 1), max(im.height // s, 1)), Image.LANCZOS), np.float32) / 255


NOTES = {}                          # what line() and put() found wrong, once each; finish_film.py prints it
SAFE = {"9:16": (.06, .14, .89, .65), "4:5": (.06, .06, .94, .92), "1:1": (.06, .06, .94, .90), "16:9": (.05, .05, .95, .95)}


def safe_area(W, H):
    """left, top, right, bottom (fractions) inside which text is not covered by a phone app's own buttons and caption. Estimates: check the platform's template"""
    r = W / H
    return SAFE["9:16" if r < .65 else "4:5" if r < .9 else "1:1" if r < 1.2 else "16:9"]


def light_of(c):
    """relative luminance of sRGB values, for contrast"""
    c = np.asarray(c, np.float32)
    c = np.where(c <= .04045, c / 12.92, ((np.clip(c, 0, 1) + .055) / 1.055) ** 2.4)
    return c @ np.array([.2126, .7152, .0722], np.float32)


def line(a, f, text, font, size, cx, cy, first, last, color=(1, 1, 1), tracking=0.0, fade=6, role="line", wipe=False, final=False):
    """One line of text shown from frame first to last, fading (or with wipe=True wiping) in and out. Checks what viewers complain about: too short
    to read, too small, too little contrast, covered by the app. role: line, headline or small. final=True: stays to the end of the film."""
    if not first <= f <= last:
        return a
    from tvc_common import load_project
    H, W = a.shape[:2]
    k, m = size_of(a), text_mask(text, font, size, tracking, short=min(H, W))
    least = {"line": (48, 56), "headline": (96, 96), "small": (28, 30)}[role][H > W]
    if size < least:
        NOTES[text, "size"] = f"'{text}' is {size:g} px on a 1080 frame; a {role} needs at least {least} to be read on a phone"
    words, sec = len(text.split()), (last - first + 1) / load_project()["fps"]
    if sec < max(.5, .35 + .28 * words):
        NOTES[text, "time"] = f"'{text}' is shown for {sec:.2f} s; {words} words need {max(.5, .35 + .28 * words):.2f} s"
    if f in (min(first + fade, last), (first + last) // 2):
        h, w = m.shape
        x0, y0 = int(cx * W - w / 2), int(cy * H - h / 2)
        box = light_of(np.clip(a[max(y0, 0):y0 + h, max(x0, 0):x0 + w], 0, 1))
        t = float(light_of(color))
        c = min((max(t, b) + .05) / (min(t, b) + .05) for b in np.percentile(box, (5, 95)))
        if c < 3 or c < 4.5 and size < 64:
            NOTES[text, "contrast"] = f"'{text}' has a contrast of {c:.1f}:1 at frame {f}, it needs {4.5 if size < 64 else 3}:1: another color, a calmer spot, or darken the picture behind it"
    o = min(ramp(f, first - 1, first + fade), 1 if final or not fade else ramp(last + 1 - f, 0, fade))
    return put(a, m, cx, cy, color, 1 if wipe and f < (first + last) / 2 else o, wipe=(f - first + 1) / (fade * 2) if wipe and fade else None, name=text)


def put(a, mask, cx, cy, color=(1, 1, 1), opacity=1.0, wipe=None, anchor="center", name="a mask", safe=True):
    """place a text or logo mask; cx, cy are fractions of the frame (0-1). wipe 0-1 reveals it from left to right. safe=False: may lie under an app's buttons"""
    H, W = a.shape[:2]
    h, w = mask.shape
    x0 = int(round(cx * W - (w / 2 if anchor == "center" else 0)))
    y0 = int(round(cy * H - h / 2))
    if x0 < 0 or y0 < 0 or x0 + w > W or y0 + h > H:
        raise SystemExit(f"Text of {w}x{h} runs outside the {W}x{H} frame at ({cx}, {cy})")
    if safe:
        l, t, r, b = safe_area(W, H)
        if x0 < l * W - 1 or y0 < t * H - 1 or x0 + w > r * W + 1 or y0 + h > b * H + 1:
            NOTES[name, "safe"] = f"{name!r} spans x {x0 / W:.2f}-{(x0 + w) / W:.2f}, y {y0 / H:.2f}-{(y0 + h) / H:.2f}; apps cover everything outside x {l}-{r}, y {t}-{b}"
    m = mask * opacity
    if wipe is not None:
        soft = max(w * .15, 1)
        m = m * np.clip((float(ease(wipe)) * (w + soft) - np.arange(w)) / soft, 0, 1).astype(np.float32)
    a = a.copy()
    r = a[y0:y0 + h, x0:x0 + w]
    r[:] = r * (1 - m[..., None]) + m[..., None] * np.asarray(color, np.float32)
    return a


def logo_mask(path, height, *, short):
    """the client's logo: a PNG with a transparent background, or black on white; pass short=min(a.shape[:2])"""
    im = Image.open(path)
    m = np.asarray(im.convert("RGBA"), np.float32) / 255
    m = m[..., 3] if m[..., 3].min() < .5 else 1 - m[..., :3].mean(-1)
    h = max(int(round(height * short / 1080)), 1)
    return cv2.resize(m, (max(round(m.shape[1] * h / m.shape[0]), 1), h), interpolation=cv2.INTER_AREA)
