# What to run, in which order

One page for the whole way. Why each step exists, and what to do when it finds something, stands in the page of that step. `S` is the skill's `scripts` folder, everything runs from the project folder. `B` in front of a script means `python S/run_blender.py <script> --`, for scripts that run inside Blender; `P` means `python S/run_python.py <script>`, for scripts of the project; the rest are called with `python S/<script>`.

**Before anything**

    self_test.py                                  once per machine and Blender version
    new_project.py <folder> --name "..."          then work inside that folder

**Product** ([steps 1-2](step-1-2-photos-cameras.md), [3-4](step-3-4-model.md))

    crop_grid.py · solve_cameras.py               round: fit_profile.py    box: fit_box.py
    build_parts.py · B assemble.py                after every change to parts/ or materials.py
    B match_render.py --photo front,back · compare.py front back · edge_scan.py front
    flatten_label.py · draw_letters.py            printing
    B check_collisions.py --fit                   what overlaps, what hangs loose
    B daylight.py --photo photos/phone.jpg        finish beside a snapshot; no photo: --try <material name>, and ask
    odd_views.py · B highlight_sweep.py           sides nobody photographed, dents

*Looks 1 and 2.*

**Idea** ([step 5](step-5-idea.md)): fill in docs/brand-look.md, settle size and view in project.json, then two directions of 2-3 stills each

    B render_shots.py --shot A · finish_film.py still       a small shots.py, one shot of one frame per picture; the second once there is a finish.py
    render_film.py shelve --name directions       after the owner has chosen one; then docs/shot-list.md

*The owner chooses one.*

**Movement, before the first finished still** ([step 6](step-6-7-stills-preview.md))

    P motion.py                                   writes marks.json; after every change to the timing
    P music.py                                    before the timing is locked
    render_film.py look                           the whole film without light, seconds per shot
    B check_framing.py · B check_motion.py --shot A      every shot, not only the busy ones
    B check_collisions.py --shot B --marks ...    then the pairs that come near each other

**Light and stills**

    B render_shots.py --shot A --frames 24 [--grey] [--crop x0,y0,x1,y1]
    B check_scene.py --shot A --floor <name> · light_mix.py A 24
    finish_film.py still · B check_framing.py --pictures still
    review_pack.py stills                         the lineup to a stranger first, then the rest; fill in docs/review.md
    render_film.py approve --approved "..."       after the owner's yes

*Look 3.*

**The whole film before it is rendered** ([step 7](step-6-7-stills-preview.md#step-7-the-whole-film-before-it-is-rendered))

    B render_shots.py --shot C --frames 96-112 --scale .33 --mode full --out out/run      neighboring frames, for yourself
    render_film.py sheet · finish_film.py sheet · review_pack.py sheet      or preview, preview, preview
    render_film.py estimate                       the only source of a promised time

*Look 4. The owner says yes:*

    render_film.py approve --sheet --approved "..."

**The film** ([step 8](step-8-final.md))

    run_blender.py --worker stop
    render_film.py full --approved "..."          status from another window; pause and resume
    finish_film.py full · review_pack.py full     then look yourself

**After any change, what has to run again**

| Changed | Run |
| --- | --- |
| A part, a texture, `materials.py` | `build_parts.py`, `assemble.py`, stills of the shots that show it, their rows in `docs/review.md` |
| Timing or length in `motion.py` | `P motion.py`, `P music.py`, sheet, estimate |
| Light or camera in one shot | its still, `check_framing.py`, its row in `docs/review.md`, `sheet --shots B` |
| `finish.py` only | `finish_film.py` again, no render |
