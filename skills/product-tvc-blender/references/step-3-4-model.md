# Steps 3 and 4: model until it matches

What holds for every model, in short: [essentials.md](essentials.md#shape-and-materials). (untried) means nobody here has done it in a film yet: [unproven.md](unproven.md); (necklace) means learned on the second film.

## Step 3. Overall shape in grey

- Build smooth base surfaces first, without logo, stitching or pattern. View them in **mid grey** (`match_render.py -- --photo front --clay`): black hides missing places and real color makes the eye forgive shape errors.
- Shape large curves from a few key curves with few points (`smooth_curve`, `loft`, `lathe`, `grid` in `mesh_tools.py`). Do not push single mesh points to fit a photo: outlines get good and the surface ripples. Four automatic fits of one padded area had fine numbers and left dents; a hand-set smooth curve was more accurate.
- Flat faces with slots and holes, the front of nearly every electronic device: `plate_kit.py` (`plate`, `pressed`, `block`). The edges that are seen (the front of a plate, both ends of a pressed bar) are rounded, with a holding loop just inside the rounding; without that loop the shading runs across the whole face and a glossy plate mirrors bent (film, seen only in the match render).
- A body whose section changes from one shape to another (a cable plug from box to circle): `resample()` both outlines to the same number of evenly spaced points before `loft`. A rectangle with points only in its corners turns the circle into a polygon.
- Round bodies: `lathe` the profile measured by `fit_profile.py` instead of guessing radii. Rolled rim, handle, foot and lid are parts of their own.
- Cartons and tubs: `carton()` in `mesh_tools.py` folds the board from the numbers of `fit_box.py`. In the part file: `FILES = ["box.json"]`, and in `build` `return carton(json.loads((ctx.root / "box.json").read_text()))`. In `materials.py` every side takes its own picture from `flatten_label.py` with `printed()` from `scene_kit.py`: `carton_front` takes `printed("front")`, `carton_right` takes `printed("right")` and so on; `carton_inside`, `carton_edge` and a side without printing are plain board.
- Where two parts meet, use **one shared edge line** (`ctx.share`, `ctx.get`), each side offset by half the gap. Two separately drawn lines sooner or later gape or overlap.
- What is one continuous surface in reality is one surface in the model, not two solids with a crease. (necklace) Puffed shapes: solve a Poisson equation for the height; height from distance to the edge leaves a ridge in the middle.
- Compare all photos together:

      python run_blender.py --warm match_render.py -- --photo front,back
      python compare.py front back

  Column 3 shows the model's lines over the photo: red outer edge, green inner edges.
- **A cast shadow or a thin cable in the photo** ruins the numbers of the outer edge, because the outline follows them. Cover such places: `compare.py front --hide 120,900,640,1100`, more of them divided by `;`, or per photo with `front=...`.
- **Measure inner edges too:** openings, steps, seams, label borders. Name them in `edges.json` with 4-8 short scans across each, and `edge_scan.py front` prints how far, and in which direction, each one is off. Not for reflections in metal or glass: they move with the light, not with the shape. (necklace) The outline matched while an opening was 10-20 px too small, because the hole flares toward the front and only its rear edge had been measured. A hole with depth has two outlines; check both.
- After fixing for one view, check at least two others. One angled photo is not proof: shadows are easily mistaken for shape.
- **Look where no photo looks:** `odd_views.py` renders grey clay from ten angles and marks those more than 25 degrees from any photo as GUESSED. Ask for a photo of such a side, keep it out of the film, or show it briefly and dark.
- **Highlight sweep** for metal, lacquer and glossy plastic: `highlight_sweep.py`, then `contact_sheet.py out/sweep/*.png --out out/sweep.jpg --cols 5`. A stripe that breaks or waves at a spot that stays put while the stripes move is a surface fault. It revealed 0.2-0.35 mm dents on a deliberately dented sample; not used on a real product yet.

**Look 1:** real photo beside grey model, 2-3 views, naming what still differs.

## Step 4. Components, checks, then show

### Build by real component

- One real component = one file in `parts/`. Never add a patch to cover a gap: a gap means an edge of some part is wrong.
- `build_parts.py` rebuilds what changed, `assemble.py` swaps those objects into `out/product.blend`. For scale: rebuilding a whole pair of shoes took 6-8 minutes, the laces alone 20 seconds.
- Many copies of a few shapes (beads, buttons, tiles): build at least four, mark them `library=True`, and let `place()` copy them. A hundred copies then need the memory of one.
- Repeating patterns (mesh, weave): find each hole's position in the photo and derive the rule; a perfectly even pattern looks fake at once.
- Relief at the height the photo shows, **never exaggerated to make it visible.** One raised numeral went through sunk (wrong), almost 1 mm (too much), 0.5 mm (approved). To make low relief visible in the film, add a raking light.
- Material edges have thickness and a small bevel. Leather, metal and plastic need fine variation.
- Cut holes and stone seats with real solids and clean the edges ([how](project-files.md#shapes-that-need-blender-itself)). (necklace) A height map tears into spikes on steep walls.
- (necklace) Crisp ribs, feathers, folds: separate strips with a tiny bevel. Smoothing one solid looks like melted wax.
- (necklace) Stones sink into metal and prongs grow out of it.

### Printing, labels, logos

A viewer reads the package before looking at anything else. In one film two independent reviewers missed lumpy letters and the owner saw them at once.

1. The brand's own vector file is better than everything below. Ask for it.
2. `flatten_label.py front --box front` lays the printed side flat and to scale, merges several photos and divides out the light. Look at `out/label/front.jpg`, pick the ink colors there, run again with `--inks "black:#1c1a19,red:#de111c"`. On a dark or colored package read the paper color from the photo and give it with `--paper` already in the first run; otherwise `front.jpg` is brightened to white paper and the inks picked there are too bright. Large flat letters now have clean edges at any distance.
3. **Small lettering and logos come out blurred and lumpy** as soon as a stroke has fewer than about 5 pixels in the photo. No filter brings them back. Trace the outline once on the largest clear picture of the logo, or name the typeface if it is truly the same, write both into `letters.json`, and `draw_letters.py front` lays the clean shape exactly over the blurred one. On the first package the misfit went from 7% to 1.4% (film).
   **Lettering of a millimeter or two printed on metal** gives nothing to lift and often has no typeface to name. What worked in 20 minutes: build each letter from simple shapes (bars, arcs, one thickness), and let a small search move, stretch and thicken every one until it covers the photo best; the same letter gets the same width everywhere. Look at it beside the photo, letter by letter (film; written in the project, no tool here).
   **One drawing that must be sharp at every distance** (foil lettering over a whole can, a logo that fills the picture in one shot and stands small in the next): trace each shape once, store it as an image of the distance to its edge (`scipy.ndimage.distance_transform_edt` inside minus outside, in mm, clipped at ±1), and let the material draw the edge with a Map Range of a hundredth of a millimeter around zero. An image of .1 mm per pixel then gives a clean edge where an ordinary one of the same size shows steps, and the same picture gives relief and a foil rim (film).
4. **A label that goes around a jar, can or bottle:** `flatten_label.py label --round -60,60,12,88` unrolls the part from -60° to 60°, 12 to 88 mm high. Print it on a part of its own, a `grid(..., solidify=.1)` bent around the front with the radius of the jar plus .1 mm: the thickness grows inward to the jar, and the paper edge shows. What the photo shows beyond about 60° to the side is too squeezed to use: take a second photo or do not film that side.
5. **Compare letter by letter** in `out/label/front-letters.jpg`: photo, lifted, redrawn. Holes in A, O, R, 4 open, accents apart, nothing invented. Never retype in a merely similar font, never let an image generator write.
6. Look at print edges at final size where the carton folds, with the closest camera of the film: they showed teeth there first.

### Check how it fits

- `check_collisions.py -- --fit` reports overlaps and parts that touch nothing, for all pairs with modifiers applied (used on one real product; loose parts were only found on samples). It does **not** report a gap between two neighbors joined through a third part: look at those joints from an angle. Intended contact goes into `fit_allow.json` with a reason and the photo proving it; do not raise the tolerance just to silence it.
- **Rings, links, threaded cords:** `mesh_tools.linking_number(a, b)` is ±1 when two loops really pass through each other, 0 when they lie side by side. Also check clearance over the full swing. (necklace) A small ring cut into its frame even at rest, invisible in the images.
- **Parts that are shown moved** (a card half out, a lid open) need the check at that moment too, also when the shot is a still: `check_collisions.py -- --shot C --frames 60 "card*,housing"`. A card was .7 mm inside its housing in a picture nobody had checked, because nothing moves in a still (film).
- Look at gaps from an angle too; straight on they often disappear. If there seems to be a gap, check the real photo first: the real item may have one. Without a photo, write "unknown", not "fine".

### Color and brightness against the photo (practice run only)

- Only when shape and camera match. Never use light or color to hide a shape error.
- `match_render.py` uses neutral light and the Standard view because AgX shifts colors; keep one view for all measurements. Then `measure_color.py front --regions regions.json`.
- Brightness: the same offset at every step means exposure, fix that first; offsets at the ends mean contrast or highlights. Color: 3-5 small, matte, evenly lit regions per material.
- Fix in this order: exposure (`world` and `power` in `photo_lights.json`, format in the head of `match_render.py`), light color (`color`, `world_color` there), material color, gloss; change only the value that is off. For photos shot in different light, change the file and render one photo at a time.
- **Do not guess lamp powers:** `light_mix.py --photo front` renders each lamp alone; the same command with `--fit` works the powers out from the regions and writes them into `photo_lights.json`. Moved a lamp? Run both again. It keeps the last region of each material aside. If those stay wrong while the others are right, stop turning lights: the material or the shape is wrong (tried on rendered photos only).
- Gloss: compare the width of a highlight with the one in the photo; wider means rougher. Grain of leather, fabric or brushed metal: `lift_grain.py` lifts it from the photo as a tile without a seam. Is it gloss, satin or matte at all? `run_blender.py daylight.py -- --photo photos/phone.jpg` puts the model on a table by a window, beside the owner's snapshot (film, with a script of that project).
- Polished metal and stones mirror the room, so compare only brightness steps and the share of light and dark, then judge by eye.
- No pass mark is known. Record the values of the version the owner approves and use them next time.

### Defect log and a fresh pair of eyes

- **Log:** every spot the owner points out is one row with its crop, what the photo shows and what the model shows. Each round, view **all** rows again in the same crop. Close a row because a new image shows it is gone, not because code changed.
- **Same kind of fault:** one spot reported means checking every place built the same way.
- **Reviewer:** hand a fresh agent (or, without agents, yourself after a break with only the images) the real photos, renders of the same views and the detail table. Do not say what was fixed. It only looks. Give crops at real pixel size enlarged 4-7 times, front, angled and back. Ask for at least the three clearest differences, each with image, place, photo versus model, severity 1-5; if only small ones remain it should say so rather than invent. In one trial this found 8 differences in half a minute, at least 5 of them real.
- Verify each finding on the photo before changing anything; reviewers err too. After fixing, use another fresh reviewer.
- **Work the list from large to small:** camera, outline, medium shapes, brightness of materials, light, signature features, small detail. One change per round, same crop. Two rounds without a clear gain: stop nudging, and question the camera, the base shape, the light or the way the part is built.
- Show the deciding surface early. A leather or a fabric that has to carry the film is reviewed as a close-up before any shot is built.

**Look 2:** close-ups of every important detail beside the photo, same crop, enlarged 4-7 times. This is the cheapest place to catch faults, because a close-up takes seconds to render. State what is not fixed yet. Say the finish in words here, "matte, as in your phone photo", so that it can be contradicted before the lighting is built around it.
