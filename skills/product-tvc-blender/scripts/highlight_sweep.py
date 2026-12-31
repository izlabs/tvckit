# SPDX-License-Identifier: GPL-3.0-or-later
"""Runs inside Blender: sweeps bright stripes over the product to reveal dents and ripples that matte grey hides.
python run_blender.py highlight_sweep.py -- [--az 0,60,180] [--el 12] [--steps 5] [--only body]

Covers the whole product in grey mirror and runs many bright stripes across it. A stripe that breaks, waves or splits at a spot that STAYS PUT
while the stripes move is a surface fault; if it drifts along, it is the light. Writes out/sweep/<angle>_<step>.png, view with contact_sheet.py.
Tried on a surface deliberately dented by 0.2-0.35 mm; not yet on a real product."""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scene_kit as K  # noqa: E402
import bpy  # noqa: E402
from tvc_common import result, script_args  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--az", default="0,60,180")
p.add_argument("--el", type=float, default=12)
p.add_argument("--steps", type=int, default=5)
p.add_argument("--stripes", type=int, default=9, help="stripes over half a turn")
p.add_argument("--only", default="")
p.add_argument("--size", type=int, default=640)
a = p.parse_args(script_args())
col = K.open_product()
only = tuple(filter(None, a.only.split(",")))
objs = [o for o in col.objects if o.type == "MESH" and (not only or o.name.startswith(only))]
if not objs:
    sys.exit(f"No object name starts with {a.only}")
for o in col.objects:
    o.hide_render = o not in objs
K.setup_render(24, a.size, a.size, bounces=2, view="Standard", motion_blur=False)
K.override_all(K.material("grey_mirror", (.8, .8, .8, 1), .06, 1.0))
w = K.world((1, 1, 1), 1)
nt = w.node_tree
tc, mp, sp, at, mu, si, mr = (nt.nodes.new("ShaderNode" + k) for k in ("TexCoord", "Mapping", "SeparateXYZ", "Math", "Math", "Math", "MapRange"))
at.operation, mu.operation, si.operation = "ARCSINE", "MULTIPLY_ADD", "SINE"
mu.inputs[1].default_value = 2 * a.stripes
mr.interpolation_type = "SMOOTHSTEP"
mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = .1, .35
mr.inputs["To Min"].default_value, mr.inputs["To Max"].default_value = .015, 1
for x, y in ((tc.outputs["Generated"], mp.inputs[0]), (mp.outputs[0], sp.inputs[0]), (sp.outputs[2], at.inputs[0]), (at.outputs[0], mu.inputs[0]), (mu.outputs[0], si.inputs[0]), (si.outputs[0], mr.inputs[0]), (mr.outputs[0], nt.nodes["Background"].inputs[0])):
    nt.links.new(x, y)
mp.inputs["Rotation"].default_value = (0, K.radians(35), 0)     # tilted stripes catch faults in both directions
ctr, rad, _, _ = K.bounds(objs)
cam = K.Camera(100, 64)
cam.d.dof.use_dof = False
out = K.CFG["root"] / "out" / "sweep"
out.mkdir(parents=True, exist_ok=True)
for f in out.glob("*.png"):
    f.unlink()
n = 0
for az in (float(x) for x in a.az.split(",")):
    cam.orbit(0, ctr, az, a.el, cam.dist_for(rad * 2.1))
    bpy.context.scene.frame_set(0)
    for k in range(a.steps):
        mu.inputs[2].default_value = 2 * K.pi * k / a.steps
        bpy.context.scene.render.filepath = str(out / f"{az:03.0f}_{k}.png")
        bpy.ops.render.render(write_still=True)
        n += 1
result(f"{n} sweep images in out/sweep ({len(objs)} objects). Judge by eye: a stripe broken at a fixed spot is a surface fault")
