# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender: renders the product through the solved camera of each real photo.
python run_blender.py [--warm] match_render.py -- --photo front,back [--box x0,y0,x1,y1] [--zoom 3] [--clay] [--samples 48] [--hide strap,label] [--tag _z0]

Writes out/match/<photo><tag>.png with a transparent background, Standard view, in the photo's own crop. The default light is a neutral bright room;
to get closer to the photo's lighting, put photo_lights.json in the project (light_mix.py --photo front --fit works out the powers):
  { "world": 0.4, "world_color": [1, 1, 1], "lights": [ {"loc": [-0.75, 0.55, 0.45], "size": 0.5, "power": 1.0, "color": [1, 0.93, 0.85]}, ... ] }
  loc is along the camera's axes (right, up, toward the camera). loc and size are in product radii; power 1 is a moderate key light;
  colors are linear RGB, white when left out. One file serves every photo: for photos shot in different light, change it and render one at a time."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scene_kit as K  # noqa: E402
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from camera_math import load  # noqa: E402
from mathutils import Matrix, Vector  # noqa: E402
from tvc_common import box, photo_lights, result, script_args  # noqa: E402

def prepare(samples=48, bounces=8, clay=False, hide=""):
    """the product alone in the photo's light, no camera yet. Returns what view() needs"""
    col = K.open_product()
    objs = [o for o in col.objects if o.type == "MESH"]
    hide = tuple(filter(None, hide.split(",")))
    for o in objs:
        o.hide_render = bool(hide) and o.name.startswith(hide)
    K.setup_render(samples, 100, 100, bounces=bounces, noise=.02, view="Standard", transparent=True, motion_blur=False)
    if clay:
        K.override_all(K.clay())
    L = photo_lights(K.CFG["root"])
    K.world(tuple(L.get("world_color", (1, 1, 1))), L["world"])
    ctr, rad, _, _ = K.bounds(objs)
    return load(K.CFG["root"] / "cameras.json")[0], L, ctr, rad


def view(n, ready, crop=None, zoom=1.0):
    """set the camera of photo n, the lights around it, and the crop"""
    cams, L, ctr, rad = ready
    if n not in cams:
        sys.exit(f"No solved camera for photo {n}. Available: {', '.join(cams)}")
    c = cams[n]
    W, H = c.size
    d = bpy.data.cameras.new(n)
    d.sensor_fit, d.sensor_width = "HORIZONTAL", 36
    if c.ortho:
        d.type, d.ortho_scale = "ORTHO", W / c.f * K.UNIT
    else:
        d.lens = c.f * 36 / W
    d.shift_x, d.shift_y = (W / 2 - c.c[0]) / W, (c.c[1] - H / 2) / W       # off-center crop: the lens axis is not the middle of the photo
    d.clip_start, d.clip_end = K.mm(1), K.mm(1e6)
    o = K.link(bpy.data.objects.new(n, d))
    o.matrix_world = Matrix(c.blender_matrix(K.UNIT).tolist())
    sc = bpy.context.scene
    sc.camera = o
    for q in [x for x in bpy.data.objects if x.type == "LIGHT"]:
        bpy.data.objects.remove(q)
    X, Y, Z = Vector(c.R[0]), Vector(-c.R[1]), Vector(-c.R[2])
    for i, l in enumerate(L["lights"]):
        q = ctr + (X * l["loc"][0] + Y * l["loc"][1] + Z * l["loc"][2]) * rad
        K.area(f"l{i}", q, ctr, l["size"] * rad, 55 * l["power"] * rad * rad, tuple(l.get("color", (1, 1, 1))))
    r = sc.render
    r.resolution_x, r.resolution_y, r.resolution_percentage = W, H, round(100 * zoom)
    r.use_border = r.use_crop_to_border = bool(crop)
    if crop:
        x0, y0, x1, y1 = box(crop)
        r.border_min_x, r.border_max_x, r.border_min_y, r.border_max_y = x0 / W, x1 / W, 1 - y1 / H, 1 - y0 / H


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--photo", required=True)
    p.add_argument("--box")
    p.add_argument("--zoom", type=float, default=1)
    p.add_argument("--samples", type=int, default=48)
    p.add_argument("--bounces", type=int, default=8)
    p.add_argument("--clay", action="store_true")
    p.add_argument("--hide", default="")
    p.add_argument("--tag", default="")
    a = p.parse_args(script_args())
    ready = prepare(a.samples, a.bounces, a.clay, a.hide)
    out = K.CFG["root"] / "out" / "match"
    out.mkdir(parents=True, exist_ok=True)
    done, r = [], bpy.context.scene.render
    for n in a.photo.split(","):
        view(n, ready, a.box, a.zoom)
        r.filepath = str(out / f"{n}{a.tag}.png")
        bpy.ops.render.render(write_still=True)
        im = bpy.data.images.load(r.filepath)
        al = np.empty(len(im.pixels), np.float32)
        im.pixels.foreach_get(al)
        cover = float((al[3::4] > .5).mean())
        if cover == 0:
            sys.exit(f"Photo {n} came out empty: wrong camera or scale, the product is outside the frame.")
        done.append(f"{n} (product fills {100 * cover:.0f}% of the frame)")
    result(f"rendered {len(done)} views into out/match: {', '.join(done)}")


if __name__ == "__main__":
    main()
