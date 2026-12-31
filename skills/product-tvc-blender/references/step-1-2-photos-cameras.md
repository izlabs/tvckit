# Steps 1 and 2: photos, detail table, cameras

Items marked (untried) come from studying other projects and have not been used on a real product yet; see [unproven.md](unproven.md).

## Step 1. Photos and detail table

**Look at the maker's own pages first,** before asking anybody and before opening a photo: homepage, the page of this very product, the page of its product group, "about us", the newest film. It takes minutes and gives three things at once. The same photos are often there in several times the size (600 px sent, 2000 px on the product page, film), with a size sheet and sometimes a logo as a vector file. The names stand there as the maker writes them; one film ran with a wrong spelling to the end because it was taken from a photo. And it shows how the brand presents itself, which sets the manner of the film in [step 5](step-5-idea.md#first-how-does-the-brand-show-itself); note that in `docs/brand-look.md` while the pages are open. Looking is free; downloading anything the owner did not send needs the owner's yes, so ask for it now (next paragraph).

**Then ask for what saves the most work:** the original photo files, the logo and the label artwork as vector files, one real dimension, and **permission to save pictures** from the maker's pages and a few photographs of real things from the web, only to compare with. Steps 5 and 6 need those. Screenshots and messenger copies are blurred by compression and often lose their color profile, and then brand colors are uncertain: check them against the brand's published color. iPhones often save .HEIC, which the scripts cannot read ("Cannot read image"): convert such photos to JPG or PNG first, at full size and with their color profile, for example with the Python package `pillow-heif`. Photos that carry a profile (phones: Display P3) are converted to sRGB on reading; colors outside sRGB are clipped.

**Is the product itself something [this version does not cover](../SKILL.md#what-this-version-does-not-cover),** such as an open drink or fried food? Say so now, before anything is modeled.

**Photos.** Get the largest available, from all sides: front, back, both sides, top, bottom, close-ups. Enlarge each one before modeling. Check that all show the same version: another model year, color or size is only a loose reference. If a direction is missing, tell the owner now and ask for it; never guess width from a side view. Brand mood images give color and atmosphere only, shape always follows the product photos.

**Props and machines count too.** Everything the story shows close (grinder, jug, tap, coffee cup, tool) needs two or three photographs of a real one from about the camera's angle, collected before it is modeled. List its features as for the product. A grinder built from an idea of a blade was called fake at first sight; the second, built from a photograph, was approved within minutes (film). Photos from the web are for looking and measuring only.

**Pictures inside the picture** (a screen, a slide, a poster, a photo in a frame) are judged harder than the product: in one film every reviewer of five rounds named them first. Ask the owner for real photographs right away, or tell the story without them.

If the user sends a finished 3D file, `run_blender.py import_model.py -- model.glb --height 120` brings it in at its real size. Check its size, bevels and details against at least one real photo. CAD files usually lack small bevels.

**Detail table**, `docs/detail-table.md`, one row per real component:

- Which photo shows it best.
- **Raised, sunk or pierced?** Product photos are usually lit from above: bright top edge and dark bottom edge means raised, the reverse means sunk. Confirm in a second photo.
- Height or thickness in mm, material.
- **Finish: gloss, satin or matte, and how we know.** Campaign pictures are no evidence: they are retouched drawings, and a matte can shines in them like lacquer. What shows it is a phone photo by daylight, a clip in which a hand turns the thing, the brand's own film. None of these at hand: ask the owner, today, and build nothing in the meantime that hangs on it. A film was brought to its finished sheet with a glossy can; the first remark was that the real one is matte (film). Now, without a model, ask in words and with one everyday example of each ("like a glass bottle, like an apple, like paper?"), or for a phone photo by the window. Once the first plain body stands (step 4), `daylight.py -- --try can` asks without words that can be misunderstood: the same product three times, as gloss, satin and matte.
- **What it joins or goes into.** A lace into an eyelet, a link into a ring, a prong around a stone: write what passes through what. Viewers notice at once when a lace end merely lies on the surface.
- Source: measured, estimated or guessed. This tells the owner where to look hardest.

The back is a separate item with its own rows; do not infer it from the front. Look through every hole and mesh for the layer beneath.

## Step 2. Solve the cameras

With a solved camera per photo, the model can be rendered from exactly the photo's viewpoint. That comparison is the most important tool of the whole process.

1. `crop_grid.py photos/front.jpg 400,300,700,520 4 out/grid.jpg` enlarges a region with coordinates (.5 makes a large photo smaller). Read off landmarks: corners, stitch ends, centers of holes.
2. Write them to `landmarks.json` (format in the head of `solve_cameras.py`): each point needs at least two photos; aim for 8 or more per photo, spread front to back, left to right, top to bottom. Points almost in one plane give a shaky solution.
3. Give at least one real dimension in mm, plus a second one under `check_distance` that is only checked.
4. `solve_cameras.py [--leave-out]` writes `cameras.json`.

What to expect: on the shoe (74 points, 7 photos) the median error per photo was 1.0-2.7 px, the worst point 12.1. Look again at any point over 5 px; it is probably a misclick. `--leave-out` predicts each point without using it, so points that bend the whole solution stand out (untried on a real product, passes on a sample with a planted misclick).

- **Straight-on catalogue pictures leave the tilt open.** Such a photo looks the same from 0 and from several degrees aside, so the solver may put the camera 12 degrees wrong and bend every height by almost a millimeter while the error in pixels stays small (film). Measure the straight-on pictures with a plain scale first (known width divided by its pixels), give every point its `plane` from them, and only then solve the angled photos with these points held.
- **Never take landmarks from your own model.** If the model is wrong the camera becomes wrong with it, and everything still seems to fit.
- A photo cropped off-center has its optical center elsewhere: set `center`. Wide-angle photos with distortion are only a reference.
- Flat objects confuse tilt with focal length, and long lenses confuse distance with focal length. Hold the focal length in a sensible range (`focal_mm`, `focal_tol`); for very long lenses use `"model": "ortho"`.
- With five or more photos, keep one aside (untried): solve its camera, but never adjust the shape to it. If the others improve and this one does not, the model is being bent to fit rather than getting truer.

### Cups, bottles, jars: anything round

A round body has almost no corners to click, and clicking its outline as if it were points bends the cameras. Its rim, base and grooves are circles around one axis; use those.

1. In `landmarks.json` give one or two edges under `circles`: 4-10 clicks per photo along the outermost outline, always including the far left and far right, plus the diameter and the height. They need not be the same spots in each photo.
2. A circle does not show where the front is. Add a few points seen in two or more photos: label corners, print, handle joints. Hold a handle or label in the middle with a `mirror` pair or a `plane` constraint, or the front rests on the guessed azimuth.
3. `el` above 0 means the camera looks down and sees into the opening. In a nearly level photo above and below look almost the same; the solver tries both and keeps the better one, but check it.
4. `solve_cameras.py`, then `fit_profile.py --bottom 0 --top 76`. The second reads the wall off the outlines of all photos, sharpens the cameras and writes `profile.json` for `lathe`. Open `out/profile.jpg`: the red line must lie on the outline.

The outline cannot show what stands on the table or what is inside: base contact, inner wall and thickness stay estimates until a photo shows them. Known truth on a rendered mug: 26 s of computing, wall radius within 0.15 mm over most of the height, 0.3-0.5 mm next to the base corner. Not used on real photos yet.

### Only campaign pictures: tilted, cut out, things lying over the label

Often all there is of a new edition. The tools above want clean photos on a known ground, so this goes by hand (film, with small tools of that project):

1. **Real sizes first.** Cans and bottles are standard goods: name the format (a slim can of 330 ml is about 57 mm wide and 146 mm high) instead of measuring a retouched picture.
2. Fit a cylinder to each picture: two straight edge lines give axis and tilt, the ellipse of the rim gives how far the camera looks down.
3. Unroll every picture onto the same flat sheet, degrees by millimeters, mask what lies over it (lightning, coins, drops, a hand), and take each spot from the picture that shows it most squarely. `flatten_label.py --round` does the unrolling once a camera is there.
4. Redraw the lettering from that sheet; ask for the artwork all the same. What no picture shows, usually the back, stays out of the film, and the owner is told.

### Boxes, cartons, tubs

A carton often shows its face in one photo only, so `solve_cameras.py` cannot place its corners. `fit_box.py` fits a whole box, straight or tapered, to the corners you click: 6 in one photo or 4 in each of several, plus one real dimension. It writes size, taper and cameras within seconds; on the first real carton, two photos, the corners were met within 2 px (film). One photo must show a second side, or the depth is only a guess. Click where the straight edges would meet, not on the rounding.

### Where zero is

Points alone leave the frame loose, and a slightly tilted or shifted model fits badly in every photo. Circles fix the axis by themselves. Otherwise put three points of the base at z = 0 with `plane`, use a `mirror` pair for the middle, and give one point of the front its y with `plane`. The solver warns when the origin is not fixed.

Give photos the same `lens` name only when you know they share one lens at one zoom. Web photos usually do not, and forcing it bent two cameras by 8-11 px in a trial.

### When solving is impossible

Clothing, food and other things that change shape between photos, or a single photo, have no common solution. If a rigid package is in the picture, fit that and take the camera from it. Give each photo its own approximate camera by hand and write it into `cameras.json`:

```python
# a small file of your own, run with run_python.py;  (u, v): pixel of the middle of the base, height_px: pixels covered by height_mm above it
R, f = camera_math.look(az, el), focal_mm / 36 * max(W, H)
e = radians(el)
z = height_mm * (f * cos(e) - (v - H/2) * sin(e)) / height_px + height_mm * sin(e)      # exact, also for a base far below the middle
camera = dict(file="photos/front.jpg", R=R.tolist(), t=[(u - W/2) * z / f, (v - H/2) * z / f, z], f=f, center=[W/2, H/2], size=[W, H], model="persp")
# cameras.json: {"cameras": {"front": camera}, "points": {}}
```

Compare proportions and details only, do not chase pixel errors, and tell the owner that likeness was judged by eye (untried on a real product).

Axes in all files: mm, x to the right, y into the picture, z up, azimuth 0 = front.
