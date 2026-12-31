# What is proven and what is not

The process comes from six films, all of them our own tests: a shoe (15 s, Full HD, approved), a silver necklace with stones (Full HD, delivered, no verdict recorded yet), seasoned popcorn chicken in a printed carton (15 s vertical, approved for its final render after two rounds of the owner's notes), coffee with milk from the cherry to the cup (15 s vertical, Full HD, approved; its first complete version was turned down as "plastic, not real"), a small metal card reader (15 s vertical, Full HD, approved; its first concept was rendered to the end and turned down as off-brand), and an energy drink can for the Lunar New Year (15 s vertical, Full HD, accepted with one fault: sprayed drink vanished in the air). The chicken, the coffee, the can and in part the necklace also show effects for which this version has no tested method ([the list](../SKILL.md#what-this-version-does-not-cover)). Many tools here were written from a film's own project code, generalized, and have passed the self-test. **Unless the first list says so, they have not carried a film in this general form, and no whole film has been made with version 5 yet.** Say so when a result depends on something below. In the notes on these films "the owner" is the maker of this skill, who judged them. They are not official advertising, and TVCKit is not affiliated with the brands behind the products.

What stands here is a measure of how sure something is, not of what may be done. Unproven things are allowed; they are tested alone first. **(untried)** on the other pages means that nobody here has done it in a film yet: what is known about it stands in the table below, or it is in the paragraph "Never made with this process" below that table.

Before the third film a fresh agent took a made-up enamel mug, whose six "photos" were renders, through steps 1-6 to two stills in 39 minutes; 31 of them went into the cameras of a round object, which is why the circle tools exist.

## Tools that carried a film as they were in an earlier version

Many of them have been changed since, above all `render_film.py`, `finish_film.py`, `review_pack.py`, `render_shots.py` and the checks.

On the coffee film, made with version 2: `new_project.py`, `build_parts.py`, `assemble.py`, `run_blender.py`, `render_shots.py`, `scene_kit.py`, `mesh_tools.py`, `music_kit.py`. It did **not** use `render_film.py`, `finish_film.py`, `check_film.py`, `review_pack.py` or the scene checks, so it says nothing about them.

On the card reader film, made with version 3: most of these again, and also `solve_cameras.py`, `match_render.py`, `compare.py`, `odd_views.py`, `render_film.py` (`approve`, `estimate`, `preview`, `full`), `finish_film.py`, `check_film.py`, `review_pack.py`, `check_collisions.py`, `check_framing.py`, `check_motion.py`. The checks found real faults there: a card .7 mm inside its housing, tweezers cutting into a mount, a plug collar turned inside out. `full` stopped once for a difference nobody can see; that is repaired.

On the drink can's film, made with version 4: the same again, and `render_film.py sheet`, `finish_film.py sheet`, `review_pack.py sheet`. The owner decided on the sheet alone, asked for the final render without a clip or a preview, and the time given for it held (render 74 minutes against 71 estimated, finished film ten minutes early).

## Used on a real film, in the film's own form

Fitting a carton to photos, flattening and redrawing its printing, throws and landings, recoil at each beat, slow-motion clock, list of impacts shared by picture and sound, following many pieces by points, colored walls that light nothing, Khronos PBR Neutral for food, shorter shutter for lettering, state table, review gate, strips of consecutive frames for reviewers, crispness measured from 2.5 to 11 kHz.

From the drink can's film: lettering in foil read as the distance to its edge, matte printed metal, stacks of coins thrown up without touching, a glow from thin bright things only, a grade that keeps red red.

## Not yet used on a real product

| Technique | State | Keep it if |
| --- | --- | --- |
| Realism in the gate, stills beside and among photographs | Turned a rejected film into an approved one (coffee, asked by hand); used as it is on the card reader, where nobody called the film unreal | Another material: glass, food, cloth |
| `estimate`: the rendering time | Three films: within 2%, 11% too short, 4% too short | It stays within a tenth |
| `estimate`: the promise for the finished film | Three films: 61 minutes promised and 51 needed, 51 and 38, 112 and about 100. Too long, the safe side | The next films are not late either; only then make the reserve smaller |
| `status`, `pause` | Self-test only | They tell the truth during a real render |
| A Mac, a graphics card that is not from NVIDIA, a whole film on the processor alone | Never tried. The films were made on Windows with an RTX 3060; the self-test also passes on Linux on four processor cores without a card | The self-test passes there and a film is finished |
| `approve --sheet`, `shelve` | Self-test only. The sheet itself carried two films with one owner | The next film is approved with it |
| `Stacks` in `motion_kit.py`, `thin_glow()`, `hold_colors()`, `matte_print()`, `join()`, `stored()` | Code from the drink can's film, made general; checked on samples and on its pictures | Used in another film |
| `daylight.py` | A product as gloss, satin and matte on a table by a window; looked at on one can | An owner answers the question about the finish with it |
| `check_motion.py` POP, NO BLUR | Planted faults found on samples | They warn before an owner does |
| `after-*.jpg`, the row "Afterwards" | Made for the fault that three reviewers had named and the builder had filed as small | The next owner has no remark of this kind |
| Two directions as stills, the brand table | Used once, after a concept had been turned down; the owner answered within two minutes and approved the film | The first concept is accepted |
| `check_framing.py`: SMALL, CROWDED, WORDS, SIDE, COLOR | Written afterwards and run over both concepts of the card reader: the rejected one is reported CROWDED in all five shots, the approved one in none. The limits come from these two films | It warns before an owner does |
| `brand_match.py` | Finds the known lamp of one film (5 degrees: 5.1 and 5.4); leaves out perspective | It also finds a lamp whose place is known in a picture from another film |
| `plate_kit.py` | The film's own shapes, tidied; closed meshes in the self-test | A device built with it |
| `push_home()` | The film's own curve, made general | A click is seen in another film |
| Going on with `full` after a real power cut | The computer went off during a clip, not during a film; the self-test pauses a final render and repairs half-written frames of a preview and a sheet. A `full` that was ended and started again was not tested | It goes on |
| `blink-*.jpg` | Finds a planted jump in a calm shot; run over the finished coffee film it reported nothing in the calm last shot and many drops and grains in the others | It finds a real one |
| A whole film without the owner's feedback ([without-feedback.md](without-feedback.md)) | Done once: called commercial level with four small faults, then the concept was turned down as off-brand. Not passed. The brand table was added because of it | The owner's first reaction needs no list of changes |
| Highlight sweep | Found 0.2-0.35 mm dents on a deliberately dented sample | It shows a ripple the outline did not |
| Floating things (`check_scene.py --floor`), loose parts (`check_collisions.py --fit`) | Planted faults found on samples; overlaps, the other half of `--fit`, were looked for on the card reader | They find real faults without too many false ones |
| Scene check | Planted faults found on samples | Its reminders lead to visible improvements |
| VANISH, STATE: checks for pieces that vanish or lie elsewhere after a cut | Written after the owner's note on the third film; planted faults found on a sample | They find a real one before the owner does |
| `check_collisions.py --marks`, `seat()` and the check for things that hover | Same | Contacts are right the first time |
| Leaving points out, one photo held back | Planted misclick found; held-back photo never tried | It finds a misclick or tells when to stop adjusting |
| Circles and `fit_profile.py` for round products | Correct on a rendered mug and bottle with known truth; never on real photos, whose backgrounds and shadows are messier | Red line on the outline in every photo, fewer minutes than clicking |
| Color and brightness measurement | Used in the practice run on rendered photos (color off by 0.7-2.8); no pass mark | Fewer rounds of color fixes |
| Lamp powers worked out from the photo (`light_mix.py --fit`) | Finds planted powers on a rendered photo | The regions kept aside come out right too |
| Lights one by one, mixed without rendering | Adds up to the full picture on a sample | Fewer relighting renders |
| `edge_scan.py`, `lift_grain.py`, `compare_renders.py` | Correct on samples with known truth | They save a round |
| Lighting in grey | Never tried in a film | Less relighting after materials are on |
| `import_model.py` | Sample object exported and read back | Real files arrive upright, complete, with their materials |
| Approximate cameras by hand, for clothing or a single photo | Never tried | Proportions can be judged beside the photo |
| Recorded simulation played back (`save_motion`, `play_motion`) | Same movement on a sample | Folds in the film are the approved ones |
| `HOLD`: a stretch without movement rendered once | On a sample the kept picture differs from a rendered one by at most 0.3 of 255 | The hold does not look frozen once grain is on |
| `ring`, `bubble`, `pour`, `fizz`, `fry`, `crunch` | Built from formulas, not judged by ear | The owner recognizes the material without being told |
| Targets for effects against music (4-6 dB and so on) | From another project | The owner prefers the new mix of a finished film |
| Safe areas, letter sizes, reading times | Rules of thumb from other projects | No text covered or unread on a real phone |

After using one on a real product, note the outcome in the project's journal so this table can be updated. Drop what does not help.

Never made with this process, in any version: a clear drink in a glass, ice, milk clouding behind glass, foam on beer, running drops, molten wax, food other than fried pieces, smoke, a flame, a hand in the picture, clothing on a body or in several layers, large scenes, characters. Made in a film, but not with the tools of this version: fried food outside its package, coffee with milk, a drink that sprays out of its can, and, apart from what the sentence before names, the rest of [what this version does not cover](../SKILL.md#what-this-version-does-not-cover), except liquid that runs down a wall: that has not been accepted yet. Expect to develop tools for them, and test the hardest part before promising a film.

## Tried and kept

- Fresh independent reviewer: 8 differences named on three stills, at least 5 real and fixed; on the food film the most useful step of all. It still missed lumpy lettering twice, hence the row "lettering" in the review gate.
- Three versions that differ in one thing: the owner decided in one round.
- Keeping Blender open: 2-3 s saved per still, see [machine-and-speed.md](machine-and-speed.md).
- Workbench for the first look at a film: about a third of the time of a small Cycles preview, printing readable.
- **Grain against stripes in dark gradients:** grain .004 left 66-86% of a dark test glow striped, .008 in clumps of 1.5 px none; after a second compression at 5 Mbit/s .012 in clumps none. Show the owner one still with .012 first.
- Interlaced rendering, half-written frame check, resuming: used on whole films.

## Tried and rejected

- **Automatic flicker detection** as a verdict, by comparing each frame with its neighbors: 184 alarms on the necklace, 95 on the approved shoe film. Glossy objects really do change that fast. What remains of it are pictures for the eye, `blink-*.jpg`.
- **Lamp Specular factor in Cycles:** does nothing, only EEVEE reads it.
- **Eevee for drafts:** measured three times. No faster than Cycles at preview size on the food film; twice as fast at Full HD on the drink can, with a flat, dark picture. See [machine-and-speed.md](machine-and-speed.md).
- **OptiX denoiser instead of OpenImageDenoise:** same time, same picture.
- **PNG without compression:** no time saved, files 30% larger.

## Considered and not used

| Not used | Why |
| --- | --- |
| AI services that make 3D models | The point is to build from photos; shapes would be invented |
| AI-drawn missing views | The same; ask for photos or mark it "guessed" |
| An AI video pass at the end | No generated video, and details would change between frames |
| Ready-made light rigs, shot lists, timings | Every film tells its own story |
| Permanent camera shake, anamorphic streaks, black bars | Decoration without a reason; fine when a film has one |
| A score out of 100 as the pass mark | A model scored 93 and still had visible faults |
| Several agents building one product | One Blender at a time, and seams between their work. One builder, one reviewer |
| Controlling Blender interactively through MCP | Hard to repeat exactly, not more accurate |
| The whole film in one scene with camera markers | One fault then touches every shot. Shared files for motion and for whatever lies around give the same continuity and keep shots separate |
| Squash and stretch on stiff things | A paper carton or a bottle does not squash; recoil and a small bounce carry the weight |
| Darkening every background by a fixed percentage | It depends on the product; measure the edge instead |
| 64-512 samples by default | Several times slower, hardly visible |
| Temporal denoising | Risky with moving highlights and metal; only if flicker remains |
| A noise pattern that changes on every frame | The pattern is the same on every frame by default; worth one comparison when grain seems to stick to the glass |
