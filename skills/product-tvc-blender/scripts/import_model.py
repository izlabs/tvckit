# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender: brings a finished 3D model into out/product.blend, so the work can start at the idea (step 5).
python run_blender.py import_model.py -- model.glb --height 120 [--width 80] [--rot 0,0,90]

Reads .blend .glb .gltf .fbx .obj .stl .ply .usd .usdz. The product must end up upright with its front toward -y; turn it with --rot (degrees
around x, y, z). --height or --width is one real measurement in mm; without it the size stored in the file is trusted. The model is
centered at x = y = 0 and stands on z = 0. Materials come along as they are; names stay, so shots.py can use product.objects["name"].
Running it again replaces the earlier import. Parts added later with build_parts.py and assemble.py sit next to it.
Use only models the user made, bought or is allowed to use. Only tried on a sample object so far."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Euler, Matrix  # noqa: E402
from tvc_common import load_project, result, script_args, stamp_product  # noqa: E402

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("model")
p.add_argument("--height", type=float)
p.add_argument("--width", type=float)
p.add_argument("--rot", default="0,0,0")
a = p.parse_args(script_args())
cfg = load_project()
src, out = Path(a.model).resolve(), cfg["root"] / "out" / "product.blend"
if not src.exists():
    sys.exit(f"No file {src}")
if out.exists():
    bpy.ops.wm.open_mainfile(filepath=str(out))
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.scale_length = 0.001 / cfg["scene_unit_per_mm"]
col = bpy.data.collections.get("product")
if not col:
    col = bpy.data.collections.new("product")
    sc.collection.children.link(col)
for o in [o for o in col.objects if o.get("imported")]:
    bpy.data.objects.remove(o)
bpy.data.orphans_purge(do_recursive=True)

old, kind = set(bpy.data.objects), src.suffix.lower()
if kind == ".blend":
    with bpy.data.libraries.load(str(src)) as (there, here):
        here.objects = there.objects
    for o in here.objects:
        sc.collection.objects.link(o)
elif kind in (".glb", ".gltf"):
    bpy.ops.import_scene.gltf(filepath=str(src))
elif kind == ".fbx":
    bpy.ops.wm.fbx_import(filepath=str(src))
elif kind in (".obj", ".stl", ".ply"):
    getattr(bpy.ops.wm, kind[1:] + "_import")(filepath=str(src))
elif kind.startswith(".usd"):
    bpy.ops.wm.usd_import(filepath=str(src))
else:
    sys.exit(f"Cannot read {kind} files")
bpy.context.view_layer.update()
dg = bpy.context.evaluated_depsgraph_get()
new, made = [o for o in bpy.data.objects if o not in old], []
R = Euler(np.radians([float(x) for x in a.rot.split(",")])).to_matrix().to_4x4()
for o in new:
    if o.type not in ("MESH", "CURVE", "SURFACE", "FONT") or o.hide_render:
        continue
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg)
    if not me or not len(me.polygons):
        continue
    M = R @ o.matrix_world
    me.transform(M)
    if M.determinant() < 0:
        me.flip_normals()
    made.append((o.name, me))
if not made:
    sys.exit("The file holds no surfaces")
for o in new:
    bpy.data.objects.remove(o)
P = [np.empty(len(me.vertices) * 3, np.float32) for _, me in made]
for v, (_, me) in zip(P, made):
    me.vertices.foreach_get("co", v)
P = np.concatenate(P).reshape(-1, 3)
lo, hi = P.min(0), P.max(0)
size = np.maximum(hi - lo, 1e-9)
s = a.height / size[2] if a.height else a.width / size[0] if a.width else 1000.0        # file units to mm; files are read in meters
T = Matrix.Scale(s * cfg["scene_unit_per_mm"], 4) @ Matrix.Translation((-(lo[0] + hi[0]) / 2, -(lo[1] + hi[1]) / 2, -lo[2]))
for n, me in made:
    me.transform(T)
    o = bpy.data.objects.new(n, me)
    o["imported"] = src.name
    col.objects.link(o)
bpy.data.orphans_purge(do_recursive=True)
miss = [i.name for i in bpy.data.images if i.source == "FILE" and not i.packed_file and not Path(bpy.path.abspath(i.filepath)).exists()]
if miss:
    print("WARNING: textures not found, they will show as pink:", ", ".join(miss))
for i in bpy.data.images:
    if i.source == "FILE" and not i.packed_file and i.name not in miss:
        i.pack()
bare = [n for n, me in made if not any(me.materials)]
if bare:
    print("WARNING: no material on:", ", ".join(bare[:20]))
out.parent.mkdir(exist_ok=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=False)
stamp_product(cfg["root"])
w, d, h = size * s
result(f"imported {len(made)} objects, {sum(len(me.polygons) for _, me in made)} faces, {w:.1f} x {d:.1f} x {h:.1f} mm (width, depth, height)" + ("" if a.height or a.width else "; the size comes from the file, check it") + f": {', '.join(n for n, _ in made[:12])}")
