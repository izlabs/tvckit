---
name: product-tvc-blender
description: Build a finished product commercial (TVC, product film, launch clip, hero stills) entirely in Blender by code, from product photos or materials plus a prompt and an optional reference, with no image or video generation models. Covers products of all kinds - shoes, jewelry, watches, bags, cosmetics, packaged food and drinks, electronics, clothing, furniture, toys. Use it whenever someone wants a 3D product ad, a TVC or product video from photos, a product rebuilt in 3D to match real photos, realistic product stills or renders from Blender, or wants to fix, re-light, re-render or continue such a film, even if they only say "make a video for this product", "dựng TVC", "dựng 3D sản phẩm" or never mention Blender. Not for editing existing footage, talking-head or UI motion graphics, or AI-generated video.
---

# Product TVC in Blender

Turn product photos (or materials), an optional reference and a prompt into a finished commercial: model the product by code until it matches the photos, find an idea that belongs to this product only, light and shoot it in Blender, deliver video with music and text.

**Answer the user in the user's own language.** This skill is in English for precision; messages, notes and on-screen text follow the user. These pages say "film" for short; to the user call the result a commercial, a spot or a TVC, whichever is the trade's word in that language. "The owner" below means the person who ordered the film; in the stories about our earlier films it is the maker of this skill, because those films were our own tests.

No image or video generation models, no AI 3D-model services, no invented views: everything on screen comes from photos, code and materials the user supplied or that carry a clear licence.

## Eight steps, four looks

The owner looks four times. Each look is cheap to correct and prevents an expensive mistake after it, so do not skip one. Looks 3 and 4 may be one when the finished stills of step 5 already showed every place and every light of the film. If the owner has said the film should be made in one go without questions, fresh reviewers look in their place: [without-feedback.md](references/without-feedback.md).

| Step | Do | Read first | Owner |
| --- | --- | --- | --- |
| 1 | Look at the maker's own pages; collect photos of the product and of every prop; fill the detail table, finish (gloss, satin or matte) included | [step-1-2-photos-cameras.md](references/step-1-2-photos-cameras.md) | Ask for missing views at once |
| 2 | Solve the camera of every photo | same | |
| 3 | Model the overall shape in grey, compare with the photos | [step-3-4-model.md](references/step-3-4-model.md) | **Look 1:** photo beside model, 2-3 views |
| 4 | Build each real component, check fit, color, hidden faults | same | **Look 2:** close-ups beside the photos |
| 5 | Write down how the brand shows itself, find ideas that fit it, show two directions as 2-3 finished stills each | [step-5-idea.md](references/step-5-idea.md) | **Chooses one** |
| 6 | One final-quality still per shot | [step-6-7-stills-preview.md](references/step-6-7-stills-preview.md) | **Look 3** |
| 7 | The whole film before it is rendered: a sheet in final quality, 4 pictures a second, with a clip of what moves; or a small preview | same | **Look 4: a clear OK** |
| 8 | Final render, checks, delivery | [step-8-final.md](references/step-8-final.md) | Receives the film |

Finish the product before starting the film. The first film made this way did it in the other order and threw away a half-finished render, a draft film and two settings.

The product model outlives the idea. When a finished concept was turned down, the next film of the same product took two and a half hours of work, because nothing in steps 1-4 had to be done again.

If the user already has an approved 3D model, bring it in with `import_model.py` and start at step 5. If they only want stills, stop after step 6. If something in a finished film is wrong, go to "Fixing" below.

## Rules that hold in every step

1. **The goal is fixed: it must look real.** Material and light have to pass for a photograph, and nothing may look like plastic that is not. Ask it of every still beside a real photograph, before the owner does: [essentials.md](references/essentials.md#does-it-look-real). Two exceptions: the owner wants a style of its own (cartoon, clay), or the product is plastic.
2. **The way there is free.** Angle, color, setting, story and technique come out of this product. Recipes and numbers in this skill are ways that once worked; where one does not get the picture there, leave it and find another.
3. **Every film tells its own story, in the brand's own manner.** Never reuse the last film's idea, shot order or camera, and take a new setting and light unless they are the maker's own. If another product could be swapped in unnoticed, the idea is not there yet. Unless the owner wants a new look, a film in which the maker would not recognize their own is the wrong one, however well it is made: one film passed every check, looked real, and was turned down in one sentence because its props and warm table did not suit a brand that is all about clean and few things.
4. **Measure, but good numbers are not likeness.** Always render through the photo's own camera and look at real pixel size. A small outline error says nothing about a wrong hole or step inside it.
5. **When fixing, rebuild only the part that is wrong.** Everything else stays cached. The tools work this way: one real component is one file, and only parts whose result changed are rebuilt.
6. **No long render without a clear OK, and no time that was not measured.** Quality comes before speed, but the owner must always know when something will be ready. `render_film.py estimate` times final-size frames of every shot on a card that is already hot; tell the owner when the *finished film* is ready, and correct it as soon as it slips (`render_film.py status`). Never work it out from a preview: a film promised in 90 minutes that way took more than 2 hours and a half. The final render asks for the owner's approval sentence; never invent one. What the owner decides on costs about a third of the film or less: the sheet and the clip of step 7.
7. **Cause and effect.** What touches gets a reaction, a shadow and a trace; nothing passes through anything; light behaves the way the material demands and comes from somewhere that exists in the scene. What one shot leaves behind, the next one starts with. Ask of everything that appears: where is it one second later, and what trace does it leave?
8. **An empty result is not a pass.** Every script ends with a line `RESULT: ...` that says how much it checked. No such line means it failed. Try a new check on a deliberately broken scene before trusting it.
9. **Two identical results after a change mean the change did not apply.** Change something that must be visible and test again.
10. **Look at your own pictures before the owner does.** Lettering, continuity, separation from the background, framing, realism, and what happens afterwards: `docs/review.md` must be filled in before a film, a sheet or a preview renders. Owners find in one second what a check never measured.
11. **Few images, but finished ones.** Owners judge by finish. On the way there show two or three stills with real light and material instead of many rough drafts, and send each as soon as it exists; at Look 3 one per shot.
12. **The first sheet or preview of the whole film goes to strangers, the second to the owner.** Fresh reviewers look, the faults are repaired, then the owner sees it. Single stills on the way go to the owner as soon as you have looked at them yourself. Between the owner's OK and the render nothing is changed.

Rules 6 and 10 are enforced by `render_film.py`. **They hold just as much when a script or queue of your own renders the film.** The one film that went around the tool skipped both, and both went wrong.

## Setting up

This is version 5.0.0. Needs Blender 5.x (tested on 5.3.1), Python 3.10+ with `numpy scipy opencv-python pillow` (and `shapely` for plates with slots and holes), and `ffmpeg` 5.1 or newer on PATH. Blender is found automatically; otherwise set `BLENDER_EXE` or `"blender"` in `project.json`.

If `pip` refuses with "externally managed environment", make a virtual environment at `~/.tvckit-venv`, install the packages there and run every script with its Python (`~/.tvckit-venv/bin/python`, on Windows `~/.tvckit-venv/Scripts/python.exe`). Look for that folder at the start of each session: when it exists, `python` in all commands of this skill means the one inside it. Otherwise write `python3` where the system knows no `python`, as on a Mac and on many Linux systems.

    python <skill>/scripts/self_test.py                                   # once per machine and Blender version, about 10 minutes
    python <skill>/scripts/new_project.py <folder> --name "Product name" [--size 1080x1920] [--view neutral]

Work in a folder of its own, never inside the skill. Run scripts from the project folder, and the project's own `motion.py`, `music.py` and tools with `run_python.py motion.py`, which lets them find the skill's modules. What the project files look like, with working examples: [project-files.md](references/project-files.md). **Every command of the whole way on one page, and what to run again after a change: [run-order.md](references/run-order.md).** Render times, settings and memory: [machine-and-speed.md](references/machine-and-speed.md).

Only one Blender runs at a time; `run_blender.py` enforces it, because two at once exhausted 16 GB of RAM. Work that needs no Blender (tracing, music, camera solving) can run alongside.

## Tools

Each script explains itself in its first lines; read those before first use. Scripts marked B run inside Blender: `python run_blender.py [--warm] <script> -- <options>`.

| For | Scripts |
| --- | --- |
| Photos and cameras | `crop_grid.py` enlarges a crop with coordinates · `solve_cameras.py` · `fit_box.py` cartons and tubs from clicked corners · `fit_profile.py` wall profile of cups, bottles, jars |
| Modeling | `mesh_tools.py` shapes · `build_parts.py` rebuilds what changed · `assemble.py` B · `import_model.py` B brings in a finished 3D file · `plate_kit.py` flat parts with slots and holes, pressed bars, blocks |
| Printing | `flatten_label.py` lifts labels and printing flat from photos · `draw_letters.py` redraws small lettering and logos cleanly |
| Matching the brand | `brand_match.py` ground, shadow and metal of a finished frame against the maker's own picture, height and width of the lamp |
| Matching the photos | `match_render.py` B · `compare.py` · `edge_scan.py` inner edges · `highlight_sweep.py` B · `odd_views.py` sides no photo shows · `measure_color.py` · `light_mix.py` lamps from the photo · `daylight.py` B the product on a table by a window, beside a phone photo or as gloss, satin and matte · `lift_grain.py` surface grain · `probe_pixel.py` B names the object under a pixel |
| Motion | `motion_kit.py` falls, bounces, throws, stacks thrown up, recoil, a push into a slot, slow motion, impact marks |
| Checking the scene | `check_scene.py` B · `check_collisions.py` B · `check_motion.py` B snaps, things that vanish or pop up, things left behind · `check_framing.py` B size and crops, what competes with the product, separation, cuts, what lies elsewhere after a cut |
| Shots | `scene_kit.py` camera, lights, backdrop, painted distance, environments · `render_shots.py` B stills, and with `--shot A --save-blend out/A.blend` a shot with its set, lights and camera to open in Blender · `light_mix.py` lamps one by one · `render_film.py` look, sheet, approve, estimate, preview, full, status, pause, resume, shelve |
| Looking | `review_pack.py` review pictures, stills beside photographs, spots that blink, the gate · `contact_sheet.py` many images on one labeled sheet · `compare_renders.py` where two pictures differ |
| Finishing | `music_kit.py` · `finish_kit.py` text, glow, grain, brand colors held · `finish_film.py` graded stills, the owner's sheet and clip, export · `check_film.py` · `run_python.py` runs a project's own file |

`--warm` keeps one Blender open in the background: it saves 2-3 s per try while adjusting stills. Stop it before a film render (`run_blender.py --worker stop`; `--worker kill` when it no longer answers).

The scripts are a starting point, not a limit. When a product needs a shape or effect they lack, write it in the project folder.

## Essentials of the craft

[references/essentials.md](references/essentials.md) is one page with what every film needs: idea, shape and materials, light, camera, motion and physics, color, edit, sound and text, and the questions that tell whether a picture looks real. Read it whole before step 3, and the matching part again before each later step. Its numbers are first values; the still beside a real photograph decides.

Marks on the pages: (film) means learned on one of our own films, (necklace) on the second one, (untried) that nobody here has done it in a film yet.

## What this version does not cover

Liquids, in the air, running down a wall or in a glass, ice, condensation, foam, steam, crusts, powder, heaps, food outside its package, breaking things and light spots thrown by cut stones have no tested method here. Say so once, as early as you can see it: in your first message when the product itself is one of these, such as an open drink, before anything is modeled; otherwise before the idea is approved. Offer an idea without it. When the product itself is the effect there is no such idea: say that plainly, and let the owner choose between an untested try, one still first, and stopping here. A closed bottle whose liquid stands still behind glass can be tried, but it is untested too: make one still of it before the idea is approved.

Note in `docs/journal.md` that it was said, and do not repeat it at every step.

If the owner wants the effect, test it alone first: one still, then two seconds of movement. Say at delivery that it was untested.


## Fixing

0. **Find what really causes the remark.** The owner is right that something is wrong, but may name another cause than the true one. Open the frames and measure, then say what you found and what you will change. In one film two things that had been named as faults measured correct and were left alone.
1. Find in the real photo why it differs. For a spot with no obvious cause, `probe_pixel.py` tells which object it is; guessing led to fixing the wrong one.
2. Write it into `docs/defect-log.md` and look for every place built the same way. Owners should not have to circle the same fault twice.
3. Change that part only, `build_parts.py`, `assemble.py`, then render the same crop again beside the photo.
4. In a film, re-render only affected shots. Before the OK: `render_film.py sheet --shots B` (or `preview --shots B --redo`, if a preview was made). After it the order in [step-8-final.md](references/step-8-final.md#changing-a-shot-afterwards). If a shot changed length, every later shot moves too; the script names the ones to render again. After the export only frames of the repaired shot may appear in the list of changed frames.
5. Two rounds without a clear gain: stop nudging values. Question the camera, the base shape, the light setup or the way that part is built, or ask.
6. **The whole concept is turned down?** Keep the product, put the rest aside: `render_film.py shelve --name first-idea` moves everything rendered for it into `out/versions/first-idea` with a copy of its code. Props that were built as files in `parts/` belong to the old idea: move those files there too, then `build_parts.py` and `assemble.py`; what stays counts as product in the next film. Then step 5 again, from the brand's own look.

## When to read the other files

- [without-feedback.md](references/without-feedback.md): the owner wants the finished film without being asked in between.
- [pitfalls.md](references/pitfalls.md): faults already met and their cause. Read before step 4 and again before step 6, or when something looks inexplicably wrong.
- [unproven.md](references/unproven.md): which techniques here have not been tried on a real product, and what was tried and rejected. Read before relying on a check, and tell the owner when a result rests on one.
- [licensing.md](references/licensing.md): before you publish or deliver a film, pass the skill on, or use code, models, fonts or music from elsewhere.

## Working with the owner

- Show the real photo and the model side by side, labeled, same crop. It is read faster than any description.
- Say plainly what still differs, what was guessed because no photo shows it, and what has not been checked.
- When waiting is needed, give the finish time and send something finished as soon as it exists. Silence was the most frequent complaint.
- Ask only what the photos and the prompt cannot answer; choose sensible defaults for the rest and say which.
