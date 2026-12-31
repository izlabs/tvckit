# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender: the product on a light table by a window, the way a phone sees it. For judging color and finish away from the film's lamps.
python run_blender.py daylight.py -- [--photo photos/phone.jpg] [--az -5] [--el 35] [--lens 26] [--turn 0] [--try label]

Gloss, satin and matte are hard to tell apart in colored studio light, and campaign pictures are retouched: a film was built with a glossy can because three
posters showed one, and the first remark of the owner was that the real can is matte.

--photo  the owner's own photo of the real thing: the picture is saved beside it at the same height. Take the angle from the photo (--az, --el, --turn turns the
         product on the table, --lens 26 is a phone's main camera, 70 its long one)
--try    names of materials, separated by commas, with *: the same view three times, with these materials as gloss, satin and matte. Send it when no photo
         shows the finish: "which of the three is yours?" is answered at once, "is it matte?" often is not
--names  only these objects of the product

Writes out/look/daylight.png, with --photo also daylight-beside.jpg. With --try instead daylight-gloss.png, -satin.png, -matte.png and all three in daylight-three.jpg."""
import argparse
import fnmatch
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
from scene_kit import CFG, Camera, Matrix, Vector, area, bounds, empty, link, material, open_product, radians, setup_render, world  # noqa: E402
from tvc_common import result, script_args  # noqa: E402

FINISH = (("gloss", .12, 1.0, .03), ("satin", .30, .25, .22), ("matte", .44, 0.0, .5))          # roughness of the print, clear coat, its roughness


def dress(m, rough, coat, coat_rough):
    """the finish of a material, whatever feeds these inputs now; color and relief stay"""
    b = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    if b is None:
        return False
    for k, v in (("Roughness", rough), ("Coat Weight", coat), ("Coat Roughness", coat_rough)):
        for l in list(b.inputs[k].links):
            m.node_tree.links.remove(l)
        b.inputs[k].default_value = v
    return True


def side_by_side(files, out, words):
    """in the Python outside, which has the picture tools"""
    code = ("import sys, json; sys.path.insert(0, sys.argv[1])\nimport cv2, numpy as np\nfrom tvc_common import imread, on_white, write_small\nfrom contact_sheet import sheet\n"
            "F, W = json.loads(sys.argv[3]), json.loads(sys.argv[4])\nI = []\n"
            "for f, w in zip(F, W):\n    x = on_white(imread(f, cv2.IMREAD_UNCHANGED)); x = cv2.resize(x, (round(x.shape[1] * 1100 / x.shape[0]), 1100), interpolation=cv2.INTER_AREA)\n"
            "    cv2.putText(x, w, (18, 46), 0, 1.2, (0, 0, 0), 6, cv2.LINE_AA); cv2.putText(x, w, (18, 46), 0, 1.2, (255, 255, 255), 2, cv2.LINE_AA); I.append(x)\n"
            "write_small(sys.argv[2], sheet(I, len(I)))")
    exe = os.environ.get("TVC_PYTHON") or shutil.which("python") or shutil.which("python3")
    r = subprocess.run([exe, "-X", "utf8", "-c", code, str(Path(__file__).resolve().parent), str(out), json.dumps([str(f) for f in files]), json.dumps(words)], capture_output=True, text=True)
    if r.returncode:
        print(f"The pictures are there, only putting them side by side failed: {(r.stderr.strip().splitlines() or ['no message'])[-1]}")
    return r.returncode == 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--photo")
    p.add_argument("--try", dest="three")
    p.add_argument("--names")
    p.add_argument("--az", type=float, default=-5)
    p.add_argument("--el", type=float, default=35)
    p.add_argument("--turn", type=float, default=0)
    p.add_argument("--lens", type=float, default=26, help="in terms of a full-frame camera")
    p.add_argument("--samples", type=int, default=64)
    p.add_argument("--scale", type=float, default=.6)
    a = p.parse_args(script_args())
    root = CFG["root"]
    photo = root / a.photo if a.photo else None
    if photo and not photo.is_file():
        sys.exit(f"No photo {a.photo}")
    product = open_product()
    objs = [o for o in product.objects if o.type == "MESH"]
    if a.names:
        for o in objs:
            o.hide_render = not any(fnmatch.fnmatchcase(o.name, x.strip()) for x in a.names.split(","))
        objs = [o for o in objs if not o.hide_render]
        if not objs:
            sys.exit(f'Nothing in the product is called "{a.names}"')
    mats = sorted({s.material.name for o in objs for s in o.material_slots if s.material})
    pick = [n for n in mats if a.three and any(fnmatch.fnmatchcase(n, x.strip()) for x in a.three.split(","))]
    if a.three and not pick:
        sys.exit(f'No material of the product is called "{a.three}". There are: {", ".join(mats)}')
    h = 1080
    setup_render(a.samples, int(h * a.scale), int(h * 1.25 * a.scale), bounces=8, noise=.03, motion_blur=False)
    world((.20, .21, .215), 1)
    if a.turn:
        hub = empty("hub")
        for o in product.objects:
            if o.parent is None:
                o.parent = hub
        hub.rotation_euler.z = radians(a.turn)
        bpy.context.view_layer.update()
    c, half, lo, _ = bounds(objs)
    size = 2 * half
    me = bpy.data.meshes.new("table")
    s, z = 5 * size, lo.z - 1e-3 * size
    me.from_pydata([(c.x - s, c.y - s, z), (c.x + s, c.y - s, z), (c.x + s, c.y + s, z), (c.x - s, c.y + s, z)], [], [(0, 1, 2, 3)])
    me.materials.append(material("table", (.42, .42, .405), .55))
    link(bpy.data.objects.new("table", me))
    at = lambda x, y, up: c + Matrix.Rotation(radians(a.az), 3, "Z") @ Vector((x * size, y * size, up * size))          # noqa: E731    the window stays left of the camera
    area("window", at(-3.4, .4, 2.4), c, 1.8 * size, size_y=3.4 * size, stops=.5, color=(.97, .98, 1))
    area("room", at(2.8, -2.8, 2.4), c, 2 * size, stops=-1.2, color=(1, .95, .88))
    cam = Camera(a.lens, 45)
    t, d = cam.fit(objs, a.az, a.el, (.12, .10, .88, .90))
    cam.orbit(1, t, a.az, a.el, d)
    sc, out = bpy.context.scene, root / "out" / "look"
    sc.frame_set(1)
    out.mkdir(parents=True, exist_ok=True)

    def shoot(name):
        sc.render.filepath = str(out / f"{name}.png")
        bpy.ops.render.render(write_still=True)
        return out / f"{name}.png"
    if pick:
        made = []
        for name, *how in FINISH:
            done = [n for n in pick if dress(bpy.data.materials[n], *how)]
            made.append(shoot(f"daylight-{name}"))
        if not done:
            sys.exit(f"{', '.join(pick)}: not built on a Principled BSDF, its finish cannot be changed from here")
        side_by_side(made + ([photo] if photo else []), out / "daylight-three.jpg", [n for n, *_ in FINISH] + (["photo"] if photo else []))
        result(f"{', '.join(done)} as gloss, satin and matte by daylight, out/look/daylight-three.jpg")
        return
    one = shoot("daylight")
    if photo:
        side_by_side([photo, one], out / "daylight-beside.jpg", ["photo", "model"])
    result("the product by daylight, out/look/daylight.png" + (", beside the photo in daylight-beside.jpg" if photo else ""))


if __name__ == "__main__":
    main()
