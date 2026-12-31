# Project files

    project.json        name, fps, size, scene_unit_per_mm, view (AgX, Khronos PBR Neutral...), look (AgX only), optional path to Blender
    photos/             product photos (they stay in the project, never in the skill)
    photos/real/        photographs of real things to compare the stills with; for looking only, never used in the film or sent out
    landmarks.json      points and circles clicked         -> cameras.json
    profile.json        wall of a round body, written by fit_profile.py
    box_clicks.json     corners of a carton clicked        -> cameras.json, box.json
    letters.json        small lettering and logos traced or typed, for draw_letters.py
    edges.json          inner edges to measure, for edge_scan.py
    photo_lights.json   light used when comparing with the photos (optional; light_mix.py --fit writes it)
    tex/                printing and grain lifted from the photos, each picture with its .json
    parts/*.py          one real component per file        -> out/cache, out/product.blend
    materials.py        make(name) returns a material
    textures/           images used by materials.py
    fit_allow.json      pairs of parts meant to sit inside each other, with the reason
    regions.json        regions for measure_color.py
    brand.json          the same places in the maker's picture and in a finished frame, for brand_match.py
    motion.py           the film's motion as plain numpy, shared by shots.py, music.py and the checks -> marks.json
    marks.json          every impact: frame, kind, strength, the two objects that touch
    shots.py            shots, lights, cameras, motion     -> out/still, out/preview, out/full
    music.py            the film's own music               -> out/music.wav, out/music.json
    finish.py           grade, text, logo per frame        -> out/<name>-*.mp4
    docs/               brand-look.md, shot-list.md, detail-table.md, defect-log.md, journal.md, review.md (the review gate)
    out/                everything the scripts make; approved/ and versions/ inside are worth keeping, the rest can be made again
    out/sheet, out/clip what the owner decides on: 4 frames a second at final quality, and the moving stretches; sheet.json says which
    out/versions/       the last six cuts of each name (copy one to keep it for good), and whole films put aside with render_film.py shelve

Parts are in mm. The Blender scene is in meters (`scene_unit_per_mm` 0.001); `mm(12)` converts. For tiny items such as jewelry 1 unit per mm (`1`) avoids precision trouble, but then light power must be converted with `watts()`, or left out so that `area()` works it out; `Camera` converts the f-number itself. x points right, y into the scene, z up, azimuth 0 is the front.

The examples below belong to a made-up bottle; `parts/band.py` only shows a pattern, its data file does not exist. `self_test.py --keep <empty folder>` leaves a similar, very short project with its output in the folder `sample bottle é`; the folders beside it belong to other tests, some with faults planted on purpose.

## Parts

```python
# parts/body.py
import numpy as np
from mesh_tools import lathe, smooth_curve

def build(ctx):
    out = smooth_curve([(28, 0), (30, 3), (30, 60), (27, 80), (14, 95), (13, 104)], 120)
    ins = out[::-1] - [1.6, 0]           # real wall thickness
    ins[:, 1] = np.maximum(ins[:, 1], 2)
    ctx.share(rim=out[-1])               # cap.py uses this very edge
    return dict(body=lathe(np.vstack([[0, 0], out, ins, [0, 2]]), "plastic", 96))
```

```python
# parts/cap.py
DEPENDS = ["body"]                       # built first, because its rim is needed here
from mesh_tools import lathe

def build(ctx):
    r, z = ctx.get("body", "rim")        # the very edge body.py shared with ctx.share(rim=...)
    return dict(cap=lathe([(0, z+.3), (r+2, z+.3), (r+2, z+16), (0, z+16)], "metal", 96, sharp=40, bevel=(.5, 3)))
```

For a profile measured by `fit_profile.py`: `FILES = ["profile.json"]` and `out = np.array(json.loads((ctx.root / "profile.json").read_text())["profile"])`.

`FILES = ["cameras.json"]` makes a part depend on data; `ctx.cameras()` loads the solved cameras; `parts/_name.py` holds helpers shared by several parts.

    python build_parts.py                          rebuild what changed
    python run_blender.py --warm assemble.py       put it into product.blend

`return {"piece_1": mesh(...) | {"library": True}}` makes a part that is only copied, never rendered itself: `place()` uses it.

### Flat parts with slots, holes and lettering

```python
# parts/front.py                         needs the package shapely
from plate_kit import *
from mesh_tools import move

def build(ctx):
    face = rounded_corners([(-20, -6), (20, -6), (20, 6), (-20, 6)], 2)              # seen from the front, x and z, counterclockwise
    p = plate(face, [slot(24, 2.4, cy=1), circle(.8, 15, -3)], 0, 1.2, mat="plastic")     # outline, holes, front and back of the plate
    return dict(front=move(p, (0, -8, 6)))
```

`plate()` rounds its front edge and the front rims of its holes and leaves the back sharp; `pressed()` makes a bar or a housing from an outline and rounds both ends; `block()` is a small box with a plain bevel. The first two have a holding loop just inside each rounding.

### Shapes that need Blender itself

Boolean cuts, sewn cloth, a scan or a CAD piece: write a project script and run it with `python run_blender.py cut_band.py`. It builds or imports the solid, applies the modifiers, triangulates, saves vertices in mm and triangles, and prints a line starting with `RESULT:`. The part only loads the result, so caching keeps working:

```python
# parts/band.py
import numpy as np
from mesh_tools import mesh
FILES = ["data/band.npz"]

def build(ctx):
    d = np.load(ctx.root / "data/band.npz")
    return dict(band=mesh(d["v"], d["f"], "metal", sharp=30))
```

### A finished 3D model

`python run_blender.py import_model.py -- model.glb --height 120` puts it into `product.blend` at its real size. Parts added later sit next to it, and `assemble.py` leaves it alone.

## Materials

```python
# materials.py
from scene_kit import material, srgb

def make(name):
    if name == "plastic": return material(name, srgb("#3f6f64"), .45, vary=.08)
    if name == "metal":   return material(name, srgb("#c9c4b8"), .22, 1.0, vary=.05)
```

`printed("front")` is paper, card or a label with the printing that `flatten_label.py front` saved as `tex/front.json`: give the part a uv that covers it from edge to edge, as `grid()` and `mesh_tools.carton()` do. `lifted(m, "leather")` gives the material `m` the grain that `lift_grain.py` saved. `matte_print("can", image=...)` is printed metal without a gloss coat. `product.blend` holds only materials that a part wears; for a thing made in `shots.py` ask with `stored("stone")`, which makes it from this file. `vary` drifts the roughness, because nothing real is evenly glossy. Extra Principled inputs go in as keywords; for anything more complex build nodes with `bpy`. `scale` counts noise cells per meter: 40 is a broad drift, 900 fine leather or stone grain. After changing only this file or an image in `textures/`, run `assemble.py`; no part is rebuilt. If `materials.py` imports helpers of its own, list them there: `FILES = ["helper.py"]`.

## Motion and impacts

Keep the film's motion in one plain numpy file. Picture, sound and checks then use the same numbers, and an impact cannot drift away from its sound:

```python
# motion.py       python <skill>/scripts/run_python.py motion.py after every change: it writes marks.json
from motion_kit import *
LAND, HEIGHT = 48, 60.0                                         # film frame on which the cap touches; mm it falls
FALL = (2 * HEIGHT / G) ** .5                                   # seconds that takes: .11
def cap(f, fps=24): return drop((f - LAND) / fps + FALL, HEIGHT, restitution=.3)[0]        # mm above its seat on frame f
if __name__ == "__main__":
    save_marks([mark(LAND, "land", .8, jolt=True, objects=["cap", "body"])])
```

Run it with `python <skill>/scripts/run_python.py motion.py`; that sets the path to the skill's modules. Forgotten once, `marks.json` stayed old without a word.

`Stacks.search()` throws up coins, chips or biscuits that lie in stacks without one passing through another. `push_home()` is a push into a slot until it clicks: almost still just before the end, home in four frames, a little too deep, and back. `through()` is a curve through given points that never swings past them.

`jolt=True` tells the checks that the picture is meant to jump there. `objects` lets `check_collisions.py -- --shot B --marks` prove that the two really touch on that frame.

## Shots

```python
# shots.py
from scene_kit import *
SHOTS = {"A": (0, 47), "B": (48, 95)}    # literal numbers, no gaps, counted through the whole film
GLASS = set()                            # shots with gems, glass or hollow and linked polished metal: 8 bounces, finer noise limit
SAMPLES = {}                             # {"B": 48}: shots whose close-up needs more than 20, for stills, estimate and final. The only place for this number
REAL = {"A": "photos/real/bottle-window.jpg", "B": "none: no photograph can look inside a closed cap"}   # what each shot is compared with

def build(shot, product):
    center, radius, low, high = bounds(product.objects)
    backdrop(material("backdrop", srgb("#8d8478"), .8, vary=.05), floor=low.z)
    area("key", center + Vector((-.3, -.2, .4)), center, .3, 6, (1, .95, .9))
    area("rim", center + Vector((.35, .3, .2)), center, .15, 3)
    world((.5, .6, .8), .05)
    cam = Camera(85, 11)
    a, b = SHOTS[shot]
    cam.orbit(a, center, 0, 6, cam.dist_for(.30))
    cam.orbit(b, center, 14, 8, cam.dist_for(.26))      # follows the arc from the previous call
```

This shows the calls, not a look to reuse: setting, light and movement come from the idea. `def frame(shot, f)` is optional, for work redone on every frame.

More values the scripts read from `shots.py`, each optional, written out in plain numbers and names:

| Name | Example | Means |
| --- | --- | --- |
| `INTENT` | `{"A": "it is crunchy"}` | What a viewer should say after the shot; goes to the reviewers |
| `NAMES` | `{"A": "from above"}` | A word or two for the owner's sheet |
| `FIXED` | `["the logo is lettering, no file exists"]` | What cannot be changed in this run; `viewer-2.md` tells the reviewers |
| `REAL` | above, one entry per shot. An entry may also be a list of files, `"seen: address, what it shows"`, or `"none: why"` | The photograph of a real thing beside which the shot must hold: [step 6](step-6-7-stills-preview.md#the-gate-review-your-own-stills). Needed before a sheet, a preview or a film renders |
| `SHUTTER` | `{"B": .2}` | Motion blur of a shot, 0.5 when missing; about 0.2 where lettering must stay readable |
| `HOLD` | `{"D": (330, 359)}` | Nothing at all moves here: three frames are rendered, and if they are the same picture it is kept for the rest. Give it life with `grain` |
| `SUBJECT` | `"piece*,carton"`, or per shot `{"E": "plug*,cable*"}` | What counts as the product in `check_framing.py`; shots left out follow everything in the collection `product` |
| `MAY_BE_SMALL` | `{"A"}` | The product is small here, or other things take more of the picture, on purpose |
| `MAY_CROP` | `{"C"}` | The product may leave the frame in this shot |
| `OPEN` | `{"A"}` | Nothing behind the product on purpose |
| `CUT_OK` | `{"A-B"}` | This cut between two similar views is meant |
| `LATER` | `{"A-B"}` | Time or place changes at this cut, so nothing has to lie where it lay |

Blender has its own Python: numpy is there, scipy is not. Parts and simulations of your own run outside and may use it; what `shots.py` needs from them it loads from a file.

Objects whose name begins with `words` are taken for lettering in the scene: `check_framing.py` watches their distance to the edge.

Files that `shots.py` reads (curves, recorded movement, `motion.py`) are noticed by themselves: when one changes, the shot counts as outdated. In parts and `materials.py` such files are listed in `FILES`.

Every part turns around the product's origin (0, 0, 0). For a hinge at H, in Blender units: `h = empty("hinge", loc=H); lid = product.objects["lid"]; lid.parent = h; lid.location = -Vector(H); key(h, f, rot=(1.2, 0, 0))`. To move the whole product: `rig = empty("rig")`, then `for o in product.objects: o.parent = rig`, and key `rig`.

Images that change per frame must be exchanged with `replace_image`, never overwritten: Cycles keeps the first one and the film freezes.

## Music

```python
# music.py        python <skill>/scripts/run_python.py music.py
from music_kit import *
m = Mix(seconds=4, bpm=120)              # as long as the film; fps comes from project.json
m.add(pad((50, 57, 65), 3.5, cut=900), m.beat(0), .24, wet=.5)
m.add(thud(52), m.frame(48), .6, job="hero")         # exactly on frame 48, where the object lands
for k in m.marks("land"):                # or every landing the picture has, from marks.json
    m.add(snaps(), k["t"], .5 * k["strength"], k["pan"], job="join")
m.write("out/music.wav")
```

## Finishing

```python
# finish.py
from finish_kit import *

def post(a, f, total):                   # a: frame f as float RGB 0-1
    a = grain(vignette(glow(a)), f)
    # a = put(a, logo_mask("photos/logo.png", 120, short=min(a.shape[:2])), .5, .7, opacity=ramp(f, 72, 84))
    return line(a, f, "Product name", "segoeui.ttf", 96, .5, .6, first=72, last=total - 1, role="headline", final=True)
```

Sizes are pixels of a frame whose short side is 1080, so 96 looks the same in a wide and in a phone film. `line()` checks reading time, size, contrast and safe area; `finish_film.py` prints what fails.

`finish_film.py still` applies this to the stills, `sheet` to the owner's sheet and clip, `preview` and `full` to the film.

Loud red or gold brand: `a = hold_colors(a, ["#d8180a", "#e8a92c"])` before the glow, and `thin_glow(a)` in place of `glow(a)`. The first turns red that went pink, or gold that went olive, back to the brand's own color; the second lets only thin bright things glow, not a whole gold face. Compare the pack's printing before and after.

Text and logo go on here so their color codes stay exact. Check the font's licence for commercial use. `segoeui.ttf` exists on Windows only, and without it `finish_film.py` and `review_pack.py` stop with "Font not found": on a Mac try `Arial.ttf`, on Linux `DejaVuSans.ttf`, or put a font file into the project and give its path. A letter the typeface lacks stops the text tools with its name.
