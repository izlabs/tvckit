# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene-building kit for Blender: render settings, camera, lights, backdrop, keyframes, per-ray environments.
Use it in the project's shots.py:  from scene_kit import *
Positions are in Blender units (meters by default); mm(12) turns 12 mm into Blender units."""
import math
import sys
from math import cos, pi, radians, sin  # noqa: F401
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bpy  # noqa: E402
import numpy as np  # noqa: E402
from mathutils import Matrix, Quaternion, Vector  # noqa: E402
from tvc_common import load_project, stale  # noqa: E402

CFG = load_project()
UNIT = CFG["scene_unit_per_mm"]


def mm(x):
    return x * UNIT


def srgb(*c):
    """sRGB color (0-255 or '#rrggbb') to the linear color Blender expects"""
    if len(c) == 1:
        h = c[0].lstrip("#")
        c = [int(h[i:i + 2], 16) for i in (0, 2, 4)]
    c = [x / 255 for x in c]
    return tuple(x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c) + (1.0,)


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3 - 2 * t)


def ramp(f, a, b):
    """0 before frame a, 1 after frame b, eased at both ends"""
    return ease((f - a) / (b - a))


# ---- render settings
def use_gpu():
    pr = bpy.context.preferences.addons["cycles"].preferences if "cycles" in bpy.context.preferences.addons else None
    if pr is None:
        bpy.ops.preferences.addon_enable(module="cycles")
        pr = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA", "HIP", "METAL", "ONEAPI"):
        try:
            pr.compute_device_type = kind
        except TypeError:
            continue
        pr.get_devices()
        dev = [d for d in pr.devices if d.type == kind]
        if dev:
            for d in pr.devices:
                d.use = d.type == kind
            bpy.context.scene.cycles.device = "GPU"
            told("Cycles renders on " + ", ".join(sorted({d.name for d in dev})) + f" ({kind})")
            return kind
    bpy.context.scene.cycles.device = "CPU"
    told("Cycles found no usable graphics card and renders on the CPU, ten or more times slower")
    return "CPU"


_said = set()


def told(text):
    """print a line once per run"""
    if text not in _said:
        _said.add(text)
        print(text, flush=True)


def setup_render(samples, width, height, bounces=4, noise=.06, look=None, view=None, transparent=False, motion_blur=True, light_tree=True, seed=0):
    """Defaults are fast settings proven on leather, fabric and rubber: noise threshold .06, 4 bounces (2 diffuse, 2 glossy).
    Gems, glass, liquids: bounces=8 or more, noise=.02. light_tree=False is worth a try when brightness jumps between frames while lights move, see pitfalls.md."""
    sc, view = bpy.context.scene, view or CFG["view"]
    r, c = sc.render, sc.cycles
    r.engine = "CYCLES"
    dev = use_gpu()
    c.samples, c.use_adaptive_sampling, c.adaptive_threshold = samples, True, noise
    c.seed, c.use_animated_seed, c.use_light_tree = seed, False, light_tree        # one fixed noise pattern: what is left of it does not crawl
    c.max_bounces = bounces
    c.diffuse_bounces, c.glossy_bounces = (2, 2) if bounces <= 4 else (3, max(4, bounces // 2))
    c.transmission_bounces, c.transparent_max_bounces = bounces, max(8, bounces)
    c.sample_clamp_indirect = 10
    c.caustics_reflective = c.caustics_refractive = False
    c.use_denoising, c.denoiser = True, "OPENIMAGEDENOISE"
    if dev != "CPU":
        c.denoising_use_gpu = True
    r.use_persistent_data = bpy.app.version != (5, 3, 0)        # 5.3.0 can keep outdated materials and volumes between frames
    if bpy.app.version == (5, 3, 0):
        told("Blender 5.3.0 has a fault with kept scene data, so every frame loads from scratch. Update to 5.3.1 to render faster")
    r.resolution_x, r.resolution_y, r.resolution_percentage = width, height, 100
    r.fps = CFG["fps"]
    r.film_transparent = transparent
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA" if transparent else "RGB"
    r.image_settings.color_depth = "16" if not transparent else "8"
    r.image_settings.compression = 30
    r.use_motion_blur, r.motion_blur_shutter = motion_blur, .5
    sc.view_settings.view_transform = view
    sc.view_settings.look = (look or CFG["look"]) if view == "AgX" else "None"
    return dev


def draft_look():
    """Workbench instead of Cycles: no light, no gloss, no blur, but shapes, crops, scale, lettering and movement for the whole film in a minute or two"""
    sc = bpy.context.scene
    sc.render.engine = "BLENDER_WORKBENCH"
    s = sc.display.shading
    s.light, s.color_type, s.show_cavity, s.show_shadows = "STUDIO", "TEXTURE", True, False
    sc.display.render_aa = "8"
    sc.render.image_settings.color_depth = "8"
    sc.view_settings.view_transform, sc.view_settings.look = "Standard", "None"
    for m in bpy.data.materials:                # Workbench does not read the nodes, only this color, or the picture in the active node
        N = m.node_tree.nodes if m.node_tree else ()
        b = next((n for n in N if n.type in ("BSDF_PRINCIPLED", "EMISSION")), None)
        if b:
            m.diffuse_color = (*b.inputs[0].default_value[:3], 1)
        t = next((n for n in N if n.type == "TEX_IMAGE" and n.image and n.image.colorspace_settings.name != "Non-Color" and (not n.inputs[0].is_linked or n.inputs[0].links[0].from_node.type == "UVMAP")), None)
        if "print" in m:
            t = N.new("ShaderNodeTexImage")
            t.image = bpy.data.images.load(str(CFG["root"] / m["print"]), check_existing=True)
        if t:
            N.active = t


def open_product():
    f = CFG["root"] / "out" / "product.blend"
    if not f.exists():
        sys.exit("No out/product.blend yet, run build_parts.py and then assemble.py.")
    if old := stale(CFG["root"], CFG["root"] / "out" / "product-from.json"):
        sys.exit(f"{', '.join(old)} changed after out/product.blend was put together: run assemble.py first, or the picture shows the old material or label")
    bpy.ops.wm.open_mainfile(filepath=str(f))
    return bpy.data.collections["product"]


def library():
    """{name: object} of the parts made with library=True; they are never rendered themselves"""
    return {o.name: o for o in bpy.data.collections["library"].objects} if "library" in bpy.data.collections else {}


_maker = []


def stored(name):
    """the material of this name from the project's materials.py, for things made in a shot. product.blend holds only what a part wears, so asking bpy.data for
    any other name gives nothing, and what should wear it comes out grey without a word"""
    m = bpy.data.materials.get(name)
    if m:
        return m
    if not _maker:
        import importlib.util
        f = CFG["root"] / "materials.py"
        if not f.exists():
            sys.exit(f'No material "{name}": the project has no materials.py')
        sys.path.insert(0, str(CFG["root"]))
        spec = importlib.util.spec_from_file_location("project_materials", f)
        _maker.append(importlib.util.module_from_spec(spec))
        spec.loader.exec_module(_maker[0])
    m = _maker[0].make(name)
    if m is None:
        sys.exit(f'materials.py does not make a material called "{name}"')
    m.name = name
    return m


def px_per_mm(depth, lens, width=None):
    """how many pixels of the final film a millimeter gets at this distance from the camera (Blender units). Detail under 2 pixels turns into
    noise or is wiped out by the denoiser: make it roughness instead of shape"""
    return (width or CFG["size"][0]) / (depth / UNIT * 36 / lens)


def place(src, name, loc=(0, 0, 0), rot=None, scale=None, parent=None):
    """a copy of a library object that shares its mesh, so a hundred of them cost the memory of one. rot: Euler angles or a quaternion (w, x, y, z)"""
    o = link(src.copy())
    o.name, o.hide_render, o.location, o.parent = name, False, loc, parent
    for k in ("part", "key"):
        o.pop(k, None)
    if rot is not None:
        if len(rot) == 4:
            o.rotation_mode, o.rotation_quaternion = "QUATERNION", rot
        else:
            o.rotation_euler = rot
    if scale is not None:
        o.scale = (scale,) * 3 if isinstance(scale, (int, float)) else scale
    return o


def pile_up(file="pile.npz", parent=None, name="pile"):
    """the heap in pile.npz, as copies of the library parts; parent it to the container's carrier so both move together.
    Every shot that shows the heap calls this, so the heap never changes at a cut. Returns what pile_at() needs. The file holds, for n pieces at t moments:
    name (n) of the library part, scale (n), mid (n, 3) the middle of the part in mm, loc (t, n, 3) where that middle lies in mm, quat (t, n, 4), fps moments per second."""
    z = dict(np.load(CFG["root"] / file))
    lib = library()
    z["objects"] = [place(lib[str(n)], f"{name}_{i:03d}_{n}", scale=float(k), parent=parent) for i, (n, k) in enumerate(zip(z["name"], z["scale"]))]
    pile_at(z, 0)
    return z


def pile_at(z, seconds):
    """put the heap where the simulation had it, seconds after the container began to move; call it in frame() and in build() at each motion key.
    Places are measured in the container's resting frame: with a parent that already carries the container's own motion, the places in the file must not
    contain that motion, or the heap moves twice."""
    f = min(max(seconds * float(z["fps"]), 0), len(z["loc"]) - 1)
    i = int(f)
    j, t = min(i + 1, len(z["loc"]) - 1), f - i
    for k, o in enumerate(z["objects"]):
        q = Quaternion(z["quat"][i, k]).slerp(Quaternion(z["quat"][j, k]), t)
        if o.rotation_mode == "QUATERNION":
            q.make_compatible(o.rotation_quaternion)
        o.rotation_mode, o.rotation_quaternion = "QUATERNION", q
        o.location = Vector(((1 - t) * z["loc"][i, k] + t * z["loc"][j, k]) * UNIT) - q @ Vector(z["mid"][k] * float(z["scale"][k]) * UNIT)


def points(objs, most=200000):
    """vertices of the objects with modifiers applied, in world space, Blender units"""
    bpy.context.view_layer.update()
    dg, out = bpy.context.evaluated_depsgraph_get(), []
    for o in objs:
        if o.type != "MESH":
            continue
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        v = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", v)
        ev.to_mesh_clear()
        M = np.array(ev.matrix_world)
        out.append(v.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3])
    P = np.concatenate(out)
    return P[::max(len(P) // most, 1)]


def seat(objs, onto, direction=(0, 0, -1), reach=None, margin=.02, steps=24):
    """Move objs together along direction until they just touch onto, and stop margin mm before. Returns the distance moved, mm.
    Typed resting heights are always a little wrong, and an object that touches at one vertex can still be cut by a face; this tests faces
    against faces. A step (reach / steps) must be shorter than the thinnest wall in the way. Run check_scene.py --seat afterwards."""
    from check_collisions import Geo, inside_depth
    from mathutils.bvhtree import BVHTree
    objs, onto = ([x] if hasattr(x, "matrix_world") else list(x) for x in (objs, onto))
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    A, B = [Geo(o, dg) for o in objs], [Geo(o, dg) for o in onto]
    d = np.array(Vector(direction).normalized())

    def joined(G):
        n = np.cumsum([0] + [len(g.v) for g in G])
        return np.concatenate([g.v for g in G]), np.concatenate([g.t + k for g, k in zip(G, n)])
    va, ta = joined(A)
    vb, tb = joined(B)
    far = mm(reach) if reach else float((vb @ d).max() - (va @ d).min())
    if far <= 0:
        sys.exit("seat: the support does not lie in that direction")
    size = float(np.ptp(va @ d))
    if any(inside_depth(x, y, 400) > 0 and not x.tree.overlap(y.tree) for x in A for y in B):
        sys.exit("seat: the object starts completely inside the support, so it would never meet it. Start outside")
    lo, hi = np.minimum(va.min(0), (va + d * far).min(0)), np.maximum(va.max(0), (va + d * far).max(0))      # the space it sweeps
    c = vb[tb]
    tb = tb[((c.max(1) >= lo - size) & (c.min(1) <= hi + size)).all(1)]
    if not len(tb):
        sys.exit("seat: nothing lies in the way")
    turn = len(ta) > len(tb)                    # rebuild the smaller of the two at every step
    fixed = BVHTree.FromPolygons((va if turn else vb).tolist(), (ta if turn else tb).tolist())

    def hits(x):
        return bool(fixed.overlap(BVHTree.FromPolygons((vb - d * x if turn else va + d * x).tolist(), (tb if turn else ta).tolist())))
    a, h = 0.0, far / steps
    while hits(a):                              # already cutting: back out first
        a -= h
        if a < -4 * size - far:
            sys.exit("seat: could not get clear of the support")
    b = a + h
    while not hits(b):
        a, b = b, b + h
        if a > far:
            sys.exit(f"seat: nothing met within {far / UNIT:.1f} mm")
    while b - a > mm(.001):
        m = (a + b) / 2
        a, b = (a, m) if hits(m) else (m, b)
    x = a - mm(margin)
    for o in objs:
        if o.parent not in objs:
            o.matrix_world = Matrix.Translation(Vector(d * x)) @ o.matrix_world
    bpy.context.view_layer.update()
    return x / UNIT


def surface_heights(support, xy, frames, frame=None):
    """Height (mm) of a moving or bending surface under each point xy (mm) on each frame, as an array frames x points; NaN where nothing is below.
    Whatever rests on something that moves takes its height from here, never from a copied formula; feed it to motion_kit.ride through np.interp
    so that loose things are also thrown up. frame: a function to call after frame_set, when the film places things in frame()."""
    sc = bpy.context.scene
    was, xy = sc.frame_current, np.atleast_2d(np.asarray(xy, float))
    H = np.full((len(frames), len(xy)), np.nan)
    for i, f in enumerate(frames):
        sc.frame_set(int(f), subframe=float(f) % 1)
        if frame:
            frame(f)
        ev = support.evaluated_get(bpy.context.evaluated_depsgraph_get())
        M, I = ev.matrix_world, ev.matrix_world.inverted()
        top = max((M @ Vector(c)).z for c in ev.bound_box) + mm(1)
        down = (I.to_3x3() @ Vector((0, 0, -1))).normalized()
        for j, (x, y) in enumerate(xy):
            hit = ev.ray_cast(I @ Vector((mm(x), mm(y), top)), down)
            if hit[0]:
                H[i, j] = (M @ hit[1]).z / UNIT
    sc.frame_set(was)
    return H


def save_motion(o, path, first, last, sub=2):
    """Write a simulated or deforming mesh to a file, sub samples per frame, so that every still, preview and final render shows the very folds
    that were approved; a simulation baked again can fold differently. Run it once in a script of its own, then use play_motion() in build()."""
    import struct
    off = [m for m in o.modifiers if m.type in ("SOLIDIFY", "SUBSURF", "BEVEL") and m.show_viewport]
    for m in off:
        m.show_viewport = False         # they change the number of vertices and are applied live later
    sc, S = bpy.context.scene, []
    for k in range((last - first) * sub + 1):
        sc.frame_set(first + k // sub, subframe=(k % sub) / sub)
        me = o.evaluated_get(bpy.context.evaluated_depsgraph_get()).data
        v = np.empty(len(me.vertices) * 3, np.float32)
        me.vertices.foreach_get("co", v)
        S.append(v)
    for m in off:
        m.show_viewport = True
    f = CFG["root"] / path
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_bytes(struct.pack("<12siiffi", b"POINTCACHE2\0", 1, len(S[0]) // 3, first, 1 / sub, len(S)) + np.concatenate(S).astype("<f4").tobytes())
    return len(S)


def play_motion(o, path, first, sub=2):
    """play back what save_motion() wrote on the same mesh, without any simulation. Name the file in FILES of shots.py"""
    import struct
    f = CFG["root"] / path
    n = struct.unpack("<12siiffi", f.read_bytes()[:32])[2]
    if n != len(o.data.vertices):
        sys.exit(f"{path} holds {n} vertices, {o.name} has {len(o.data.vertices)}: it was recorded from another version of the mesh")
    for m in [m for m in o.modifiers if m.type in ("CLOTH", "SOFT_BODY")]:
        o.modifiers.remove(m)
    m = o.modifiers.new("motion", "MESH_CACHE")
    m.cache_format, m.filepath, m.interpolation = "PC2", str(f), "LINEAR"
    m.frame_start, m.frame_scale = first, sub
    o.modifiers.move(len(o.modifiers) - 1, 0)       # an animated shape goes first, before thickness and smoothing
    return m


def bounds(objs):
    """center and half diagonal of the bounding box, with modifiers applied"""
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    P = np.array([(o.matrix_world @ Vector(c))[:] for o in objs if o.type == "MESH" for c in o.evaluated_get(dg).bound_box])
    lo, hi = P.min(0), P.max(0)
    return Vector((lo + hi) / 2), float(np.linalg.norm(hi - lo) / 2), Vector(lo), Vector(hi)


# ---- objects, keyframes
def link(o):
    bpy.context.scene.collection.objects.link(o)
    return o


def empty(name, parent=None, loc=(0, 0, 0)):
    o = link(bpy.data.objects.new(name, None))
    o.parent, o.location = parent, loc
    return o


def key(o, f, loc=None, rot=None, scale=None, quat=None):
    """quat (w, x, y, z): a quaternion and its negative are the same pose, but Blender blends the four numbers, so a change of sign between two
    keys makes the object whirl, or blur backwards. This keeps the sign of the key before"""
    if quat is not None:
        q = Quaternion(quat)
        if o.rotation_mode == "QUATERNION" and o.animation_data and o.animation_data.action:
            q.make_compatible(o.rotation_quaternion)
        o.rotation_mode, o.rotation_quaternion = "QUATERNION", q
        o.keyframe_insert("rotation_quaternion", frame=f)
    for attr, v in (("location", loc), ("rotation_euler", rot), ("scale", scale)):
        if v is not None:
            setattr(o, attr, v)
            o.keyframe_insert(attr, frame=f)


def fcurves():
    """every animation curve in the file (since Blender 5 they live in layers, strips and channelbags)"""
    for a in bpy.data.actions:
        for layer in a.layers:
            for strip in layer.strips:
                for bag in strip.channelbags:
                    yield from bag.fcurves


def pad_motion(first, last):
    """Motion blur looks a quarter frame before and after each frame. A move keyed only from the first to the last frame of a shot stands
    still there, so exactly those two frames, the ones at the cut, come out sharp. This adds one key before and one after, at the same speed.
    render_shots.py calls it for every shot."""
    n = 0
    for c in fcurves():
        K = c.keyframe_points
        if len(K) < 2 or c.data_path.split(".")[-1].startswith("hide"):
            continue
        for edge, inward in ((first, 1), (last, -1)):
            x = [k.co.x for k in K]
            i = next((i for i, q in enumerate(x) if abs(q - edge) < 1e-3), None)
            if i is None or any((q - edge) * inward < -1e-3 for q in x):
                continue
            v, w = c.evaluate(edge), c.evaluate(edge + inward)
            if abs(v - w) < 1e-9 or K[i if inward > 0 else i - 1].interpolation == "CONSTANT":
                continue
            K[i].handle_left_type = K[i].handle_right_type = "FREE"         # the new neighbor must not bend the move itself
            K.insert(edge - inward, 2 * v - w).interpolation = "LINEAR"
            if inward < 0:
                next(k for k in K if abs(k.co.x - edge) < 1e-3).interpolation = "LINEAR"
            n += 1
    return n


def aim(frm, to):
    return (Vector(to) - Vector(frm)).to_track_quat("-Z", "Y")


# ---- camera
class Camera:
    """A camera set by position and target; focus always sits on the plane through the focus point."""

    def __init__(s, lens=85, fstop=11, name="cam"):
        d = bpy.data.cameras.new(name)
        d.sensor_fit, d.sensor_width, d.lens = "HORIZONTAL", 36, lens        # 36 mm is the frame's width, in vertical films too
        d.clip_start, d.clip_end = mm(5), mm(200000)
        d.dof.use_dof = True
        # the f-number refers to real size: when the scene is not in meters it must be converted for the blur to stay right
        d.dof.aperture_fstop = fstop * (0.001 / UNIT)
        s.d, s.o, s.arc = d, link(bpy.data.objects.new(name, d)), None
        bpy.context.scene.camera = s.o

    def at(s, f, pos, target, focus=None, roll=0):
        s.arc = None
        q = aim(pos, target)
        e = (q.to_matrix() @ Matrix.Rotation(radians(roll), 3, "Z")).to_euler("XYZ", s.o.rotation_euler)
        key(s.o, f, pos, e)
        s.d.dof.focus_distance = max((Vector(focus or target) - Vector(pos)).dot(q @ Vector((0, 0, -1))), mm(1))
        s.d.dof.keyframe_insert("focus_distance", frame=f)

    def orbit(s, f, target, az, el, dist, focus=None, roll=0, curve=ease):
        """az 0 = front (camera at -y), 90 = from the right; the same convention as the product photos.
        From the previous orbit call to this one the camera follows the arc, keyed on every frame (two keys alone would cut across
        the circle). It starts and stops softly; to pass through a middle point without stopping use path().
        The distance changes by the same percentage per frame: in even steps a push-in would lunge forward at its end."""
        new, old = np.array([*target, az, el, dist, *(target if focus is None else focus), roll], float), s.arc
        for g in range(old[0] + 1, f + 1) if old and old[0] < f else (f,):
            v = new
            if g < f:
                k = curve((g - old[0]) / (f - old[0]))
                v = old[1] + (new - old[1]) * k
                v[5] = old[1][5] * (new[5] / old[1][5]) ** k
            a, e = radians(v[3]), radians(v[4])
            s.at(g, Vector(v[:3]) + Vector((sin(a) * cos(e), -cos(a) * cos(e), sin(e))) * v[5], Vector(v[:3]), Vector(v[6:9]), v[9])
        s.arc = (f, new)

    def path(s, keys, focus=None):
        """One move through several framings without stopping at each: keys are (frame, target, az, el, dist) or (..., dist, roll).
        Every value rises or falls evenly between two keys and never swings past one."""
        F = [k[0] for k in keys]
        if len(F) < 2 or sorted(set(F)) != F:
            sys.exit("Camera.path needs at least two keys in the order of their frames")
        V = np.array([[*k[1], k[2], k[3], np.log(k[4]), k[5] if len(k) > 5 else 0] for k in keys], float)
        h = np.diff(F).astype(float)
        p, m = np.diff(V, axis=0) / h[:, None], np.zeros_like(V)
        for i in range(1, len(F) - 1):
            a, b = p[i - 1], p[i]
            m[i] = np.where(a * b > 0, 2 * a * b / np.where(a + b == 0, 1, a + b), 0)
        for g in range(F[0], F[-1] + 1):
            i = min(int(np.searchsorted(F, g, "right")) - 1, len(h) - 1)
            t = (g - F[i]) / h[i]
            v = V[i] + (V[i + 1] - V[i]) * t * t * (3 - 2 * t) + h[i] * t * (1 - t) * ((1 - t) * m[i] - t * m[i + 1])
            a, e = radians(v[3]), radians(v[4])
            s.at(g, Vector(v[:3]) + Vector((sin(a) * cos(e), -cos(a) * cos(e), sin(e))) * math.exp(v[5]), Vector(v[:3]), focus, v[6])

    def fit(s, objs, az, el, safe=(.05, .05, .95, .95)):
        """(target, distance) at which everything in objs just fits inside safe = left, bottom, right, top as fractions of the frame, seen from az, el.
        Works for any format. For orbit(): t, d = cam.fit(product.objects, 20, 10); cam.orbit(0, t, 20, 10, d)"""
        P = points(objs)
        c = np.array([v[:] for v in s.d.view_frame(scene=bpy.context.scene)])
        w = c[:, :2] / -c[:, 2:]
        lo, hi = w.min(0), w.max(0)
        a, e = radians(az), radians(el)
        fwd = np.array([-sin(a) * cos(e), cos(a) * cos(e), -sin(e)])
        right = np.array([cos(a), sin(a), 0.0])
        up = np.cross(right, fwd)
        z, room = P @ fwd, []
        for q, i in ((P @ right, 0), (P @ up, 1)):
            L, R = lo[i] + safe[i] * (hi[i] - lo[i]), lo[i] + safe[i + 2] * (hi[i] - lo[i])
            room.append((L, R, (q - L * z).min(), (q - R * z).max()))
        depth = min((A - B) / (R - L) for L, R, A, B in room)           # how far forward the camera may stand
        at = [((B + R * depth) + (A + L * depth)) / 2 for L, R, A, B in room]
        pos = right * at[0] + up * at[1] + fwd * depth
        dist = float((z.min() + z.max()) / 2 - depth)
        return Vector(pos + fwd * dist), dist

    def behind(s, depth, u=.5, v=.5, spare=1.15):
        """(center, width) of a panel that fills the picture at this distance, for scenery(). u, v: where its middle sits, from the bottom left"""
        W, H = CFG["size"]
        w = depth * s.d.sensor_width / s.d.lens
        bpy.context.view_layer.update()
        return s.o.matrix_world @ Vector(((u - .5) * w, (v - .5) * w * H / W, -depth)), w * spare

    def dist_for(s, width):
        """distance at which the frame is exactly width wide at the object"""
        return width * s.d.lens / s.d.sensor_width


# ---- lights and backdrop
def power_for(distance, stops=0.0, size=0.0, size_y=None):
    """watts of an area lamp that exposes a grey card facing it normally, whatever the scene's scale. distance and size in Blender units"""
    return pi ** 2 * (distance ** 2 + size * (size_y or size) / pi) * 2 ** stops


def area(name, loc, target, size, power=None, color=(1, 1, 1), size_y=None, camera=False, stops=0.0):
    """power in watts, or leave it out: then it follows from the distance, and stops makes it brighter (+1 = twice) or darker. A lamp that is moved
    keeps its effect that way. Polished metal shows the lamp itself, not the light it receives: judge that by eye"""
    if power is None:
        power = power_for((Vector(target) - Vector(loc)).length, stops, size, size_y)
    l = bpy.data.lights.new(name, "AREA")
    l.energy, l.size, l.color = power, size, color[:3]
    if size_y:
        l.shape, l.size_y = "RECTANGLE", size_y
    o = link(bpy.data.objects.new(name, l))
    o.location, o.rotation_euler = loc, aim(loc, target).to_euler()
    o.visible_camera = camera
    return o


def soften(lamp, much=.8):
    """an area lamp that is brightest in its middle and fades towards its edges, like a strip behind a diffuser. much: share of it that fades.
    Its reflection fades too: in drops and running liquid a lamp with hard edges draws hard white threads"""
    d = lamp.data
    d.use_nodes = True
    nt = d.node_tree
    new, wire = nt.nodes.new, nt.links.new
    geo, part, both = new("ShaderNodeNewGeometry"), new("ShaderNodeSeparateXYZ"), new("ShaderNodeMath")
    both.operation = "MULTIPLY"
    wire(geo.outputs["Parametric"], part.inputs[0])
    for k in (0, 1):
        a, b, c = new("ShaderNodeMath"), new("ShaderNodeMath"), new("ShaderNodeMapRange")
        a.operation, b.operation, c.interpolation_type = "SUBTRACT", "ABSOLUTE", "SMOOTHSTEP"
        a.inputs[1].default_value = .5
        for i, v in enumerate((.5 * (1 - much), .5, 1, 0), 1):
            c.inputs[i].default_value = v
        wire(part.outputs[k], a.inputs[0])
        wire(a.outputs[0], b.inputs[0])
        wire(b.outputs[0], c.inputs[0])
        wire(c.outputs[0], both.inputs[k])
    wire(both.outputs[0], next(n for n in nt.nodes if n.type == "EMISSION").inputs["Strength"])
    return lamp


def only(lights, objects, name):
    """light linking: these lights light only these objects. For a strip light that shapes the product but must not show as a grey sheet in a glossy floor"""
    c = bpy.data.collections.new(name)
    for o in objects:
        c.objects.link(o)
    for l in ([lights] if hasattr(lights, "data") else lights):
        l.light_linking.receiver_collection = c
    return c


def watts(w):
    """light power for the same scene built in meters, converted to this project's scale: k times larger needs k * k times the power (suns and worlds do not)"""
    return w * (UNIT / .001) ** 2


def slide(o, f, loc, target):
    """a light that slides but always faces target, so a highlight travels over the surface"""
    key(o, f, loc, aim(loc, target).to_euler("XYZ", o.rotation_euler))


def backdrop(mat, floor=0.0, width=None, depth=None, front=None, height=None, radius=None, n=24):
    """a backdrop curving from floor to wall, with no visible corner line. In Blender units; left out: 4 m wide, the wall 1.5 m behind the
    product, 2.5 m of floor before it, 2.5 m high, a curve of .6 m"""
    width, depth, front, height, radius = (mm(d) if q is None else q for q, d in ((width, 4000), (depth, 1500), (front, 2500), (height, 2500), (radius, 600)))
    a = np.linspace(0, pi / 2, n)
    pr = [(-front, 0)] + [(depth - radius + radius * sin(t), radius - radius * cos(t)) for t in a] + [(depth, height)]
    v = [(x, y, floor + z) for y, z in pr for x in (-width / 2, width / 2)]
    f = [(2 * i, 2 * i + 1, 2 * i + 3, 2 * i + 2) for i in range(len(pr) - 1)]
    me = bpy.data.meshes.new("backdrop")
    me.from_pydata(v, [], f)
    me.shade_smooth()
    me.materials.append(mat)
    return link(bpy.data.objects.new("backdrop", me))


def material(name, color=(.18, .18, .18, 1), rough=.6, metallic=0.0, vary=0.0, scale=40, bump=0.0, **inputs):
    """Compact Principled. vary: roughness drifts slightly with noise (nothing real has perfectly even gloss); bump: relief, mm.
    scale: noise cells per meter, whatever the scene's unit is: 40 = broad drift of 25 mm, 900 = fine leather or stone grain. inputs: Principled sockets with underscores for spaces, e.g. Coat_Weight=1."""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = color if len(color) == 4 else (*color, 1)
    b.inputs["Roughness"].default_value, b.inputs["Metallic"].default_value = rough, metallic
    for k, v in inputs.items():
        b.inputs[k.replace("_", " ")].default_value = v
    if vary or bump:
        co = nt.nodes.new("ShaderNodeTexCoord")
        no = nt.nodes.new("ShaderNodeTexNoise")
        no.inputs["Scale"].default_value, no.inputs["Detail"].default_value = scale * .001 / UNIT, 4
        nt.links.new(co.outputs["Object"], no.inputs["Vector"])
        if vary:
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = .3, .7
            mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = max(rough - vary, .02), min(rough + vary, 1)
            nt.links.new(no.outputs[0], mr.inputs["Value"])
            nt.links.new(mr.outputs[0], b.inputs["Roughness"])
        if bump:
            bu = nt.nodes.new("ShaderNodeBump")
            bu.inputs["Distance"].default_value = mm(bump)
            nt.links.new(no.outputs[0], bu.inputs["Height"])
            nt.links.new(bu.outputs[0], b.inputs["Normal"])
    return m


def matte_print(name, color=None, image=None, rough=.40, tooth=.1, height=.009, metallic=1.0, uv="uv"):
    """printed metal without a gloss coat: a matte can, tin or tube. color: one ink (linear), or image: the printing as a bpy image, read through the uv map.
    No clear coat; a tooth of `tooth` mm across and `height` mm high keeps the highlight wide and soft; the mirror takes the ink's own color, otherwise every edge
    turns pink. It mirrors no lamp sharply, so light it with large lamps a stop lower than a glossy one, the front lamp nearly off, or the soft highlight covers
    the whole wall and nothing falls off into the dark. rough: .34 satin to .46 dead matte. Compare by daylight beside a photo from a phone: daylight.py"""
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b, new, wire = nt.nodes["Principled BSDF"], nt.nodes.new, nt.links.new
    for k, v in (("Roughness", rough), ("Metallic", metallic), ("Coat Weight", 0.0), ("IOR", 1.5)):
        b.inputs[k].default_value = v
    if image is not None:
        at, tex = new("ShaderNodeUVMap"), new("ShaderNodeTexImage")
        at.uv_map, tex.image = uv, image
        wire(at.outputs[0], tex.inputs[0])
        for k in ("Base Color", "Specular Tint"):
            wire(tex.outputs[0], b.inputs[k])
    else:
        c = (*(color or (.18, .18, .18))[:3], 1)
        for k in ("Base Color", "Specular Tint"):
            b.inputs[k].default_value = c
    co, grit, up = new("ShaderNodeTexCoord"), new("ShaderNodeTexNoise"), new("ShaderNodeBump")
    grit.inputs["Scale"].default_value, grit.inputs["Detail"].default_value = 1 / mm(tooth), 2
    up.inputs["Distance"].default_value = mm(height)
    wire(co.outputs["Object"], grit.inputs["Vector"])
    wire(grit.outputs[0], up.inputs["Height"])
    wire(up.outputs[0], b.inputs["Normal"])
    return m


def lifted(m, name, depth_mm=.08, rough=.12, strength=1.0):
    """give a Principled material the grain that lift_grain.py took off a photo: relief of depth_mm, and hollows a little rougher than ridges.
    Projected from three sides in the object's own space, so it needs no uv and keeps its true size"""
    import json
    d = json.loads((CFG["root"] / "tex" / f"{name}-grain.json").read_text(encoding="utf-8"))
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    co, mp, im, bu, mr = (nt.nodes.new("ShaderNode" + k) for k in ("TexCoord", "Mapping", "TexImage", "Bump", "MapRange"))
    im.image = bpy.data.images.load(str(CFG["root"] / d["image"]), check_existing=True)
    im.image.colorspace_settings.name = "Non-Color"
    im.projection, im.projection_blend, im.interpolation = "BOX", .25, "Cubic"
    mp.inputs["Scale"].default_value = (1 / mm(d["mm"]),) * 3
    bu.inputs["Distance"].default_value, bu.inputs["Strength"].default_value = mm(depth_mm), strength
    r = b.inputs["Roughness"].default_value
    mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = .2, .8
    mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = min(r + rough / 2, 1), max(r - rough / 2, .03)
    nt.links.new(co.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs[0], im.inputs[0])
    nt.links.new(im.outputs[0], bu.inputs["Height"])
    nt.links.new(im.outputs[0], mr.inputs["Value"])
    nt.links.new(bu.outputs[0], b.inputs["Normal"])
    if not b.inputs["Roughness"].is_linked:
        nt.links.new(mr.outputs[0], b.inputs["Roughness"])
    return m


def printed(name, paper=None, rough=.42, coat=.25, coat_rough=.22, grain=.03, colors=None, **inputs):
    """Paper, card or label with the printing that flatten_label.py saved as tex/<name>.json; the mesh needs its uv laid out like that picture
    (mesh_tools.carton does). Ink edges stay sharp at any distance. paper and colors={"red": "#d50f1c"} override what was read from the photo:
    a photo color is already lit and graded, so match it in a render, not by number."""
    import json
    d = json.loads((CFG["root"] / "tex" / f"{name}.json").read_text(encoding="utf-8"))
    base = srgb(paper or d["paper"])
    m = material(f"print_{name}", base, rough, vary=.06, scale=60, Coat_Weight=coat, Coat_Roughness=coat_rough, **inputs)
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    new, wire = nt.nodes.new, nt.links.new
    im = new("ShaderNodeTexImage")
    im.image = bpy.data.images.load(str(CFG["root"] / d.get("ink", d["print"])), check_existing=True)
    im.interpolation, im.extension = "Cubic", "CLIP" if "ink" in d else "EXTEND"
    m["print"] = d["print"]             # for draft_look()
    if "ink" in d:
        im.image.colorspace_settings.name = "Non-Color"
        s = new("ShaderNodeSeparateColor")
        wire(im.outputs[0], s.inputs[0])
        out = None
        for i, (ink, c) in enumerate(d["inks"]):
            r, x = new("ShaderNodeMapRange"), new("ShaderNodeMix")
            r.interpolation_type = "SMOOTHSTEP"
            r.inputs["From Min"].default_value, r.inputs["From Max"].default_value = .25, .75
            x.data_type = "RGBA"
            x.inputs[6].default_value, x.inputs[7].default_value = base, srgb((colors or {}).get(ink, c))
            wire(s.outputs[i], r.inputs["Value"])
            wire(r.outputs[0], x.inputs[0])
            if out:
                wire(out, x.inputs[6])
            out = x.outputs[2]
        wire(out, b.inputs["Base Color"])
    else:
        wire(im.outputs[0], b.inputs["Base Color"])
    co, no, bu = new("ShaderNodeTexCoord"), new("ShaderNodeTexNoise"), new("ShaderNodeBump")
    no.inputs["Scale"].default_value, no.inputs["Detail"].default_value = .9 / UNIT, 5
    bu.inputs["Distance"].default_value, bu.inputs["Strength"].default_value = mm(grain), .6
    wire(co.outputs["Object"], no.inputs["Vector"])
    wire(no.outputs[0], bu.inputs["Height"])
    wire(bu.outputs[0], b.inputs["Normal"])
    return m


def world(color=(0, 0, 0), strength=1.0):
    w = bpy.data.worlds.new("w")
    bpy.context.scene.world = w
    w.use_nodes = True
    bg = w.node_tree.nodes["Background"]
    bg.inputs[0].default_value, bg.inputs[1].default_value = (*color[:3], 1), strength
    return w


# ---- numpy-made images: environments and images that change per frame
def image(name, X):
    """linear array (height, width, 3), row 0 is the bottom of the image"""
    X = np.asarray(X, np.float32)
    im = bpy.data.images.new(name, X.shape[1], X.shape[0], float_buffer=True)
    im.colorspace_settings.name = "Linear Rec.709"
    im.pixels.foreach_set(np.concatenate([X, np.ones((*X.shape[:2], 1), np.float32)], -1).ravel())
    im.update()
    return im


def replace_image(im, X):
    """Swap the image content between frames. If you overwrite the old image, Cycles keeps using the first frame's,
    so make a new image, put it in the old one's place and delete the old one."""
    n = image(im.name, X)
    im.user_remap(n)
    bpy.data.images.remove(im)
    return n


def env_angles(h=512, w=1024, matrix=None):
    """azimuth A and elevation E (degrees) of every environment pixel; given a camera matrix, measured relative to the camera:
    positive A is to the right of the frame, A = 0 is BEHIND the camera (what metal sees)."""
    u, v = np.meshgrid((np.arange(w) + .5) / w, (np.arange(h) + .5) / h)
    az, el = -(u - .5) * 2 * pi, (v - .5) * pi
    D = np.stack([np.cos(el) * np.cos(az), np.cos(el) * np.sin(az), np.sin(el)], -1)
    if matrix is not None:
        D = D @ np.array(matrix.to_3x3())
        return np.degrees(np.arctan2(D[..., 0], D[..., 2])), np.degrees(np.arcsin(np.clip(D[..., 1], -1, 1)))
    return np.degrees(np.arctan2(D[..., 0], -D[..., 1])), np.degrees(el)


def split_world(reflect, through, diffuse=(0, 0, 0)):
    """A separate environment per ray type: reflected rays (metal) see the reflect image, transmitted rays (gems, glass) see
    the through image, diffuse rays (fabric, backdrop) see the diffuse color. For metal that wants a soft panel next to gems that want darkness with many small lights."""
    w = world()
    nt = w.node_tree
    tc = nt.nodes.new("ShaderNodeTexCoord")
    turn = nt.nodes.new("ShaderNodeMapping")
    nt.links.new(tc.outputs["Generated"], turn.inputs[0])
    e = []
    for im in (reflect, through):
        t = nt.nodes.new("ShaderNodeTexEnvironment")
        t.image = im
        nt.links.new(turn.outputs[0], t.inputs[0])
        e.append(t)
    lp = nt.nodes.new("ShaderNodeLightPath")

    def mix(fac, a, b):
        m = nt.nodes.new("ShaderNodeMix")
        m.data_type = "RGBA"
        nt.links.new(fac, m.inputs[0])
        nt.links.new(a, m.inputs[6])
        nt.links.new(b, m.inputs[7]) if hasattr(b, "links") else setattr(m.inputs[7], "default_value", (*b, 1))
        return m.outputs[2]
    c = mix(lp.outputs["Is Transmission Ray"], e[0].outputs[0], e[1].outputs[0])
    c = mix(lp.outputs["Is Diffuse Ray"], c, diffuse)
    nt.links.new(c, nt.nodes["Background"].inputs[0])
    w.cycles.sampling_method = "NONE"       # this image is only there to be reflected; real lights do the lighting
    return turn         # turn.inputs["Rotation"] rotates the whole environment, for when the light moves


def scenery(im, center, toward, width, strength=1.0):
    """Painted distance (sky, hills, a far room, a soft gradient): an image from image() on a glowing panel at center, facing the point
    toward (usually the camera). It is only seen, directly or through glass: it lights nothing, casts nothing and shows in no metal, so
    light the scene to match it. Paint it at least as wide in pixels as the film, and out of focus like the real distance would be."""
    m = bpy.data.materials.new("scenery")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    t, em = nt.nodes.new("ShaderNodeTexImage"), nt.nodes.new("ShaderNodeEmission")
    t.image, em.inputs[1].default_value = im, strength
    nt.links.new(t.outputs[0], em.inputs[0])
    nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs[0])
    x, y = width / 2, width / 2 * im.size[1] / im.size[0]
    me = bpy.data.meshes.new("scenery")
    me.from_pydata([(-x, -y, 0), (x, -y, 0), (x, y, 0), (-x, y, 0)], [], [(0, 1, 2, 3)])
    me.uv_layers.new(name="uv").data.foreach_set("uv", (0, 0, 1, 0, 1, 1, 0, 1))
    me.materials.append(m)
    o = link(bpy.data.objects.new("scenery", me))
    o.location, o.rotation_euler = center, (Vector(toward) - Vector(center)).to_track_quat("Z", "Y").to_euler()
    o.visible_diffuse = o.visible_glossy = o.visible_shadow = False
    return o


def light_card(verts, strength=1.0, color=(1, 1, 1), only_reflection=True):
    """a panel with a gradient along its x, out of frame; only_reflection: seen only in metal, casts nothing on the backdrop"""
    m = bpy.data.materials.new("light_card")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.remove(nt.nodes["Principled BSDF"])
    em, tc, gr, cr = (nt.nodes.new("ShaderNode" + k) for k in ("Emission", "TexCoord", "TexGradient", "ValToRGB"))
    cr.color_ramp.interpolation = "EASE"
    cr.color_ramp.elements[0].color = (.02, .02, .02, 1)
    cr.color_ramp.elements[1].color = (*color, 1)
    em.inputs[1].default_value = strength
    nt.links.new(tc.outputs["Generated"], gr.inputs[0])
    nt.links.new(gr.outputs[0], cr.inputs[0])
    nt.links.new(cr.outputs[0], em.inputs[0])
    nt.links.new(em.outputs[0], nt.nodes["Material Output"].inputs[0])
    me = bpy.data.meshes.new("light_card")
    me.from_pydata([tuple(v) for v in verts], [], [(0, 1, 2, 3)])
    me.materials.append(m)
    o = link(bpy.data.objects.new("light_card", me))
    o.visible_camera = o.visible_shadow = False
    if only_reflection:
        o.visible_diffuse = o.visible_transmission = False
    return o


def override_all(mat, keep_glow=False):
    """cover everything with one material: judge shape in grey, place lights while still grey. keep_glow: glowing panels stay as they are"""
    if not keep_glow:
        bpy.context.view_layer.material_override = mat
        return
    glows = lambda n: n.type == "EMISSION" or n.type == "BSDF_PRINCIPLED" and n.inputs["Emission Strength"].default_value > 0
    for o in bpy.context.scene.objects:
        if o.type not in ("MESH", "CURVE", "SURFACE", "FONT") or any(glows(n) for s in o.material_slots if s.material and s.material.node_tree for n in s.material.node_tree.nodes):
            continue
        if not o.material_slots:
            o.data.materials.append(mat)
        for s in o.material_slots:
            s.material = mat


def clay(v=.35, rough=.55):
    return material("clay", (v, v, v, 1), rough)
