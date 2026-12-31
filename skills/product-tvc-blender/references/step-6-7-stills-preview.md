# Steps 6 and 7: stills, then a look at the whole film

Read in [essentials.md](essentials.md) the parts on [light](essentials.md#light), [camera](essentials.md#camera) and [color](essentials.md#color) before the stills, on [motion](essentials.md#motion-and-physics) and [sound](essentials.md#edit-sound-and-text) before anything moves, and [Does it look real?](essentials.md#does-it-look-real) before the gate. (necklace) means learned on the second film, (film) on one of the later ones, (untried) means nobody here has done it in a film yet: [unproven.md](unproven.md).

## Step 6. One final-quality still per shot

### First the movement, for yourself

Write `shots.py` ([project-files.md](project-files.md)), then see the whole film before setting a single light:

    python render_film.py look                                  # Workbench: out/look.mp4, under a second per frame, printing included
    python run_blender.py --warm check_framing.py --            # crops, end of the set, cuts that stumble, things that lie elsewhere after a cut
    python run_blender.py --warm check_motion.py -- --shot A    # snaps, pieces that vanish and reappear, things left behind, a film that opens without movement

It shows composition, timing, crops, lettering and cuts, not light. The owner does not see it. (Why not Eevee: [machine-and-speed.md](machine-and-speed.md#which-engine-for-a-draft).)

- **Now, before any finished still, do points 1 to 3 of [step 7](#step-7-the-whole-film-before-it-is-rendered):** the proof of the hardest moment, the collisions, the music. Each can change the length of a shot or the place of a cut, and then the stills of all later shots would have to be made again.
- Place things with `seat()`, do not type resting heights; then `check_scene.py -- --shot A --frame 40 --seat "carton,table"`.
- **Let a fresh pair of eyes read the code of a shot before its first real render:** units, frame numbers, which light is linked to what, what moves with what. On the coffee film 11 of 16 such remarks were right, and each would have cost a render (film).
- `check_framing.py` complains about something you want: say so in `shots.py` with `MAY_CROP`, `MAY_BE_SMALL`, `OPEN`, `CUT_OK` or `LATER`.
- **Is the product big enough, and is it alone enough?** Height alone misleads: a flat product in a vertical film had 23% of the height and 85% of the width. The script prints height, width and area, and lists what else is in the picture with its share. For the shot that presents the product, compare with the share it has in the maker's film or campaign pictures (not in the white shop cut-out); every other shot is as wide as its sentence needs. The only numbers so far come from one small product: in a rejected film other things took 66-87% of every shot and the product 1-3%, in the approved one 2-6% and 10-33%. A shot that tells of something else (a hillside, a grinder) will be reported too: then say to yourself what it is for, and put it into `MAY_BE_SMALL`.
- **Let a stranger look at this rough film once,** before any still is made: what happens, in which order, what changes from the first to the last picture of every shot? Six rounds on stills passed a film whose third shot did not show its sentence, because stills are judged one by one (film).

### Then light and material

    python run_blender.py --warm render_shots.py -- --shot A --frames 24 --grey
    python run_blender.py --warm render_shots.py -- --shot A --frames 24
    python run_blender.py --warm render_shots.py -- --shot A --frames 24 --crop 600,300,1000,600
    python run_blender.py --warm check_scene.py -- --shot A --floor backdrop

Stills use the same settings as the final film, so an approved still is what the film will look like. A crop costs only its share of the frame; judge lettering, edges and materials on it. Glow, grain and vignette can be judged on whole frames only. A close-up of gems or glass may need more than 20 samples: write the number into `SAMPLES` in `shots.py`. A value typed only as `--samples` is not remembered, and the final render would drop back to 20; the tool says so when the two differ. Stills are always rendered anew; frames sent into a folder of their own with `--out` are kept, so after an interruption the same command goes on. A changed `materials.py` does nothing before `assemble.py` has run: `render_shots.py` stops and says so.

- **Place lights while everything is grey** (untried): only then is it clear whether the light is right. Polished metal is the exception; it only shows with its real material and something to mirror.
- **First compare the picture, then the material.** Before the first still of a shot, look at its photograph of a real one: how many millimeters wide is it, how high does the camera stand, where does the light come from, how dark is the darkest quarter? A shot that starts there needs few rounds; one that starts with materials on an evenly lit table ended as "plastic" (film).
- **Unbalanced, or a highlight from nowhere?** Look at every light alone: `light_mix.py A 24`, then mix on the finished pictures without rendering, and copy the strengths.
- The shoe film's light, as one example: dark room, one warm source behind, one narrow strip moving over the surface, one rim. A moving strip brings material to life more than a fixed light.
- **Is a shot meant to match one of the maker's pictures,** on a plain ground and seen from (nearly) straight above? Then measure instead of feeling. Write `finish.py` first and run `finish_film.py still`, because the maker's picture is a finished one too: `brand_match.py` reads ground, shadow and metal in the same places of both pictures, the height of the lamp from the length of the shadow, and its width from the shadow's soft edge. Its first lines say how to mark the places.
- **The same part, the same tone in every shot.** With one set of lamps grey metal turned silver in the one shot that looked along its mirror direction (film). `check_framing.py -- --pictures still` compares the brightness of each part between the shots and says COLOR. It reads every still a shot has; whether the product stands out it judges best on the last frame.
- **New light or another distance: judge every material again.** A cable and a brushed steel that were right in soft light looked like rope and plastic under a hard sun (film).
- Keep the product's true color. Colored light belongs on the background and rims. Text, logo and brand colors are added after the view transform (`finish.py`), because AgX turns bright orange pinkish.
- Lens and aperture depend on size. Objects of about 10-40 cm: 70-100 mm, f/9 to f/16. Rings and other tiny items: f/32 or more, or almost everything is out of focus. Rooms, furniture and figures meant to look big: 24-50 mm.
- Distance, sky, a far room: paint it with numpy and hang it up with `scenery` in `scene_kit.py`. It lights nothing, so light the scene to match it.
- Small debossed text needs its own check in film light; it can read well in the comparison and vanish in the film.
- **Unsure about light or material? Make three versions that differ in one thing only**, same crop, different enough to see. If all three share a fault, its cause is elsewhere. Tried: the owner chose at once, and not the version we would have recommended.
- **Is a small difference real?** Render the old version again with another noise pattern (`render_shots.py`, option `--cycles seed=1`). Then `compare_renders.py old.png new.png --same again.png`. If plain noise differs as much, nothing is proven. The numbers say where two pictures differ, not which is better.
- **Before settling on a still, view it four ways:** the full frame, a crop at real pixel size, 6 consecutive frames at the glossiest spot, and the whole frame very small to see where the eye goes.

### The gate: review your own stills

Write `finish.py` first ([project-files.md](project-files.md), Finishing). Without one, skip the first command; `review_pack.py` then shows the ungraded stills.

    python finish_film.py still
    python review_pack.py stills

Only stills made after the last change belong here: older ones in `out/still` show another light and are taken for faults of the film. `review_pack.py` leaves them out or names them.

This makes the pictures (full, real pixels, every still beside the next one, every still beside its photograph of a real one, all of them tiny), a lineup of stills and photographs without names, and an empty table, `docs/review.md`. Fill in one row per shot: **lettering** read letter by letter, **continuity** with the shots before and after against the state table, **separation** of the product from its background, **framing**, **afterwards** (everything that appears: where is it one second later, and what trace does it leave?), and **realism**: beside a real photograph, could this be one, and if not, what gives it away? Which photograph belongs to which shot stands in `REAL` in `shots.py` ([how to write it](project-files.md#shots)). Take the same kind of thing, about as close, in similar light, in a real place; a white shop cut-out tells shape and color, not light. What to ask when a still fails: [essentials.md](essentials.md#does-it-look-real). A cell that names a fault starts with the word `fault`. `render_film.py` refuses to render a film while a row is empty or at fault, or when a still is newer than the review. Three renders in a row were thrown away because nobody had looked at the stills this way; the gate costs minutes, a render an hour. A fourth film passed a careful search for faults and was turned down as "not real", because that question had not been asked.

**Every shot gets its own still here,** also when the owner saw only two or three on the way. A shot nobody looked at in final size had to be rendered twice.

Then give the pictures, not your worries, to a fresh reviewer as in step 4: light, material, contact shadows, lettering. First the lineup, before the reviewer has seen which pictures are ours: hand over the folder that `review_pack.py stills` prints, a copy with a neutral name, not the one in the project, whose path gives the answer away. It needs photographs of at least two real things in `REAL`; without them use the questions in [essentials.md](essentials.md#does-it-look-real). Words count, not marks: ask what gives a picture away, not for points out of ten. When two reviewers who do not know of each other name the same spot, fix it, even if both call it small. **Blind retelling:** one contact sheet with a neutral file name, no brief, no shot names. The reviewer tells in order what is there, what happens and what causes what. Whatever is not named without being asked is not in the film yet.

`finish_film.py still` applies `finish.py` to the images in `out/still` and writes `out/still-graded/`. Send those. For the shot with the name or logo, pick a frame where it is fully visible.

**Look 3:** one graded still per shot at the film's full size. **Did the finished stills of step 5 already show every place and every light of the film?** Then Look 3 and Look 4 may be one: review these stills with strangers only, and send the sheet of step 7 next. When the owner says yes to stills: `render_film.py approve --approved "their words"` keeps exactly these pictures, in place of older ones, and later renders are compared with them. Did the owner see only some of the pictures in `out/still`? Name those: `--frames 24,72`.

### Metal and stones

Polished metal needs something to mirror (`light_card`). A shot with stones, glass or linked metal goes into `GLASS`. The faults met so far and their cures: [pitfalls.md](pitfalls.md#light-and-render).

## Step 7. The whole film, before it is rendered

Two ways to let the owner decide. **Start from the sheet:** it shows the film as it will be, at its final size and quality, for about a third of the cost. What moves goes into the clip. Where movement carries the film (camera, rhythm, cloth, things that fall), let the clip cover those shots whole, or take the preview. Either way say which movement the owner has not seen.

| | Sheet and clip | Preview |
| --- | --- | --- |
| What the owner gets | One picture: the whole film, 4 frames a second, final size and quality, with its time in seconds under each frame. And a clip of the moments in which something touches, with sound, 720 on the short side (`--size 1080` for more, which takes longer) | The whole film, half size or 720p, with sound |
| Shows | Light, material, lettering, story, order. The clip: click, stop, swing | Rhythm, camera paths, everything in between |
| Does not show | Movement outside the clip | Small faults; shimmer |
| Cost, one 15 s film | 60 frames 5.0 min and 126 clip frames 4.9 min; the film itself 32.5 min | about a quarter of the pixels, on every frame |
| Tried | One owner, two films; asked for by that owner | Four films |

Everything below holds for both; only point 4 differs.

1. **Proof of the hardest moment first.** When something opens, folds, flies or lands, render about 3 seconds around it with final settings into a folder of its own, before finishing the other shots: `render_shots.py -- --shot C --frames 252-323 --mode full --out out/proof`; interrupted, the same command goes on. Watch it once at normal speed, then frame by frame around the impact. When something opens or folds, look at the halfway state first; it fails most often. What does not hold up is fixed now, or that shot becomes wider, shorter or faster. For a film of up to three simple shots the preview does this job.
2. **Collisions,** on every frame and between frames, because motion blur samples in between (whole frames only when `frame()` in `shots.py` places things): `check_collisions.py -- --shot B "lid*,body" "lid*,floor"`. Each argument is one pair, the moving object first. Many pieces: add `--points 1500 --rest 0`. Impacts: `--marks`. Cloth and shape keys are rebuilt at every check; add `--deform` when something changes shape in another way.
3. **Music:** write `music.py` with `music_kit.py`, a tune and sounds for this film. Do it before locking motion, since cuts and impacts sit on beats. Its report says which hits drown in the music or vanish on a phone.
   **Runs of neighboring frames** show what stills and a sheet cannot: 10 to 20 in a row per shot at a third of the size, wherever something moves fast (`render_shots.py -- --shot C --frames 96-112 --scale .33 --mode full --out out/run`, then `contact_sheet.py`). For one film that took 9 minutes and showed the same as a small preview, which would have cost nearly as much as the film (film).
4. **Sheet and clip.** First put `NAMES` (a word or two per shot for the owner), `INTENT`, `REAL` and `FIXED` into `shots.py`; an edit after the sheet costs a comparison of every shot. Then:

       python render_film.py sheet                     # out/sheet and out/clip; the clip takes a second around every impact in marks.json, or --clip 24-149
       python finish_film.py sheet                     # out/<name>-sheet.jpg, out/<name>-clip.mp4 with the music of the same seconds
       python review_pack.py sheet                     # the strips and briefs for the reviewers

   `render_film.py sheet` goes on where it stopped, with the options of last time (frame numbers given to `--clip` are dropped when the film gets another length, and the script says so). Something that only ticks along with the music is left out of the clip, and the script says so; name its frames with `--clip` if it is part of the picture. The owner wants the sheet alone, no video? `--clip none`; run the neighboring frames for yourself all the same. `finish_film.py sheet --slow 4` adds a slow clip, good for a click or a drop.

   **After a change to shot B:** `render_film.py sheet --shots B`. B is rendered from zero; the other shots are compared with a few new frames and kept when they look the same. Without `--shots` every shot is compared and only what differs is rendered. Then the other two commands again.
   **Did a length or a cut move?** First the frames in `motion.py` and the length in `music.py`, then `run_python.py motion.py`, `run_python.py music.py`, then the sheet. Every later shot moves too and is rendered again. And `render_film.py estimate`, because the time you gave no longer holds.

   **Or a preview:** `render_film.py preview` renders every frame at half size (960x540 for a Full HD project), 16 samples; `--size 720` gives a 720p preview. About 1 s per frame for leather and fabric at half size; metal and stones take much longer, so time them. To see the whole film after an eighth of the time, run it with `--skim` first (every 8th frame of every shot) and look at the frames with `contact_sheet.py`; the normal command then keeps those frames and fills in the rest.
   `finish_film.py preview` adds grade, text and music, exports and checks.
5. **The first one goes to strangers, not to the owner.** In the card reader's film four reviewers and one who tried to refute them looked at the first sheet: 13 points worth repairing, 14 minutes of repair, no fault that stopped the film. The owner got the second one.
6. **Review it:** `review_pack.py sheet` or `review_pack.py preview` makes strips of every shot, both sides of every cut, 12 consecutive frames around every impact, and the spots that change from one frame to the next while all is calm around them. Strips named `after-` show the two seconds after every impact, across the cut: that is where something that simply vanishes is seen. Things a still never shows: small pieces that vanish here and appear there, something left behind by the surface it lies on, a snap back to the old place, a landing without a bounce, two states that do not fit across a cut. With a sheet the eight frames around every cut are rendered too, but not with `--clip none`: then render the last four frames of one shot and the first four of the next yourself, as in point 3, and look at them side by side. Impacts are only looked at inside the clip, and spots that blink only in shots the clip covers whole; `review_pack.py` names what it could not look at.
7. **Shimmer:** a preview is small and averages it away, a sheet has no neighboring frames. Render 6 consecutive frames of the glossiest and the darkest spot at final size (`render_shots.py`, option `--crop`). Then compare neighbors with `compare_renders.py`. `blink-*.jpg` from the review pack catches a spot that jumps in a calm shot; in a shot full of glints or small moving things it cannot tell a fault from life, so look.
8. **Two fresh reviewers.** The fault finder gets the review pictures. The viewer gets only the film strips and `viewer-1.md`: one sentence for every shot, what is sold, where they would have scrolled on. The sentences from `INTENT` stand in `viewer-2.md`; the viewer never sees them before a written answer, the fault finder does. Do not tell either what worries you. It is one opinion, not an audience test. Both files exist only after `review_pack.py sheet` or `preview`.
9. **How long will the final take?** `render_film.py estimate` needs no approval. It warms the card up, times final-size frames spread over every shot, adds the finishing and a fifth, and gives a clock time for the *finished film*. Quote that and nothing else: not a preview multiplied by pixels, not a time measured in the morning, not the bare rendering. Why: [machine-and-speed.md](machine-and-speed.md#a-hot-card-is-a-slow-card). It holds for a render queue of your own too. After a change the owner asked for, it says that shot is no longer the approved still and ends as failed: the time holds all the same, and the approval after the OK replaces the old still. **Then open one frame of every shot from `out/estimate`** at full size and real pixels, also of shots the owner has not seen: flat facets on a curve, a jagged edge, a blunt end. Found now it costs one still, after the OK a new sheet.

Neither shows faults in small details for certain, which is why step 4 cannot be skipped.

**Look 4:** send it with four short things: what the film tells, in three sentences; what was taken from the brand; what is a guess; and the measured time until the finished film is ready. Then wait for a clear OK. "Looks nice" with a list of changes is not one: make the changes, a new sheet of those shots (point 4), send again. After the OK:

    python render_film.py approve --sheet --approved "their words"      # after a sheet: its frame nearest the middle of every shot becomes the approved still
    python render_film.py approve --approved "their words"              # after a preview, or when stills were approved

**From here to the render nothing is changed.** An idea for a small improvement now means a new sheet of that shot, not a silent edit. `approve`, `sheet`, `preview` and `full` all want the review table, `REAL`, the brand notes and the column Finish in `docs/detail-table.md` filled in, so do that before the owner is asked: a film that refuses to start after the owner has said yes is a poor moment to look for photographs. For a technical test, never for something the owner gets, `--no-review "why"` goes past that gate and writes the reason into the journal.
