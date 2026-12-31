# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender: puts the built parts into out/product.blend, swapping only the objects of parts that changed.
python run_blender.py assemble.py -- [--fresh]

Materials live in the project's materials.py: def make(name) returns a Blender material, or None for plain grey.
FILES = ["helper.py", ...] there names other files it reads. A texture edited on disk is picked up by itself.
Objects placed in the product collection by hand or by import_model.py have no part and are left alone.
Meshes with library=True go to the collection "library", which is never rendered itself: shots copy them with scene_kit.place()."""
import argparse
import hashlib
import importlib.util
import json
import pickle
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mesh_tools import corner_uv  # noqa: E402
from tvc_common import load_project, result, script_args, sha, stamp_product, write_new  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--fresh", action="store_true", help="rebuild the file from scratch")
a = p.parse_args(script_args())
cfg = load_project()
root, unit = cfg["root"], cfg["scene_unit_per_mm"]
out = root / "out" / "product.blend"
data = {f.stem: pickle.loads(f.read_bytes()) for f in sorted((root / "out" / "cache").glob("*.pkl"))}
if not data:
    sys.exit("Nothing in out/cache yet, run build_parts.py first.")
if out.exists() and not a.fresh:
    bpy.ops.wm.open_mainfile(filepath=str(out))
    for im in bpy.data.images:          # an image edited on disk replaces the copy packed in the file
        disk = Path(bpy.path.abspath(im.filepath)) if im.source == "FILE" and im.packed_file else None
        if disk and disk.is_file() and disk.read_bytes() != im.packed_file.data:
            im.reload()
            print("texture reread from disk:", disk.name)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.unit_settings.scale_length = 0.001 / unit        # so that every measurement in Blender shows true mm
for d in data.values():
    d["out_key"] += f"@{unit:g}"        # another scene unit means every part must be scaled again


def collection(name):
    c = bpy.data.collections.get(name)
    if not c:
        c = bpy.data.collections.new(name)
        sc.collection.children.link(c)
    return c


def owned():
    return [o for o in bpy.data.objects if o.get("part")]


col, shelf = collection("product"), collection("library")
shelf.hide_render = True


def mats(g):
    return [g["mat"]] if isinstance(g["mat"], str) else list(g["mat"])



# ---- materials: a change in materials.py remakes all materials and leaves the geometry alone
mf = root / "materials.py"
need = {k for d in data.values() for m in d["objects"].values() for k in mats(m)}
maker = None
if mf.exists():
    sys.path.insert(0, str(root))
    spec = importlib.util.spec_from_file_location("project_materials", mf)
    maker = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(maker)
mkey = (hashlib.sha1(mf.read_bytes() + b"".join((root / f).read_bytes() for f in getattr(maker, "FILES", [])) + b"".join(q.read_bytes() for q in sorted((root / "tex").glob("*.json")))).hexdigest()[:16] if maker else "none") + f"@{unit:g}"


def grey(name):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (.35, .35, .35, 1)
    b.inputs["Roughness"].default_value = .55
    return m


new_mats, missing = [], []
for n in sorted(need):
    old = bpy.data.materials.get(n)
    if old and old.get("key") == mkey:
        continue
    if old:
        old.name = n + ".old"
    m = maker.make(n) if maker else None
    if m is None:
        missing.append(n)
        m = grey(n)
    m.name = n
    m["key"] = "" if maker and n in missing else mkey       # a stand-in is remade, and warned about, until materials.py makes it
    m.use_fake_user = True
    if old:
        old.user_remap(m)
        bpy.data.materials.remove(old)
    new_mats.append(n)


def add(part, name, g, key):
    v = (g["v"] * unit).astype(np.float32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(v))
    me.vertices.foreach_set("co", v.ravel())
    idx = np.concatenate([q.ravel() for q in g["f"]]).astype(np.int32)
    size = np.concatenate([np.full(len(q), q.shape[1]) for q in g["f"]])
    me.loops.add(len(idx))
    me.loops.foreach_set("vertex_index", idx)
    me.polygons.add(len(size))
    me.polygons.foreach_set("loop_start", np.r_[0, np.cumsum(size)[:-1]].astype(np.int32))
    me.update(calc_edges=True)
    if g.get("uvc") is not None:
        if len(g["uvc"]) != len(idx):
            sys.exit(f"{part}.{name}: uvc has {len(g['uvc'])} rows, the faces have {len(idx)} corners")
        me.uv_layers.new(name="uv").data.foreach_set("uv", np.asarray(g["uvc"], np.float32).ravel())
    elif g.get("uv") is not None:
        me.uv_layers.new(name="uv").data.foreach_set("uv", corner_uv(g).astype(np.float32).ravel())
    for k, x in (g.get("attr") or {}).items():
        x = np.asarray(x, np.float32)
        if len(x) != len(v):
            sys.exit(f"{part}.{name}: attribute {k} has {len(x)} values for {len(v)} vertices")
        kind, field = ("FLOAT", "value") if x.ndim == 1 else ("FLOAT_VECTOR", "vector")
        me.attributes.new(k, kind, "POINT").data.foreach_set(field, x.ravel())
    for k in mats(g):
        me.materials.append(bpy.data.materials[k])
    if g.get("mi") is not None:
        me.polygons.foreach_set("material_index", np.asarray(g["mi"], np.int32))
    bad = me.validate()
    me.shade_smooth() if g.get("smooth", True) else me.shade_flat()
    if g.get("sharp"):
        me.set_sharp_from_angle(angle=np.radians(g["sharp"]))
    o = bpy.data.objects.new(name, me)
    (shelf if g.get("library") else col).objects.link(o)
    o.hide_render = bool(g.get("library"))
    if g.get("solidify"):
        s = o.modifiers.new("thickness", "SOLIDIFY")
        s.thickness, s.offset = g["solidify"] * unit, -1
    if g.get("bevel"):
        s = o.modifiers.new("bevel", "BEVEL")
        s.width, s.segments, s.limit_method, s.angle_limit, s.harden_normals = g["bevel"][0] * unit, g["bevel"][1], "ANGLE", np.radians(40), True
    if g.get("subsurf"):
        s = o.modifiers.new("subsurf", "SUBSURF")
        s.levels = s.render_levels = g["subsurf"]
    o["part"], o["key"] = part, key
    return bad


names = [n for d in data.values() for n in d["objects"]]
twice = sorted({n for n in names if names.count(n) > 1})
if twice:
    sys.exit(f"Object names used by two parts: {', '.join(twice)}")
dropped = [o.name for o in owned() if o.name not in data.get(o["part"], {"objects": ()})["objects"]]
for n in dropped:           # its part file is gone, renamed, or no longer makes it
    bpy.data.objects.remove(bpy.data.objects[n])
swapped, kept, broken = [], [], []
for part, d in data.items():
    mine = [o for o in owned() if o["part"] == part]
    if mine and all(o.get("key") == d["out_key"] for o in mine) and {o.name for o in mine} == set(d["objects"]):
        kept.append(part)
        continue
    for o in mine:
        me = o.data
        bpy.data.objects.remove(o)
        if me.users == 0:
            bpy.data.meshes.remove(me)
    for name, g in d["objects"].items():
        if name in bpy.data.objects:
            sys.exit(f"{name} already exists in product.blend and belongs to no part. Rename one of the two.")
        if add(part, name, g, d["out_key"]):
            broken.append(f"{part}.{name}")
    swapped.append(part)
gone = [n for n in dropped if n not in names]
bpy.data.orphans_purge(do_recursive=True)
bad_img = [i.name for i in bpy.data.images if i.source == "FILE" and not i.packed_file and not i.has_data and not Path(bpy.path.abspath(i.filepath)).exists()]
for b in broken:
    print("WARNING: Blender had to repair broken meshes in", b)
if maker and missing:
    print("WARNING: materials.py does not make these materials, using grey:", ", ".join(missing))
if bad_img:
    sys.exit(f"Missing texture files: {', '.join(bad_img)}")
try:
    bpy.ops.file.pack_all()
except RuntimeError as e:
    sys.exit(f"Could not pack textures into the file: {e}")
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=False)
stamp_product(root)
came = ["materials.py", *getattr(maker, "FILES", [])] + [q.relative_to(root).as_posix() for q in (root / "tex").glob("*.json")] if maker else []
for i in bpy.data.images:                       # the pictures are packed into the file, so a corrected label on disk would go unnoticed
    q = Path(bpy.path.abspath(i.filepath)).resolve() if i.source == "FILE" and i.filepath else None
    if q and q.is_file() and q.is_relative_to(root.resolve()):
        came.append(q.relative_to(root.resolve()).as_posix())
write_new(root / "out" / "product-from.json", json.dumps(dict(files={q: sha(root / q) for q in sorted(set(came))})))
dg = bpy.context.evaluated_depsgraph_get()
tri = sum(len(o.evaluated_get(dg).data.loop_triangles) or len(o.evaluated_get(dg).data.polygons) for o in col.objects)
result(f"{out.name}: {len(col.objects)} objects, about {tri} faces" + (f", {len(shelf.objects)} in the library" if len(shelf.objects) else "") + f"; swapped parts: {', '.join(swapped) or 'none'}, kept {len(kept)}, remade {len(new_mats)} materials" + (f"; removed {', '.join(gone)}, no part makes them any more" if gone else ""))
