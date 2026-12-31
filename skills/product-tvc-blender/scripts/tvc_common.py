# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared by every script: project folder, image I/O, complete-PNG check, result line.
Needs only numpy, so it also runs inside Blender's Python (which has no scipy or cv2)."""
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True     # leave no cache folders inside the skill or the project
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass


MAKES = {"cameras.json": "solve_cameras.py writes it, or fit_box.py for a carton", "landmarks.json": "you write it, the format is at the top of solve_cameras.py",
         "box_clicks.json": "you write it, the format is at the top of fit_box.py", "box.json": "fit_box.py writes it", "profile.json": "fit_profile.py writes it",
         "edges.json": "you write it, the format is at the top of edge_scan.py", "brand.json": "you write it, the format is at the top of brand_match.py"}


def explain(kind, e, tb):
    """one plain sentence under the traceback for the slips everybody makes: a file that is not there yet, broken JSON, no ffmpeg"""
    sys.__excepthook__(kind, e, tb)
    if isinstance(e, json.JSONDecodeError):
        for f in (p for d in (Path.cwd(), *Path.cwd().parents[:3]) for p in d.glob("*.json")):
            if f.read_text(encoding="utf-8-sig", errors="replace") == e.doc:
                return print(f"{f} is not valid JSON: {e}. Repair that line", file=sys.stderr)
    if isinstance(e, FileNotFoundError):
        n = Path(str(e.filename or "ffmpeg")).name          # Windows does not say which program is missing
        if n in ("ffmpeg", "ffprobe"):
            print("ffmpeg is not installed, or not on PATH: https://ffmpeg.org/download.html, then open a new terminal", file=sys.stderr)
        elif n in MAKES:
            print(f"{n} is not there yet: {MAKES[n]}", file=sys.stderr)


if "bpy" not in sys.modules:
    sys.excepthook = explain


def project_dir(path=None):
    """The film project folder: the argument, the TVC_PROJECT variable, or the nearest parent folder holding project.json."""
    if path or os.environ.get("TVC_PROJECT"):
        p = Path(path or os.environ["TVC_PROJECT"]).resolve()
        if not (p / "project.json").exists():
            sys.exit(f"No project.json in {p}")
        return p
    here = Path.cwd().resolve()
    for p in (here, *here.parents):
        if (p / "project.json").exists():
            return p
    sys.exit("No project.json found. Run new_project.py first, or set TVC_PROJECT.")


def load_project(path=None):
    root = project_dir(path)
    cfg = json.loads((root / "project.json").read_text(encoding="utf-8-sig"))
    cfg["root"] = root
    cfg.setdefault("scene_unit_per_mm", 0.001)   # 1 Blender unit = 1 m
    cfg.setdefault("fps", 24)
    cfg.setdefault("size", [1920, 1080])
    v = cfg.setdefault("view", "AgX")
    cfg["view"] = dict(agx="AgX", neutral="Khronos PBR Neutral", standard="Standard").get(v.lower(), v)        # the short words of new_project.py work here too
    cfg.setdefault("look", "AgX - Medium High Contrast")
    return cfg


def photo_lights(root):
    """the light match_render.py uses: photo_lights.json, or a neutral bright room"""
    f = Path(root) / "photo_lights.json"
    return json.loads(f.read_text(encoding="utf-8-sig")) if f.exists() else dict(world=.45, lights=[
        dict(loc=[-1.6, 1.9, 1.6], size=1.8, power=1.0), dict(loc=[1.9, .5, 1.6], size=2.4, power=.35), dict(loc=[.2, 1.6, -1.8], size=2.6, power=.5)])


def approved(root, S):
    """({frame: picture}, pictures that fit no shot of today) of the stills the owner approved, in out/approved. A picture is named after its shot and its
    place inside that shot, B-0006.png: frames are numbered through the whole film, so they shift when an earlier shot changes its length"""
    at, lost = {}, []
    for q in sorted((Path(root) / "out" / "approved").glob("*.png"), key=lambda q: "-" in q.stem):          # 0030.png, from version 1, counts by film frame
        n, _, k = q.stem.rpartition("-")
        if not k.isdigit() or not png_complete(q):
            continue
        f = int(k) + (S[n][0] if n in S else 0)
        if S[n][0] <= f <= S[n][1] if n in S else not n and any(x <= f <= y for x, y in S.values()):
            at[f] = q
        else:
            lost.append(q)
    return at, lost


def stills(root, S):
    """({shot: [film frames with a still]}, [film frames whose still shows another moment by now]). Stills are named by film frame, and those shift when
    an earlier shot changes its length; out/still/where.json remembers the shot and the place inside it each one was rendered as"""
    d = Path(root) / "out" / "still"
    try:
        at = json.loads((d / "where.json").read_text(encoding="utf-8"))
    except OSError:
        at = {}
    except ValueError:
        at = {}
        print("note: out/still/where.json cannot be read, so every still counts as the film frame it is named after. After a shot has changed its length that may be the wrong moment")
    have, lost = {n: [] for n in S}, []
    for n, (x, y) in S.items():
        for f in range(x, y + 1):
            if png_complete(d / f"{f:04d}.png"):
                (have[n] if at.get(str(f), [n, f - x]) == [n, f - x] else lost).append(f)
    return have, lost


def mixed(root, have):
    """({shot: [stills from before a change after which another still of the same shot was made]}, {shot: ([stills older than a file they are made of], that file)}).
    Pictures from before and after a change, side by side, were taken for a fault of the film"""
    behind, old = {}, {}
    for n, F in have.items():
        d = Path(root) / "out" / "still"
        try:
            files = json.loads((d / f"used-{n}.json").read_text(encoding="utf-8"))["files"]
        except (OSError, ValueError, KeyError):
            continue
        at = {f: (d / f"{f:04d}.png").stat().st_mtime for f in F}
        T = [((Path(root) / q).stat().st_mtime, q) for q in files if not q.startswith("skill/") and (Path(root) / q).is_file()]
        for f in F:
            later = [(t, q) for t, q in T if t > at[f] + 2]
            if later and any(at[g] > min(later)[0] for g in F):
                behind.setdefault(n, []).append(f)
            elif later:
                old.setdefault(n, ([], max(later)[1]))[0].append(f)
    return behind, old


def fresh(root, have):
    """the stills without those from before a change that a newer still of the same shot was made after; says which it leaves out"""
    behind, old = mixed(root, have)
    for n, F in behind.items():
        print(f"note: still {', '.join(map(str, F))} of shot {n} left out: a file changed after it, and a newer still of this shot exists, so the two may not match. Render it again or delete it")
    for n, (F, q) in old.items():
        print(f"note: still {', '.join(map(str, F))} of shot {n} is older than {q}. If the change reaches this shot, render the still again before anybody looks at it")
    return {n: [f for f in v if f not in behind.get(n, ())] for n, v in have.items()}


def see_through(ob):
    """does a ray of sight pass this Blender object: glass, haze, anything with transmission"""
    M = [q.material for q in ob.material_slots if q.material and q.material.node_tree] if ob.type == "MESH" else []
    return any(k.type in ("BSDF_GLASS", "BSDF_REFRACTION", "BSDF_TRANSPARENT", "VOLUME_SCATTER", "PRINCIPLED_VOLUME") or (k.type == "BSDF_PRINCIPLED" and (k.inputs["Transmission Weight"].is_linked or k.inputs["Transmission Weight"].default_value > 0))
               for q in M for k in q.node_tree.nodes)


def only_haze(ob):
    """is this Blender object nothing but a volume: a box of mist around the set, without a surface of its own"""
    M = [q.material for q in ob.material_slots if q.material and q.material.node_tree] if ob.type == "MESH" else []
    ends = [k for q in M for k in q.node_tree.nodes if k.type == "OUTPUT_MATERIAL" and k.is_active_output]
    return bool(ends) and all(k.inputs["Volume"].is_linked and not k.inputs["Surface"].is_linked for k in ends)


def png_complete(path):
    """A fully written PNG ends with an IEND chunk. A file cut short by a shutdown still 'exists' but lacks it."""
    p = Path(path)
    if not p.exists() or p.stat().st_size < 100:
        return False
    with open(p, "rb") as f:
        f.seek(-12, 2)
        return f.read()[4:8] == b"IEND"


def load_post(root):
    """post() from the project's finish.py, or None when there is no such file"""
    import importlib.util
    f = Path(root) / "finish.py"
    if not f.exists():
        return None
    sys.path.insert(0, str(root))
    spec = importlib.util.spec_from_file_location("project_finish", f)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.post


def pause_left(root):
    """seconds a film still gives way to test renders: out/pause (render_film.py pause) holds the time at which it goes on by itself"""
    import time
    try:
        return max(float((Path(root) / "out" / "pause").read_text()) - time.time(), 0)
    except (OSError, ValueError):
        return 0


def result(text, ok=True):
    """The mandatory last line. run_blender.py treats a script without it as failed."""
    print(f"RESULT: {text}", flush=True)
    if not ok:
        sys.exit(1)


def script_args():
    """Arguments after -- inside Blender, or the plain arguments under normal Python."""
    import re
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else sys.argv[1:]
    for i in range(len(a) - 1, 0, -1):          # argparse takes the -90,0,0 of "--rot -90,0,0" for an option
        if re.fullmatch(r"-[\d.]+,[-\d.,]+", a[i]) and re.fullmatch(r"--[a-z-]+", a[i - 1]):
            a[i - 1:i + 1] = [f"{a[i - 1]}={a[i]}"]
    return a


def parse_frames(text):
    """'0-47', '5,40,80' or '0-47:4' (every 4th frame)."""
    out = []
    for part in str(text).split(","):
        rng, _, step = part.partition(":")
        a, _, b = rng.partition("-")
        out += range(int(a), int(b or a) + 1, int(step or 1))
    return out


def interlaced(frames):
    """Skipping order: frames 0, 8, 16... first, then the gaps. After 1/8 of the time the whole shot can be skimmed."""
    order = (0, 4, 2, 6, 1, 5, 3, 7)
    return [f for d in order for i, f in enumerate(frames) if i % 8 == d]


def box(text):
    v = [int(float(x)) for x in text.split(",")]
    if len(v) != 4 or v[2] <= v[0] or v[3] <= v[1]:
        sys.exit(f"A crop box must be x0,y0,x1,y1, got: {text}")
    return v


# ---- images through cv2, outside Blender only. On Windows cv2.imread/imwrite fail on paths with accents.
def imread(path, flags=None):
    import cv2
    import numpy as np
    if not Path(path).is_file():
        sys.exit(f"There is no picture {Path(path).resolve()}")
    b = np.fromfile(str(path), np.uint8)
    if not len(b):
        sys.exit(f"{path} is empty (0 bytes): copy or download it again")
    jpeg = bytes(b[:2]) == b"\xff\xd8"
    a = cv2.imdecode(b, cv2.IMREAD_COLOR if flags is None or jpeg and flags == cv2.IMREAD_UNCHANGED else flags)          # a JPEG has no alpha to lose, but may be turned by EXIF
    if a is None:
        sys.exit(f"Cannot read image {path}" + (". HEIC photos from an iPhone must be saved as JPG first (Mac: sips -s format jpeg in.heic --out out.jpg)" if Path(path).suffix.lower() in (".heic", ".heif") else ""))
    if flags in (None, cv2.IMREAD_COLOR, cv2.IMREAD_UNCHANGED) and a.dtype == np.uint8:           # 16-bit files are renders: never touched
        if bytes(b[:4]) == b"\x89PNG" and flags == cv2.IMREAD_UNCHANGED:
            a = upright(b, a)
        c = from_profile(b, Path(path).name)
        if c is not None:
            return np.dstack([c, a[..., 3]]) if a.ndim == 3 and a.shape[2] == 4 else c
    return a


def upright(b, a):
    """cv2 leaves a PNG lying on its side when it is read together with its alpha channel"""
    import io

    import numpy as np
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None               # cv2 has already read this file whole; a 200 megapixel phone photo is no attack
    how = Image.open(io.BytesIO(b.tobytes())).getexif().get(0x112, 1)
    turn = {2: lambda q: q[:, ::-1], 3: lambda q: q[::-1, ::-1], 4: lambda q: q[::-1], 5: lambda q: q.swapaxes(0, 1), 6: lambda q: np.rot90(q, -1),
            7: lambda q: q[::-1, ::-1].swapaxes(0, 1), 8: lambda q: np.rot90(q)}
    return turn[how](a).copy() if how in turn else a


_told = set()


def from_profile(b, name):
    """Phones save Display P3, studios often Adobe RGB, and cv2 ignores that: a red package then measures duller than it is.
    Returns BGR converted to sRGB, or None when the file carries no other profile"""
    import io

    import numpy as np
    from PIL import Image, ImageCms, ImageOps
    Image.MAX_IMAGE_PIXELS = None
    im = Image.open(io.BytesIO(b.tobytes()))
    icc = im.info.get("icc_profile")
    if not icc or im.mode.startswith(("I", "F")):
        return None
    try:
        prof = ImageCms.ImageCmsProfile(io.BytesIO(icc))
        what = ImageCms.getProfileDescription(prof).strip()
    except (OSError, ImageCms.PyCMSError):
        if name not in _told:
            print(f"{name}: its color profile cannot be read, the colors are taken as sRGB")
            _told.add(name)
        return None
    if "srgb" in what.lower():
        return None
    im = ImageOps.exif_transpose(im)
    if im.mode not in ("RGB", "CMYK", "L"):
        im = im.convert("RGB")
    try:
        im = ImageCms.profileToProfile(im, prof, ImageCms.createProfile("sRGB"), outputMode="RGB")
    except ImageCms.PyCMSError:
        return None
    if name not in _told:
        print(f"{name}: converted from {what} to sRGB")
        _told.add(name)
    return np.asarray(im)[..., ::-1].copy()


def sha(path):
    """fingerprint of a file's content, 16 digits; "gone" when it does not exist"""
    import hashlib
    p = Path(path)
    if not p.is_file():
        return "gone"
    h = hashlib.sha256()
    with open(p, "rb") as f:
        while b := f.read(1 << 22):
            h.update(b)
    return h.hexdigest()[:16]


def stamp_product(root):
    """Inside Blender, when out/product.blend is saved: a fingerprint of what is in it. The .blend itself changes with every save."""
    import hashlib

    import bpy
    import numpy as np
    d, shape = {}, {}
    for c in ("product", "library"):
        for o in bpy.data.collections[c].objects if c in bpy.data.collections else ():
            k = [str(o.get("key") or ""), str([round(x, 6) for r in o.matrix_world for x in r])]
            if not o.get("key") and o.type == "MESH":
                v = np.empty(len(o.data.vertices) * 3, np.float32)
                o.data.vertices.foreach_get("co", v)
                k.append(hashlib.sha256(v.tobytes()).hexdigest()[:16])
            shape[o.name] = k
            d[o.name] = k + [f"{s.material.name}:{s.material.get('key') or ''}" for s in o.material_slots if s.material]
    write_new(Path(root) / "out" / "product-key.json", json.dumps(d, indent=0, sort_keys=True))
    write_new(Path(root) / "out" / "product-shape.json", json.dumps(shape, indent=0, sort_keys=True))        # without materials: for what only depends on shapes and places


def write_new(path, text):
    """write a record only when it says something else than before: its date tells which pictures are older than the last real change"""
    p = Path(path)
    if not p.exists() or p.read_text(encoding="utf-8", errors="replace") != text:
        write_whole(p, text)


def write_whole(path, data):
    """Write a record so that a crash or a power failure leaves the old one or the new one, never half of one."""
    p = Path(path)
    t = p.with_name(p.name + ".tmp")
    with open(t, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
        f.flush()
        os.fsync(f.fileno())
    os.replace(t, p)


def stale(root, stamp):
    """which of the files a shot was rendered from have changed since: a list of names, or None when the shot carries no stamp"""
    if not Path(stamp).exists():
        return None
    here = Path(__file__).resolve().parent
    try:
        files = json.loads(Path(stamp).read_text(encoding="utf-8"))["files"]
    except (ValueError, KeyError):              # cut short by a power failure: as good as none
        return None
    return [n for n, h in files.items() if sha(here / n[6:] if n.startswith("skill/") else Path(root) / n) != h]


def imwrite(path, a, quality=90):
    import cv2
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    opt = [cv2.IMWRITE_JPEG_QUALITY, quality] if p.suffix.lower() in (".jpg", ".jpeg") else []
    ok, buf = cv2.imencode(p.suffix, a, opt)
    if not ok:
        sys.exit(f"Cannot write image {path}")
    buf.tofile(str(p))


def eight_bit(a):
    """16-bit renders to ordinary 8-bit, three channels"""
    import cv2
    import numpy as np
    a = on_white(a)
    if a.dtype != np.uint8:
        a = (a / 257 + .5).astype(np.uint8)
    return a[..., :3] if a.ndim == 3 else cv2.cvtColor(a, cv2.COLOR_GRAY2BGR)


def write_small(path, a, max_kb=240, quality=90):
    """A JPG under max_kb. Viewers and reviewing agents sometimes fail to open images above about 400 KB, and a full-size render is several MB."""
    import cv2
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    while True:
        b = cv2.imencode(".jpg", a, [cv2.IMWRITE_JPEG_QUALITY, quality])[1]
        if len(b) <= max_kb * 1000:
            break
        if quality > 62:
            quality -= 7
        else:
            a = cv2.resize(a, None, fx=.88, fy=.88, interpolation=cv2.INTER_AREA)
    b.tofile(str(p))
    return a.shape[1], a.shape[0], len(b) // 1000


def on_white(a, bg=255):
    """Any picture as 8-bit BGR; one with a transparent background is put on white or grey."""
    import numpy as np
    if a.dtype == np.uint16:
        a = (a / 257 + .5).astype(np.uint8)
    if a.ndim == 2:
        a = np.dstack([a] * 3)
    if a.ndim == 3 and a.shape[2] == 4:
        al = a[..., 3:].astype(float) / 255
        return (a[..., :3] * al + bg * (1 - al) + .5).astype(np.uint8)
    return a
