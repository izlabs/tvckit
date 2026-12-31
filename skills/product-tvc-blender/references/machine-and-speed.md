# Machine, settings, time

All times measured on one laptop: RTX 3060 6 GB, 16 GB RAM, Blender 5.3.1. On other machines run `render_film.py estimate` and trust that. Every render log names the graphics card Cycles really uses. A card is not required: [Without a graphics card](#without-a-graphics-card).

## Settings

Cycles on the GPU (OptiX where available), OpenImageDenoise, motion blur on, AgX Medium High Contrast; Khronos PBR Neutral for food and packaging in its original colors. For comparison with web photos: Standard view.

| Content | Samples | Noise limit | Bounces (total / diffuse / glossy) |
| --- | --- | --- | --- |
| Leather, fabric, rubber (proven); plastic (not tested by itself) | 20 | 0.06 | 4 / 2 / 2 |
| Gems, glass (`GLASS` in shots.py) | start at 20-48, judge on a close-up, then write it into `SAMPLES` in shots.py | 0.02 | 8 |
| Polished metal with links, hollows or an inside surface; rooms lit by bounced light | 20 | 0.02 | not proven at 4 / 2 / 2: list the shot in `GLASS` and compare one frame with and without |
| Preview | 16, half size | as above | as above |

More samples were hardly visible on the shoe: 72, 40 and 20 looked almost the same. Clear stones need 8 bounces; more did not help.

## Whole films

| 360 frames | Time |
| --- | --- |
| Shoe, Full HD, 20 samples | estimated 22 min, really 26 |
| Shoe, Full HD, 72 samples | about 58 min |
| Shoe, 720p, 20 samples, upscaled | about 10 min, leather, mesh and thread softer |
| Shoe, preview 960x540, 16 samples | 7-8 min |
| Silver and stones, 720p, 48 samples, 20 bounces | 25 min |
| Silver and stones, Full HD, 96 samples, 370 frames | 55 min |
| Coffee: wet close-ups 22-140 mm wide, 720p, 64-128 samples, noise limit .02, 8 bounces | 31 min |
| The same in Full HD | 109 min of rendering; 154 min with pauses for tests, a shot rendered twice, starts of Blender and finishing |
| Card reader: plain metal on an empty ground, Full HD, 96 samples | 32.5 min of rendering, 33.1 estimated; finished film after 38 min, 51 promised |
| The rejected version of it, with laptop, glass and slides | 44 min of rendering, 39 estimated; finished film after 51 min, 61 promised |
| Its sheet, 60 frames in Full HD, and its clip, 126 frames at 720p | 5.0 and 4.9 min |
| Drink can with spray, lightning and gold, Full HD, 32-40 samples | 74 min of rendering, 71 estimated; finished film after about 100 min, 112 promised |

- The shoe film took 18% longer than its estimate, hence the 20% the tool adds. Since `estimate` times every shot on a hot card, the rendering took 2% less than estimated in one film and 13% and 4% more in the others, and the promise for the finished film was too long all three times. That is the safe side; three films are no reason to lower it.
- The estimate itself takes about 4 minutes for six shots.
- In the coffee film the dearest shot cost six times as much per frame as the cheapest (36 against 6 s in Full HD). That is why every shot is timed.
- Wide shots that show the room took 4.5-4.9 s per frame, close-ups 3.7-4.1.
- Shots differ a lot: plan the closest and the glossiest one first.

## A hot card is a slow card

The coffee film was announced as "about an hour and a half", 720p times the pixels plus a fifth, and took more than two and a half hours. The pixels were not the mistake. Measured afterwards on five of its shots, same samples, same hot card: Full HD costs about 2 times a 720p frame, single frames 1.4 to 2.3 times, about what 2.25 times as many pixels would suggest. But the preview had run at night at full speed, and the final ran in the afternoon while the laptop's card held itself at 900 instead of 1,400 MHz to stay below 87 °C. It drops there within about 40 seconds of work. The lower clock explains a factor of about 1.6; the preview had been 1.5 to 4 times as fast, and where the rest went was not found out. On top of that, 45 of the 154 minutes were not the film at all: 26 for test renders in between, 11 for restarts and a shot done twice, 8 for finishing. So:

- **Time right before asking, on a card that has been working for a minute** (`render_film.py estimate`, option `--warm`), never from a preview or another time of day.
- **Follow the pace while it runs** (`render_film.py status`). The first shot already tells whether the promise holds.
- `full` writes promised and real time into `docs/journal.md`. A film rendered some other way needs those two lines by hand, or nobody learns from it.
- A laptop on its power supply, raised at the back, in a cool room is the cheapest upgrade. Do not change the owner's power or driver settings without asking.
- More than 64 samples were used in that film without a comparison against 48. Try one frame each before paying for them.

## Which engine for a draft

Measured on one real shot of the food film, four consecutive frames, seconds per frame after the first:

| | 720 x 1280 | 1080 x 1920 |
| --- | --- | --- |
| Workbench | 0.7 | 0.8 |
| Cycles, 20 samples, denoised | 1.8-2.1 | 3.9-4.1 |
| Eevee, 16 samples, no ray tracing | 2.3-2.5 | 3.1-3.2 |
| Eevee, 16 samples, ray tracing at half size | 2.4-2.6 | not measured |
| Eevee, 32 samples, ray tracing at half size | 4.2 | not measured |

And on one shot with a drink in the air, gold and a dark room, Full HD, 32 samples, seconds per frame: Cycles 9.3, Eevee 3.9 (its first frame 17.6). Both ran on the graphics card. In Eevee the drink was black, the gold flat.

- **An owner asks for Eevee because it is quicker?** Render the same frame in both, send them side by side with the two times, and let the picture answer. For the finished film it costs what this skill is about: refraction and soft shadows.
- **Is it really the graphics card?** The newest render log in `out/logs` says "Cycles renders on ... (OPTIX)", with METAL in the brackets on a Mac, HIP for AMD and ONEAPI for Intel; if it says CPU on a machine that has a card, stop and look for the cause, such as the driver, or an agent whose sandbox hides the card (untried): run Blender outside it. `nvidia-smi --query-gpu=utilization.gpu,memory.used --format=csv -l 2` beside a render shows the load. 60-70% on average is normal in frames that are half scene building.
- **Workbench** (`render_film.py look`) for movement, framing, cuts and lettering: about three times faster at 720p, almost five times at Full HD.
- **Cycles at half size** as soon as light and material matter. A preview then looks like the film.
- **Eevee is not worth a second look here:** slower at preview size, only a quarter faster at Full HD, and paler, flatter, with a smudge on lettering, so nothing judged in it holds for the final picture. It also filled 5.0-5.5 of the 6 GB of graphics memory, against 2.7 for Cycles.
- Moving to the next frame costs about 0.5 s in every engine in such a scene, loading it 6-8 s. Below that no setting helps.

## Without a graphics card

Everything works on the processor too, with the same settings and the same look, ten or more times slower. The whole self-test passes on a computer with four processor cores and no card; a whole film has not been made that way yet (untried). What changes is the plan, not the steps:

- **Measure early.** As soon as the product stands in its first light, time one still at the film's full size, multiply it by the frames, and tell the owner before the idea is chosen. Fewer and calmer shots and a held picture at the end (`HOLD`) save more than fewer samples do.
- **For look 4 a small preview** (`render_film.py preview`: half size, 16 samples) when the sheet in final quality would take too long.
- **Let it render at night, in parts if need be.** The same command goes on where it stopped.
- `render_film.py look` needs a graphics driver, not a card: the graphics built into the processor will do. On a server without a screen put `xvfb-run -a` in front of the command. Without either, Blender closes with an error at this one step; make the small preview instead: `render_film.py preview --no-review "no graphics driver for the first look"`, because nothing has been reviewed yet at this point.

## Keeping Blender open

One 960x540 still, 16 samples, per run:

| Product file | New Blender each time | Kept open (`--warm`) | RAM held |
| --- | --- | --- | --- |
| 20 MB | 2.9 s | 0.65 s | 0.65 GB |
| 733 MB | 4.2 s | 1.7 s | 3.2 GB, peak 4.9 |

The images are the same to within 1/255. It saves 2-3 s per try: useful while adjusting many stills, pointless for a film, which opens Blender once per shot. It closes itself after 20 idle minutes; stop it before a film render to free memory.

## Memory and long jobs

- One Blender at a time. Two pushed 16 GB of RAM to 96%.
- CPU work (music, camera solving, export) runs well beside a GPU render.
- **When the computer has gone off:** count the frames that are there, then start the same command again; `render_film.py` checks every file, redoes a half-written one and goes on. Everything that matters stands in files (frames, `docs/journal.md`, `docs/defect-log.md`), so work went on eight hours later without a loss (film). Nothing starts again by itself, though: tell the owner before a long render that a computer that sleeps or goes off stops the work, and that one short message starts it again.
- If the graphics driver crashes Blender mid-film, or it hangs without a sign of life, `render_film.py` restarts it and resumes. `run_blender.py --wait 30` waits for another Blender instead of refusing.
- Start long renders as background jobs the user can see, and give the clock time at which they end.
- A hold in which nothing moves, such as a final picture with the name on it, needs only a few rendered frames: `HOLD` in `shots.py`, see [project-files.md](project-files.md).
- **A frame that takes long and leaves the card idle is being built, not rendered.** So before lowering the quality, render three such frames at a third of the size (`render_shots.py -- --shot B --frames 60-62 --scale .33 --out out/test`). If they take nearly as long, the time goes into `frame()` in `shots.py` or into heavy geometry, and fewer samples will not help.

## Where the time of a film goes

The card reader's second film, on a product that was already modeled: two and a half hours of work from the rejection of the first concept to delivery, 23 minutes of them for two directions with three stills each.

The food film, first preview with everything around it, about four hours including the corrections: rebuilding the carton and its printing 7 minutes, the food in it 21, set, light, shots and music 13, checking and correcting 54, correcting after the owner's notes 30, preview renders 86. Renders and repairs are the long part, so look closely before each render.
