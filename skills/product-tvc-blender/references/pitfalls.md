# Pitfalls already met

(necklace) marks the second film, (film) the third, a food film in a printed carton, (coffee) the fourth, (reader) the fifth, a small metal card reader, (can) the sixth, an energy drink can for the New Year; the rest is from the first film, from tests in Blender or from the practice run.

## Process

| What went wrong | Why | Instead |
| --- | --- | --- |
| Long render while the product was still wrong; the owner had to stop it | Film started before the product was settled | Finish step 4 first |
| Each small fault meant rebuilding everything | Not split into parts from the start | One file per component from day one |
| Wind and sand version dropped | The effect outshone the product, much was built before asking | Choose by words and stills first |
| "It is taking too long", several times | Silence while waiting | Send images as they are ready, give a clock time |
| Three renders in a row thrown away (film) | Nobody had looked at the stills for lettering, continuity, separation and framing | The review gate in step 6 |
| Dusty, then clean; full, then empty (film) | Every shot was built on its own | State table at every cut |
| Later shots skipped (film) | A second Blender was running | `render_film.py` waits now |
| "Looks like plastic, not real" about a complete film that had passed its review (coffee) | The review had looked for faults, nobody had asked whether it could be a photograph | Realism in the gate, beside a real photograph: [essentials.md](essentials.md#does-it-look-real) |
| 90 minutes promised, more than two and a half hours needed (coffee) | A preview multiplied by pixels; the card was hot and slow in the afternoon | `render_film.py estimate` right before asking, `status` while it runs |
| A finished film turned down as off-brand: "the brand is minimal and clean, and here one loses the product" (reader) | Nobody had compared the idea with the maker's own pages; about three dozen reviewers were asked for realism, story and faults only | `docs/brand-look.md` before the idea, two directions as stills: [step 5](step-5-idea.md) |
| The product lost among props although the camera was close enough (reader) | Only its height was measured | `check_framing.py`: what else is in the picture, and how much of it |
| The final render refused to start after the owner had said yes (reader) | Photographs to compare with were asked for only then | The whole gate now runs before the sheet, the preview and `approve` |
| The new concept would have been mixed with frames and approved stills of the old one (reader) | Both lived in the same folders | `render_film.py shelve --name first-idea` |
| 33 finished frames rendered again after a power cut, and announced as if they were kept (reader) | The still mode of `render_shots.py` always started from zero, and the log was not read | It goes on now when `--out` names a folder; read the line "rendered, skipped" |
| The work lay still for hours after the computer had gone off (reader) | Nothing starts again by itself | Tell the owner before a long render that one short message is enough to go on |
| Timing and gate skipped although both rules were known (coffee) | The film ran through a render queue of its own; only `render_film.py` enforces them | Use it, or keep the same rules by hand |
| The weakest shot got small repairs again and again; the owner pointed at it at once (coffee) | Nobody asked whether a real one looks like that | Photographs of the real machine first; the same fault named twice means rebuild |
| The whole sheet with a glossy can, the real one is matte (can) | Campaign posters taken as evidence | "Finish, and how we know" in the detail table, a phone photo or `daylight.py -- --try` |
| The owner circled faults one by one (necklace) | Only the reported spot was fixed | Check all places of the same kind, go around the whole item before sending |

## Shape

| What went wrong | Why | Instead |
| --- | --- | --- |
| Label and logo built wrong, a raised logo missing | Judged by eye, no list | Detail table, trace from the photo |
| A numeral sunk instead of raised, then too high | Light direction ignored, then exaggerated for visibility | Settle raised or sunk first, keep the true height |
| Lace holes not visible | Holes existed but lace ends lay on top | Check every place where one thing enters another |
| Holes in the mesh empty | The layer beneath was overlooked | Count the layers in an enlarged photo |
| Metal around stones torn into spikes (necklace) | Seats cut with a height map | Cut with real solids |
| Rings only beside each other (necklace) | Built by look | Write "goes into what", check with `linking_number` |
| Opening smaller than in reality (necklace) | It flares forward, only the rear edge was measured | Measure both outlines of a deep hole |
| Small lettering lumpy, seen by the owner at once and by neither reviewer (film) | Lifted from the photo by threshold | `draw_letters.py`, then compare letter by letter |
| Small parts sunk into the surface they lie on (film) | The mesh was inside out: negative signed volume, normals inward | `check_scene.py` and `mesh_tools.check_mesh` report it |
| A plate mirrors as if bent (reader) | No holding loop inside the rounding, so the shading runs across the face | `plate_kit.py`, or a loop .05-.1 mm inside every rounding |
| Every height off by up to .9 mm although the solved cameras fitted within pixels (reader) | Straight-on pictures leave the tilt open; the camera stood 12 degrees aside | Plain scale first, then points with a `plane`: [step 2](step-1-2-photos-cameras.md) |
| A round plug came out as a polygon (reader) | Loft from a section with points only in its corners | `resample()` before `loft` |
| Round part smaller than measured | Subdivision Surface pulls a ring of 12 points in by 4.5% | 32 points or more; 24 still lose 1.1% |
| Odd spot fixed in the wrong object | Guessed what caused it | `probe_pixel.py` |

## Light and render

| What went wrong | Why | Instead |
| --- | --- | --- |
| Silver black, then flat grey (necklace) | Only small lights, then only panels | Large panels alternating with dark |
| Stones dark | 4 bounces | 8 |
| Clear glass throws a black shadow, and what is inside stays dark | Caustics are switched off, so lamps do not shine through glass | Mix a Transparent BSDF in the color of the glass into its material for shadow and diffuse rays (Light Path node), and list the shot in `GLASS` |
| Stones with black centers (necklace) | Transmitted rays hit the dark backdrop | Hide the backdrop from transmission rays |
| Changing image stayed frozen in the film (necklace, can) | Cycles keeps the first content of an overwritten image | `replace_image`, or a new image per frame; single test frames do not reveal it, compare two distant frames of the film |
| A lid that looks black for a second (can) | It mirrored the dark room; the approved still was from later in the shot | Something bright opposite every flat metal face, in every frame |
| Bright orange turned pinkish | AgX | Brand colors and text after the view transform |
| Gold tones turned salmon (film) | Too bright for Khronos too; red walls lighting the product | Less light, `visible_diffuse` off on the walls |
| New materials, same picture (reader) | They live in `product.blend`; `assemble.py` had not run | `render_shots.py` stops now and says so |
| A repaired shot, then every other one refused as outdated (reader) | All shots are made from the same `shots.py` | `sheet` and `full` compare the others and keep them: [step 8](step-8-final.md#changing-a-shot-afterwards) |
| Shadow edge like torn paper (reader) | A lamp under 1 degree wide over fine ribs | Work the angle out from the maker's picture with `brand_match.py`; at 5 degrees it was right |
| Lettering smears at every jolt (film) | Shutter 0.5 | `SHUTTER = {"B": .2}` |
| First and last frame of a shot sharp, the others blurred (film) | Movement keyed only from the first to the last frame | `render_shots.py` pads the keys now; key by hand one frame further |
| Red on red: the product sinks into the wall (film) | Each looked right alone | `check_framing.py -- --pictures still` |
| Grain or light flickers | Unknown until measured; guessing costs a render each time | The table below |
| Label flickers or shows black patches; two materials show through each other | Two faces lie in exactly one plane | Raise one by 0.02-0.05 mm, or print it in the wall's own material |
| Scene black or blown out after changing the scale | Light power does not grow with the scene: k times larger needs k x k times the watts for area, point and spot lights; sun, world and emission stay | `watts(w)`, or `area()` without power |
| Exported file without full BT.709 tags | Recent ffmpeg takes them from the filter chain, not from output options | `finish_film.py` sets them with `setparams`; `check_film.py` verifies |

### Flicker: find the cause before adding samples

Render the same 6 neighboring frames of the spot at final size: `render_shots.py -- --shot A --frames 60-65 --crop 600,300,1000,600`. Change ONE thing, render them again.
Compare neighbors with `compare_renders.py`; it shows where the picture lights up.

| Test | Tells |
| --- | --- |
| `--lock-camera` | Still flickers: light or object. Calm: camera and a texture finer than a pixel; soften the bump or raise the roughness |
| `--cycles seed=1` | The pattern changes: noise, raise `SAMPLES` for that shot, then render it with `--redo` |
| `--cycles use_light_tree=0` | Calm: the light tree picks other lamps from frame to frame, reported by another project with many or linked lamps. Set `bpy.context.scene.cycles.use_light_tree = False` in `build()` for that shot, then `--redo` |
| The same frames without `finish.py` | Calm: our own grain did it |
| Brightness of the spot, frame by frame | Flips between two values: something switches, a shadow, two faces in one place, a mesh. Wanders: noise |

## Motion (film)

| What went wrong | Why | Instead |
| --- | --- | --- |
| Small things stand still while the surface under them jumps | They were not told that it moves | Everything touching a moving surface moves with it; `check_motion.py -- --shot A --on "..."` |
| Small pieces vanish here and appear there at each beat (film, seen by the owner) | They covered two to three times their own width within a frame | One arc of 4 frames or more; VANISH in `check_motion.py` |
| Two independent reviewers missed those pieces (film) | Their pictures were 5 to 11 frames apart, and a moved piece looks normal then | Consecutive frames around every impact and cut (`review_pack.py`), and the measurement above |
| Coins in stacks run through each other as they leap (can) | Each was thrown by itself | `motion_kit.Stacks` |
| Things in the film that nobody rendered as moving: a whole part appears between two frames (can) | It looks right in every still | POP in `check_motion.py` |
| Small pieces lie elsewhere after the cut (film) | Each shot had scattered its own | One movement for the whole film; STATE in `check_framing.py` |
| A piece snaps back to its old place on landing | It flew outward and still turned at contact | Returning pieces go straight up and stop turning: `throw()` |
| Pieces run into each other in the air | The lower ones were faster | The higher a piece lies, the faster it leaves |
| Small pieces fly through the carton wall, 14 of 70 | Small, fast, between two frames; collision checks missed them | `Container.crossed()` on the paths |
| The contents hop twice in a box that stands still | A reused simulation carried more bounces than the shot has beats | Stop the playback after the first bounce |
| Nobody saw the click (reader) | The cards glided to rest | A hold, home in four frames, a little too deep, back: `push_home()` |
| The answer was read as the answer to something else (reader) | It began 16 frames after its cause | 1 to 4 frames, and nothing else in between |
| The landing looks frozen | Nothing gave way | Touch, sink, bounce, rest |
| The box seems to float in slow motion | It lifted 7 mm in a long close-up | Weaker kick in that shot, gap measured per frame |

## Blender and scripts

- Blender reports success even when a script crashed. `run_blender.py` adds `--python-exit-code 1` and demands the `RESULT:` line.
- Blender's own Python has numpy, but no scipy or OpenCV. Do such work outside, save an `.npz`, load it in `shots.py`.
- Blender 5.3.1 crashes when one `libraries.load` call lists the same mesh name several times: load each name once and share it.
- PowerShell 5 reads files without a byte-order mark as the old Windows code page: `Get-Content` followed by `Set-Content` breaks every accent in a script. Change files with Python or an editor.
- PowerShell does not tell `$s` from `$S`: two such variables overwrite each other.
- **An object lands somewhere else after setting its matrix:** `matrix_world` was given a nested list. Always give it a `mathutils.Matrix` (reported for 5.3.0).
- **A quaternion and its negative are the same pose,** but Blender blends the four numbers: a change of sign between two keys makes the object whirl or blur backwards between frames. `key(o, f, quat=...)` keeps the sign, `check_motion.py` reports FLIP.
- **Lettering in 3D:** the bevel makes accents run together, many fonts lack ắ, ẫ, ở altogether (nine tried in one film). Shrink the outline by the bevel's width, look at every accent at final size.
- Never compare rendered files by their hash: PNGs carry dates and render times. Compare pixels.
- Since Blender 5 keyframes are not reachable through `action.fcurves`; use the layers, strips and channelbags.
- New keyframes default to Bezier easing. Choose easing for each move.
- Keying only the two ends of an orbit makes the camera cut across the circle, closer and out of focus halfway. `Camera.orbit` keys the arc on every frame.
- Frames are rendered out of order, so an unbaked simulation never moves. `render_shots.py` bakes rigid bodies, cloth, soft bodies and particles; Blender's own fluid domains did not run on the test machine.
- Clip Start of 0.1 m cuts away close-ups; `Camera` lowers it.
- Rigid Body: fast objects pass through thin floors at 10 substeps, use 60 or more; bounce heights do not follow the setting (a drop of 50 cm at 0.7 should return 24.5 cm and gave 17 to 38), so compare with `drop()` in `motion_kit.py`.

### Blender 5 calls that were renamed or fail quietly

From another project's notes; not all tried here. When unsure, print `thing.bl_rna.properties.keys()`.

| Task | Now |
| --- | --- |
| Geometry Nodes input by script | `getattr(mod.properties.inputs, socket.identifier).value` (5.2 and later) |
| Compositor | `scene.node_tree` is gone; 5.3: `fx = scene.compositor_effects.new("Name"); fx.node_group = group` |
| Sky Texture | Its sun disc now lights the scene; `sun_disc = False` when there is a Sun lamp |
| Boolean solver | FAST is now FLOAT; EXACT is the default; MANIFOLD for closed solids |
| Auto smooth | `bpy.ops.object.shade_smooth_by_angle(angle=...)` |
| Principled BSDF names | Subsurface Weight, Transmission Weight, Coat Weight, Sheen Weight, Specular IOR Level, Emission Color |
| Output format | Set `image_settings.media_type` before `file_format` |
| Mix node | Several sockets share one name: for colors use inputs 0, 6, 7 and output 2 |
| Baking rigid bodies to keys | `bake_to_keyframes` needs a window; step through the frames and key `matrix_world` |

### Reported by another project, not met here

- **An object must jump or be swapped:** put both keys inside the closed shutter, frame f + .40 and f + .45. With shutter 0.5 nothing is recorded between f + .25 and f + .75; a jump keyed on whole frames smears across the picture.
- **A particle cloud that starts over** draws streaks for one frame: hide it on that frame.
- **Subdivision Surface on a round body closed by a single pole point** can take minutes: close it with a tiny ring.
- **A timeline marker with a camera** overrides `scene.camera`; look for one in imported files.
- **A custom property changed by script without a key** does not refresh drivers: call `obj.update_tag()`.
