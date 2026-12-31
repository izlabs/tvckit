# SPDX-License-Identifier: GPL-3.0-or-later
"""The product as a grey clay model from angles no photo shows, to find what comparing with the photos cannot find.
python odd_views.py [--hide strap] [--size 420] [--views "0,5 90,5"]

out/odd-views.jpg, two pictures per angle: clay in slanting light (dents, waves, facets, parts of the wrong thickness), and the same with every
face turned the wrong way painted red. Each angle says how far it is from the nearest solved photo camera. "GUESSED" means over 25 degrees away:
that side was made up. Ask for a photo of it, keep it out of the film, or show it briefly and dark. A cup without thickness shows red inside:
fine while nothing looks into it."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from tvc_common import load_project, result, script_args  # noqa: E402

try:
    import bpy
except ImportError:
    bpy = None


def draw(a):
    import scene_kit as K
    from mathutils import Vector
    root = K.CFG["root"]
    col = K.open_product()
    objs = [o for o in col.objects if o.type == "MESH"]
    for o in objs:
        o.hide_render = bool(a['hide']) and o.name.startswith(tuple(a['hide'].split(",")))
    objs = [o for o in objs if not o.hide_render]
    K.setup_render(a['samples'], a['size'], a['size'], bounces=4, noise=.03, view="Standard", transparent=True, motion_blur=False)
    clay = K.clay()
    red = bpy.data.materials.new("sides")
    red.use_nodes = True
    t = red.node_tree
    t.nodes.clear()
    geo, mix, out = (t.nodes.new(q) for q in ("ShaderNodeNewGeometry", "ShaderNodeMixShader", "ShaderNodeOutputMaterial"))
    good, bad = t.nodes.new("ShaderNodeBsdfDiffuse"), t.nodes.new("ShaderNodeEmission")
    good.inputs[0].default_value, bad.inputs[0].default_value = (.45, .5, .55, 1), (1, .02, .02, 1)
    for x, y in ((geo.outputs["Backfacing"], mix.inputs[0]), (good.outputs[0], mix.inputs[1]), (bad.outputs[0], mix.inputs[2]), (mix.outputs[0], out.inputs[0])):
        t.links.new(x, y)
    ctr, rad, lo, hi = K.bounds(objs)
    views = [tuple(float(v) for v in q.split(",")) for q in a['views'].split()]
    seen = []
    if (root / "cameras.json").exists():
        from camera_math import load
        for c in load(root / "cameras.json")[0].values():
            v = np.array(c.C) - np.array(ctr) / K.UNIT if not c.ortho else -np.array(c.R[2])
            seen.append(v / np.linalg.norm(v))
    names, guessed = [], 0
    d = root / "out" / "odd-views"
    d.mkdir(parents=True, exist_ok=True)
    sc = bpy.context.scene
    for i, (az, el) in enumerate(views):
        n = np.array(sph(az, el))
        for q in [x for x in bpy.data.objects if x.type in ("LIGHT", "CAMERA")]:
            bpy.data.objects.remove(q)
        cam = K.Camera(85, 16)
        cam.d.dof.use_dof = False
        cam.orbit(0, ctr, az, el, cam.dist_for(rad * 2.25))
        K.area("rake", ctr + Vector(sph(az + 70, el + 25)) * rad * 5, ctr, rad * .8, stops=.6)
        K.world((1, 1, 1), .16)
        far = min((float(np.degrees(np.arccos(np.clip(n @ s, -1, 1)))) for s in seen), default=None)
        odd = far is not None and far > 25
        guessed += odd
        names.append(f"az {az:.0f} el {el:.0f}" + ("" if far is None else f", GUESSED ({far:.0f} deg from a photo)" if odd else f", {far:.0f} deg from a photo"))
        for k, m in (("clay", clay), ("sides", red)):
            K.override_all(m)
            sc.render.filepath = str(d / f"{i:02d}-{k}.png")
            bpy.ops.render.render(write_still=True)
    back = []
    for o in objs:
        me, e = o.data, {}
        for q in me.polygons:
            for k in q.edge_keys:
                e[k] = e.get(k, 0) + 1
        if me.polygons and all(v == 2 for v in e.values()) and sum(q.center.dot(q.normal) * q.area for q in me.polygons) < 0:
            back.append(o.name)
    if back:
        print("INSIDE OUT, turn the faces around: " + ", ".join(back))
    (d / "views.json").write_text(json.dumps(dict(names=names, guessed=guessed, cameras=len(seen), back=back)), encoding="utf-8")
    result(f"{len(views)} angles")


def sph(az, el):
    """unit vector from the product toward a camera at this angle: 0 is the front (-Y), 90 the right side"""
    az, el = np.radians(az), np.radians(el)
    return np.sin(az) * np.cos(el), -np.cos(az) * np.cos(el), np.sin(el)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--views", default="0,4 45,30 90,4 135,30 180,4 225,30 270,4 315,30 20,75 20,-35")
    p.add_argument("--hide", default="")
    p.add_argument("--size", type=int, default=420)
    p.add_argument("--samples", type=int, default=24)
    a = p.parse_args()
    import cv2
    import run_blender
    from contact_sheet import sheet, tile
    from tvc_common import imread, on_white, write_small
    root = load_project()["root"]
    d = root / "out" / "odd-views"
    if not run_blender.run("odd_views.py", [json.dumps(vars(a))], root):
        sys.exit(1)
    J = json.loads((d / "views.json").read_text(encoding="utf-8"))
    pic = lambda i, k: on_white(imread(d / f"{i:02d}-{k}.png", cv2.IMREAD_UNCHANGED))     # noqa: E731
    T = [tile(np.hstack([pic(i, "clay"), pic(i, "sides")]), n, 640) for i, n in enumerate(J["names"])]
    write_small(root / "out" / "odd-views.jpg", sheet(T, 2), 400)
    red = [n.split(",")[0] for i, n in enumerate(J["names"]) if ((q := pic(i, "sides").astype(int))[..., 2] - q[..., 1] > 90).mean() > .002]
    if red:
        print("red faces at " + "; ".join(red))
    result(f"out/odd-views.jpg: {len(T)} angles, " + (f"{J['guessed']} of them not seen in any photo" if J["cameras"] else "no cameras.json to compare with") + f", red faces in {len(red)}, {len(J['back'])} parts inside out")


if __name__ == "__main__":
    draw(json.loads(script_args()[0])) if bpy else main()
