# SPDX-License-Identifier: GPL-3.0-or-later
"""Look at every light alone, then mix them on the finished pictures instead of rendering each guess. Light adds up: the picture with six lamps is
the sum of six pictures with one lamp each, so every lamp needs to be rendered only once.

python light_mix.py A 24 [--scale 0.5] [--samples 64]     renders shot A, frame 24, once per light: out/lights/A-0024/sheet.jpg
python light_mix.py A 24 --set "key=1.4 rim=.6" --set "key=1 rim=1.5:1,.9,.8" [--stops 0.3]
                                                          new mixes in seconds, no render: mix.jpg, and the strengths to write into shots.py.
                                                          name=factor or name=factor:r,g,b to tint. Lights not named stay as they are
python light_mix.py --photo front                         the same for the camera of a product photo (needs cameras.json)
python light_mix.py --photo front --fit [--color]         works out the powers that match the photo, from the regions in regions.json (the same file
                                                          measure_color.py uses), and writes photo_lights.json

Use it when a still is unbalanced, grey, or has a highlight nobody ordered: one look at the sheet shows which lamp does it.
--fit keeps the last box of every material with three or more boxes out of the calculation. If those stay wrong while the others are right, stop
turning the lights: the material or the shape is wrong. Afterwards render one normal still, denoising and clamping make small differences."""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from tvc_common import load_project, photo_lights, result, script_args  # noqa: E402

try:
    import bpy
except ImportError:
    bpy = None


# ---- inside Blender
def sources(sc):
    """{name: (strength now, function that switches it on or off)}"""
    S = {}
    for o in sc.objects:
        if o.type == "LIGHT" and not o.hide_render and o.data.energy > 0:
            S[o.name] = (o.data.energy, lambda on, o=o: setattr(o, "hide_render", not on))
    if sc.world and sc.world.node_tree:
        full, dark = sc.world, bpy.data.worlds.new("dark")
        dark.use_nodes = True
        dark.node_tree.nodes["Background"].inputs[1].default_value = 0
        b = [n for n in full.node_tree.nodes if n.type == "BACKGROUND"]
        if any(n.inputs[1].default_value > 0 and (n.inputs[0].is_linked or max(n.inputs[0].default_value[:3]) > 0) for n in b):
            S["world"] = (max(n.inputs[1].default_value for n in b), lambda on: setattr(sc, "world", full if on else dark))
    used = {s.material for o in sc.objects if o.type in ("MESH", "CURVE", "SURFACE", "FONT") and not o.hide_render for s in o.material_slots if s.material}
    for m in sorted(used, key=lambda q: q.name):
        k = [n.inputs["Strength"] if n.type == "EMISSION" else n.inputs["Emission Strength"] for n in (m.node_tree.nodes if m.node_tree else ()) if n.type in ("EMISSION", "BSDF_PRINCIPLED")]
        k = [(i, i.default_value) for i in k if not i.is_linked and i.default_value > 0]
        if k:
            S[m.name] = (k[0][1], lambda on, k=k: [setattr(i, "default_value", v if on else 0) for i, v in k])
    return S


def basis(d):
    sc = bpy.context.scene
    c, r = sc.cycles, sc.render
    c.use_denoising, c.sample_clamp_direct, c.sample_clamp_indirect, r.use_motion_blur = False, 0, 0, False
    r.image_settings.file_format, r.image_settings.color_mode, r.image_settings.color_depth = "OPEN_EXR", "RGB", "32"
    S = sources(sc)
    if not S:
        sys.exit("Nothing in this scene gives light")
    d.mkdir(parents=True, exist_ok=True)
    for f in d.glob("*"):
        f.unlink()

    def shoot(name):
        r.filepath = str(d / "tmp.exr")
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(r.filepath)
        a = np.empty(len(im.pixels), np.float32)
        im.pixels.foreach_get(a)
        a = a.reshape(im.size[1], im.size[0], im.channels)[::-1, :, :3]
        bpy.data.images.remove(im)
        (d / "tmp.exr").unlink()
        np.save(d / f"{name}.npy", a)
        return a
    whole = shoot("_all")
    for _, sw in S.values():
        sw(False)
    dark = shoot("_dark")
    total, J = dark.copy(), []
    for i, (n, (v, sw)) in enumerate(S.items()):
        sw(True)
        a = shoot(f"{i:02d}")
        sw(False)
        total += a - dark
        J.append(dict(name=n, file=f"{i:02d}.npy", strength=v, mean=float((a - dark).mean())))
        print(f"{n}: strength {v:g}, gives {(a - dark).mean() / max((whole - dark).mean(), 1e-9):.0%} of the light in the picture", flush=True)
    k = np.minimum(whole, 8), np.minimum(total, 8)      # a lone bright pixel says nothing
    off = float(abs(k[0].mean() - k[1].mean()) / max(k[0].mean(), 1e-9))
    (d / "lights.json").write_text(json.dumps(dict(lights=J, view=sc.view_settings.view_transform, look=sc.view_settings.look, exposure=sc.view_settings.exposure, off=off), indent=1), encoding="utf-8")
    if off > .03:
        print(f"WARNING: the lights alone add up to a picture {off:.0%} off: one of them is animated by a driver, or linked to another")
    return len(J), off


def develop(d, M):
    """the scene's own view transform on linear arrays: every light alone, or the mixes asked for"""
    J = json.loads((d / "lights.json").read_text(encoding="utf-8"))
    sc = bpy.context.scene
    v = sc.view_settings
    v.view_transform, v.look, v.exposure = J["view"], J["look"], J["exposure"]
    sc.render.image_settings.file_format, sc.render.image_settings.color_mode = "PNG", "RGB"
    dark = np.load(d / "_dark.npy")

    def save(name, a):
        h, w = a.shape[:2]
        im = bpy.data.images.new("x", w, h, float_buffer=True)
        im.colorspace_settings.name = "Linear Rec.709"
        im.pixels.foreach_set(np.concatenate([a[::-1], np.ones((h, w, 1), np.float32)], -1).astype(np.float32).ravel())
        im.save_render(str(d / name), scene=sc)
        bpy.data.images.remove(im)
    if not M:
        for l in J["lights"]:
            save(l["file"].replace(".npy", ".png"), np.load(d / l["file"]))
        save("_all.png", np.load(d / "_all.npy"))
    for i, (gain, stops) in enumerate(M):
        a = dark.copy()
        for l in J["lights"]:
            g = np.array(gain.get(l["name"], [1, 1, 1]), np.float32)
            a += (np.load(d / l["file"]) - dark) * g
        save(f"mix_{i + 1}.png", a * 2 ** stops)


def inside(argv):
    j = json.loads(argv[0])
    d = Path(j["dir"])
    if j["what"] == "basis":
        if j.get("photo"):
            import match_render as R
            R.view(j["photo"], R.prepare(j["samples"]), None, j["scale"])
        else:
            import render_shots as R
            R.prepare(j["shot"], j["samples"], j["scale"])
            R.set_frame(j["frame"])
        n, off = basis(d)
        develop(d, [])
        result(f"{n} lights, each rendered alone; together they are {off:.1%} off the picture with all of them")
    else:
        develop(d, j["mixes"])
        result(f"{len(j['mixes'])} mixes")


# ---- outside
def fit(root, d, photo, color):
    import cv2
    from scipy.optimize import least_squares
    from tvc_common import imread, on_white
    J = json.loads((d / "lights.json").read_text(encoding="utf-8"))
    f = root / "regions.json"
    R = json.loads(f.read_text(encoding="utf-8-sig")).get(photo) if f.exists() else None
    if not R:
        sys.exit(f"regions.json has no regions for {photo}, see measure_color.py")
    ph = on_white(imread(root / json.loads((root / "cameras.json").read_text(encoding="utf-8"))["cameras"][photo]["file"], cv2.IMREAD_UNCHANGED))[..., ::-1].astype(float) / 255
    dark = np.load(d / "_dark.npy")
    B = [np.load(d / l["file"]) - dark for l in J["lights"]]
    s = dark.shape[1] / ph.shape[1]
    T, D, X, held, name = [], [], [], [], []
    for mat, boxes in R.items():
        for i, (x0, y0, x1, y1) in enumerate(boxes):
            q = slice(int(y0 * s), max(int(y1 * s), int(y0 * s) + 1)), slice(int(x0 * s), max(int(x1 * s), int(x0 * s) + 1))
            p = ph[y0:y1, x0:x1].reshape(-1, 3)
            T.append((np.where(p <= .04045, p / 12.92, ((p + .055) / 1.055) ** 2.4)).mean(0))
            D.append(dark[q].reshape(-1, 3).mean(0))
            X.append([b[q].reshape(-1, 3).mean(0) for b in B])
            held.append(len(boxes) >= 3 and i == len(boxes) - 1)
            name.append(f"{mat} {i + 1}")
    T, D, X, held = np.array(T), np.array(D), np.array(X), np.array(held)
    if (~held).sum() * 3 < len(B) + 2:
        sys.exit(f"{(~held).sum()} regions cannot settle {len(B)} lights: mark more")
    curve = lambda v: np.where(v <= .0031308, 12.92 * v, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - .055)     # noqa: E731
    want = curve(T)

    def errors(x):
        wb = np.array([x[-2], 1, x[-1]]) if color else np.ones(3)
        e = curve(np.clip((D + np.einsum("i,nic->nc", x[:len(B)], X)) * wb, 0, 1)) - want
        return np.where((want > .986) & (e > 0), 0, e)
    s = least_squares(lambda x: errors(x)[~held].ravel(), np.ones(len(B) + 2 * color), loss="soft_l1", f_scale=.035, bounds=(0, 20))
    E, before = np.abs(errors(s.x)).mean(1) * 255, np.abs(errors(np.ones(len(B) + 2 * color))).mean(1) * 255
    for n, h, e, b in zip(name, held, E, before):
        print(f"{n:16s}{'kept out' if h else '        '} off by {e:5.1f} levels, was {b:5.1f}")
    was = d / "photo_lights.json"
    if not was.exists():
        sys.exit(f"Render the lamps again first: light_mix.py --photo {photo}. The powers they were rendered with are not on record")
    L = json.loads(was.read_text(encoding="utf-8"))              # the factors belong to the powers of that render, whatever powers photo_lights.json holds by now
    place = lambda q: [{k: v for k, v in l.items() if k not in ("power", "color")} for l in q["lights"]]         # noqa: E731
    if place(photo_lights(root)) != place(L):
        sys.exit(f"photo_lights.json has other lamps, or lamps in other places, than when they were rendered. Render them again first: light_mix.py --photo {photo}")
    for l, g in zip(J["lights"], s.x):
        note = " (at its limit)" if g < 1e-3 or g > 19.9 else ""
        print(f"{l['name']}: {g:.2f} times{note}")
        if l["name"] == "world":
            L["world"] = round(L["world"] * float(g), 4)
        elif re.fullmatch(r"l\d+", l["name"]):
            q = L["lights"][int(l["name"][1:])]
            q["power"] = round(q["power"] * float(g), 4)
            if color:
                q["color"] = [round(float(v), 4) for v in np.array(q.get("color", [1, 1, 1])) * [s.x[-2], 1, s.x[-1]]]
    if color:
        L["world_color"] = [round(float(v), 4) for v in np.array(L.get("world_color", [1, 1, 1])) * [s.x[-2], 1, s.x[-1]]]
    (root / "photo_lights.json").write_text(json.dumps(L, indent=1), encoding="utf-8")
    a, b = E[~held].mean(), E[held].mean() if held.any() else float("nan")
    print("The regions kept out are much worse than the others: the material or the shape is wrong there, not the light." if held.any() and b > 2 * a + 3 else "", end="\n" if held.any() and b > 2 * a + 3 else "")
    result(f"photo_lights.json written: regions off by {a:.1f} levels, those kept out by {b:.1f} (before {before.mean():.1f}). Run match_render.py and measure_color.py again")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("shot", nargs="?")
    p.add_argument("frame", nargs="?", type=int)
    p.add_argument("--photo")
    p.add_argument("--scale", type=float, default=.5)
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--set", action="append", default=[], dest="mixes")
    p.add_argument("--stops", type=float, default=0)
    p.add_argument("--fit", action="store_true")
    p.add_argument("--color", action="store_true")
    a = p.parse_args()
    if not a.photo and (not a.shot or a.frame is None):
        sys.exit("Needs a shot and a frame, or --photo")
    import cv2
    import run_blender
    from contact_sheet import sheet, tile
    from tvc_common import imread, write_small
    root = load_project()["root"]
    d = root / "out" / "lights" / (a.photo or f"{a.shot}-{a.frame:04d}")
    ready = (d / "lights.json").exists()
    if a.fit:
        if not ready:
            sys.exit(f"Run light_mix.py --photo {a.photo} first")
        return fit(root, d, a.photo, a.color)
    job = dict(dir=str(d), what="mix" if a.mixes else "basis", shot=a.shot, frame=a.frame, photo=a.photo, scale=a.scale, samples=a.samples, mixes=[])
    if a.mixes:
        if not ready:
            sys.exit("Render the lights first: the same command without --set")
        J = json.loads((d / "lights.json").read_text(encoding="utf-8"))["lights"]
        for m in a.mixes:
            g = {}
            for n, v, c in re.findall(r"(\S+?)=([\d.]+)(?::([\d.,]+))?", m):
                hit = [l["name"] for l in J if l["name"] == n or n.endswith("*") and l["name"].startswith(n[:-1])]
                if not hit:
                    sys.exit(f"No light {n}. There are: {', '.join(l['name'] for l in J)}")
                for h in hit:
                    g[h] = [float(v) * q for q in ([float(x) for x in c.split(",")] if c else (1, 1, 1))]
            if len(re.findall(r"\S+", m)) != len(re.findall(r"\S+?=[\d.]+(?::[\d.,]+)?(?=\s|$)", m)) or not g:
                sys.exit(f'--set "{m}" is not understood. Write it like --set "key=1.4 rim=.5 world=1:1,.9,.8"')
            job["mixes"].append((g, a.stops))
    now = photo_lights(root)
    if not run_blender.run("light_mix.py", [json.dumps(job)], root, quiet=True):
        sys.exit(1)
    if a.photo and not a.mixes:
        (d / "photo_lights.json").write_text(json.dumps(now), encoding="utf-8")
    J = json.loads((d / "lights.json").read_text(encoding="utf-8"))["lights"]
    pic = lambda f: imread(d / f, cv2.IMREAD_COLOR)     # noqa: E731
    if a.mixes:
        T = [tile(pic("_all.png"), "as it is", 480)] + [tile(pic(f"mix_{i + 1}.png"), f"{i + 1}: {m}", 480) for i, m in enumerate(a.mixes)]
        for i, (g, _) in enumerate(job["mixes"]):
            print(f"mix {i + 1}: " + ", ".join(f"{l['name']} strength {l['strength'] * max(g[l['name']]):.4g}" + ("" if len(set(g[l["name"]])) == 1 else f", its color times {tuple(round(q / max(g[l['name']]), 3) for q in g[l['name']])}") for l in J if l["name"] in g))
        f = d / "mix.jpg"
    else:
        T = [tile(pic(l["file"].replace(".npy", ".png")), l["name"], 480) for l in J] + [tile(pic("_all.png"), "all together", 480)]
        f = d / "sheet.jpg"
    write_small(f, sheet(T, 3), 400)
    result(f"{f.relative_to(root)}: " + (f"{len(a.mixes)} mixes. Write the strengths into shots.py and render one normal still" if a.mixes else f"{len(J)} lights, each alone, and all together"))


if __name__ == "__main__":
    inside(script_args()) if bpy else main()
