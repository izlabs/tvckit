# Step 8: final render and delivery

## Before starting

1. `run_blender.py --worker stop` if a background Blender is open.
2. Both parts of step 7, point 9 belong **before** the owner's OK: the estimate, and one frame of every shot at full size. If anything changed since, do them again before you ask. `full` refuses to start for a shot that was never timed. The estimate also renders the approved stills again and compares them: the owner approved a picture, not a cache, so first prove that the project still makes that picture. Stills that were never approved cannot be compared; after a sheet they come from `approve --sheet`.
3. Tell the owner the clock time at which the finished film is ready, and that a computer that sleeps or goes off stops the work until it is started again. If you will use the graphics card for tests meanwhile, add their time.
4. Missing image files stop the render at once, by design. So do an unfinished `docs/review.md`, an empty `docs/brand-look.md` and a part without a finish in `docs/detail-table.md`; `estimate` prints what is still open as a note, so read its first lines before you ask for the OK.

## Running

    python render_film.py full --approved "the owner's OK, word for word"

The sentence is logged in `docs/journal.md`. It must be something the owner really wrote about this version, or a standing "make it in one go" ([without-feedback.md](without-feedback.md)); without it, do not start.

- **How is it going?** `render_film.py status`, from another window, any time: frames done, pace against the estimate, when the film will be ready. When it says LATER, tell the owner the new time at once. When it says NOTHING IS RENDERING, start the same command again; when it says STOPPED, it names the reason: remove that first, then start the command again. Owners forgive an hour, not silence about it.
- **A test in between:** `render_film.py pause` lets the frame in work finish, frees the card for 15 minutes (`--minutes`) and goes on by itself, or at once with `render_film.py resume`. Every pause moves the promised time.
- Run it as a background job and report when it ends. One PNG per frame; finished frames are skipped, so after a crash, a power cut or a shutdown run the same command again, **but without `--redo`,** which would start from zero; the run finishes what an interrupted `--redo` had left. A half-written frame is recognized and redone, and a Blender that hangs is closed and started again.
- While another Blender is running it waits, up to `--wait` minutes, instead of skipping shots.
- **Do not edit the project while the film renders.** Copy the folder to try something. The script compares all files a shot was made from, helper files included: after an edit it stops before the next shot and says which file it was.
- When a shot's length, the size or the look changed, its old frames no longer count, and neither do those of every later shot whose frame numbers moved. The script names them.
- **"NOT what the owner approved"**, with a number: the largest difference is printed, of 255. A handful of pixels that sit a fraction beside their place (up to 12 small blocks, up to 8 of 255) pass with a note; the first time this stopped a finished render over 7 pixels at the edge of a plug. Anything larger is a real change: look at both pictures.
- Approved stills in `out/approved` are named after their shot and the frame inside it (`B-0006.png`), so they stay right when an earlier shot changes length. After renaming or splitting a shot rename them too; the final render refuses to start while one fits no shot.
- When a file changed since a shot was rendered, every 8th of its frames and those around its impacts are rendered again: if the picture is the same, the shot is kept; otherwise it needs `--redo`. A change that shows only between the compared frames is not seen, and noise does not count (a changed `SAMPLES` is noticed, a cure such as the light tree is not). So a shot you edited on purpose, or whose flicker you cured, always gets `--redo`.

### Changing a shot afterwards

A change to shot B touches `shots.py`, and every shot is made from that file. So this is the order. All of it takes time, tell the owner how much:

1. A new still of B, looked at, and its row in `docs/review.md`; the owner's yes when it looks different from what was approved.
2. `render_film.py approve --shots B --approved "..."`, or the render stops because B is no longer the approved picture.
3. `render_film.py estimate --shots B`: the time, with the comparison of the others in it. `full` refuses without it when B got another length; then the marks and the music come first, see below.
4. `render_film.py full --shots B --redo --approved "..."` renders B from zero.
5. `render_film.py full --approved "..."` without `--shots` and `--redo` compares every 8th frame of the others and keeps them when they look the same. A change outside the frame can still have altered a shadow or a reflection there.
6. `finish_film.py full`. Only frames of B may appear in the list of changed ones.

## Before delivery

Something drawn on every frame goes on in `post(a, f, total)` of `finish.py`, which gets the number of the frame: first what lies in the scene, then glow and grain. No need for an export of your own.

After any change to timing the order is: marks (`run_python.py motion.py`), then `music.py`, then:

    python finish_film.py full        # a master file and a copy under 20 MB (--limit-mb), BT.709 tags, -14 LUFS, then checks; --silent for a film without sound on purpose

The version it replaces moves to `out/versions`, where the last six of each name stay (copy one you want for good), and the new one is compared with it frame by frame. **After a repair only the repaired shot may appear in that list.** By hand: `check_film.py out/new-master.mp4 --against out/versions/old-master.mp4`.

Read every `CHECK:` line, then look yourself:

- All frames present; jumps only at cuts and declared impacts; no stretch frozen by mistake.
- At least three frames per shot at real size, opened from `out/full` and compared with the approved stills and with the sheet or the preview. `review_pack.py full` gives an overview strip, one large middle frame per shot, and `blink-*.jpg` with the spots that jump within one frame.
- Frame by frame through gems, metal rims and fine mesh, for flicker.
- Spelling of every text, accents included; sound without distortion. The half-second sound levels in the report show arc, breath and ending without listening.
- **Stripes in dark gradients** are measured on the compressed file. Below about .008 grain makes them worse, not better; give a dark film that goes to social platforms `grain(a, f, .012)`, they compress it once more.
- **Flashing** more than three times a second over a large area can harm people with epilepsy. The check reports it; slow the change down or make it smaller.
- Once on a phone at medium brightness.

Deliver the small copy for viewing and say where the sharp master is. TV stations may require other loudness or formats; ask before exporting for broadcast. Name the small faults that remain. **The owner wants another film of the same product?** `render_film.py shelve --name first-idea` moves frames, stills, review and music into `out/versions/first-idea`, copies the code there and leaves clean folders. The product stays; props among its parts go by hand ([SKILL.md](../SKILL.md#fixing), Fixing 6).

Then note in `docs/journal.md` what was approved, the real render time against the estimate, and what to do differently, so the next film starts from it. Add one line with its idea, setting, camera, rhythm, light and ending: the next film is compared with it, so that it turns out different.
