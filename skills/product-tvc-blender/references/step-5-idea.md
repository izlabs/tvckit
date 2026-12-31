# Step 5: choose the idea

Read [essentials.md](essentials.md#idea) first, and [what this version does not cover](../SKILL.md#what-this-version-does-not-cover).

## First: how does the brand show itself?

Do this before thinking of an idea, or while waiting for photos. A film about a small desk gadget had passed seven previews, about three dozen fresh reviewers and every check, was rendered in Full HD, was called commercial level, and was then turned down in one sentence: off-brand, the brand is minimal and clean, and here the attention goes everywhere but to the product. Nobody had compared the idea with the brand, because no step asked for it. A look at the maker's pages would have shown it: the first one took two minutes, a second one three minutes (film).

1. Open the homepage, the page of this very product, the page of its product group, "about us" and the newest film. Look only; ask before downloading.
2. Fill in the first table of `docs/brand-look.md`: what was seen, and where. Names and words as the maker writes them; the bright pictures and the dark ones; **how much of the picture the product takes, and what else is in there with it**; colors and how often the accent appears; type; logo; pace and ending of the last film.
3. **Turn it into limits for this film,** for example "the product alone, one light idea, one accent color, few words, no props". Another brand gives other limits: a snack maker may want noise, ten colors and things flying in every shot.
4. Say what stays a guess: a typeface that only stands in for the real one, a color nobody can read off a photo. The owner hears about these together with the first pictures.

The brand decides the manner, not the idea. Two films of the same brand must still be two different films. **One way to be recognized at once and still tell something of your own: begin like the maker's main picture of this product, let something happen in it, and end like their homepage** (film: the catalogue picture from above, and then its shadow begins to move). It is one way among many.

A product without a brand page, or a brand whose look the owner wants to leave behind, was not tried yet: take the packaging, the shop page, the owner's own posts, or ask for three pictures of any product the owner likes. The same when the maker's pages cannot be opened: fill in what the photos, the packaging and the prompt show. If that is not enough for four rows, write a line `none: why` into the file ("none: no web access") and tell the owner that the film was not compared with the brand; while the file is empty, no sheet, preview or film renders.

## Then the idea

1. **Where is this item attractive?** In its mechanism, its material, or the moment of use? The answers lead to different films: open its layers, let light tell it, or film the gesture. It is a question to think with, not a template.
2. **What is true of it and of nothing else?** Turn that into one visible event, told in one sentence.
3. **Which place shows it best,** and what happens there naturally that touches the product?
4. Think of ten, keep three, write each in a few sentences: idea, setting, what happens, how it ends, what is hard about it, and one line that begins **"It fits the brand because ..."** and names something from the table. An idea without that line is dropped. Where there is no brand look, or the owner wants to leave it, the line begins "It fits what the owner asked for because ..." and names the prompt, the packaging or the pictures the owner likes.
5. **Show two of them as finished pictures,** then let the owner choose: [below](#two-directions-two-or-three-stills-each).

### Tests before building them

- Swap in another brand's product. If the film still works, drop the idea.
- **Where does the eye go first,** and does the place lead it to the product? A rich place is fine, a kitchen, a street, a laid table; a prop that is louder than the product is not. `check_framing.py` says CROWDED when other things take more of the picture than the product; in the rejected film above it says so for every shot, in the approved one for none.
- Compare with the films made before (each project keeps a line about its film in `docs/journal.md`; look in the folders beside this one, or ask the owner where the earlier projects are; the first film has nothing to compare with) in six points: idea, setting, camera, rhythm, light, ending. Setting and light differ, and at least four of the six in all. **The brand comes first:** a ground or a light that is the maker's own does not count as a repetition; then idea, camera, rhythm and ending must be new.
- The product comes before the effect. One wind-and-sand version cost much simulation work and was rejected because people saw sand, not the product.
- **Is it within reach?** Hard products in a small setting are the easy case. Polished metal, glass and draped cloth take more rounds. Faces, hands, clothes on a body, forests and wide streets are better avoided. Does the idea need something from [what this version does not cover](../SKILL.md#what-this-version-does-not-cover)? Then say so now, before it is approved.
- At most one hard effect in 15 seconds, tried first as a rough 2-second test. More only when each has been proven alone.
- Do not plan a camera angle that shows a part of the model known to be weak or guessed.
- If the user gave a reference, take its mood and color, and say what you took. Do not copy its shots.
- **Measure what makes it look real,** on three of its frames, before building anything: how many millimeters the picture is wide, how high the camera stands above the horizon, the greys at 2, 25, 50, 75 and 98% (`np.percentile` of the grey picture). Write the three into the shot list. The first complete coffee film failed on these first and on its materials second (film). Without a reference take three photographs of such a thing that look expensive.

### Two directions, two or three stills each

Words sound alike to an owner, and rough sketches sell nothing. Two or three stills per direction at final size, with real light and material, were made in 23 minutes and answered in two (film). The finished product model makes that possible, so this comes after step 4.

- **Two directions are two ideas,** and may differ in everything: a kitchen at dawn against a market at night. Say in one line what each of them bets on. Only when the idea is already settled do the two differ in one large thing the owner can name, such as light, place or angle; then the answer also tells why.
- Both keep the limits above.
- One of them is your recommendation, said in one sentence with its reason. **An answer that names none** ("the one that suits the brand better") means: go on with the recommended one, say so in the next message, and add that it can still be changed.
- How to make them: a small `shots.py` in the project folder with one shot of one frame per picture, light and material as in [step 6](step-6-7-stills-preview.md#then-light-and-material), then `run_blender.py --warm render_shots.py -- --shot A`, and `finish_film.py still` once there is a `finish.py`. When the owner has chosen, `render_film.py shelve --name directions` puts stills and code aside; otherwise a picture of a direction is later taken for a still of the film. Start the real `shots.py` from the chosen one.
- **Fewer or more?** One direction is enough when the owner has described the film. Written ideas are enough when the product is not modeled yet and the owner wants to talk about the story first; then the two directions follow once the model stands.

### Before anything is built

**Let the written shot list be criticized before anything is built:** a stranger who retells the story from it, somebody who asks for the cause of every event, somebody who asks what will be hard in Blender. Each of them, and whoever judges the ideas, gets `docs/brand-look.md` as well: reviewers who were given only the photos and the prompt never asked whether the film suits the brand, because they could not know. Twelve changes came out of one such round in minutes; each would have cost a rebuild (film).

If the user already described the film in the prompt, that is the idea: sharpen it, say what you changed and why, and offer alternatives only where it would fail one of the tests. If you changed what happens, where it happens or how it ends, send the new version in a few sentences and wait for a yes before building a scene. If only the wording got tighter, go on.

Settle format (16:9, 9:16, 4:5), length and where the film will run. If the owner has not said, choose, tell them which. The project exists since step 1: change `size` and `view` in its `project.json`, for example `"size": [1080, 1920]` for phones, `"view": "neutral"` for food and packaging in its original colors (or `agx`, `standard`). Cropping a wide film later usually cuts the product.

## The shot list

Write it into `docs/shot-list.md`; that file is kept with the film when the film is put aside. Per shot: its length in frames, what it says, why the camera moves, where the light comes from, what sound it carries. Cuts and impacts fall on beats: at 120 BPM and 24 fps one beat is exactly 12 frames. Then the things that are easy to forget:

- **One sentence per shot that can turn out wrong:** after this shot a viewer says "it is crunchy", "it is heavy", "I want the red one". Write them into `shots.py` as `INTENT = {"A": "it is crunchy"}`; the reviewers get them later. When a sentence fails, change the shot, not the sentence.
- **What does the picture show on its first frame, and what on its last?** One line for each. "The table fills up" was the plan of a shot that turned out to be full on its first frame (film).
- **In which shot does the product do what it is for?** A shoe lands, a lid closes, a lamp comes on. If no shot does, the film shows only a surface.
- **Which side of the product does the camera stand on?** Going from its left to its right across a cut reads as if the things had moved. Stay on one side or cross within a shot; `check_framing.py` says SIDE.
- **How does the film end?** Choose it now, sound and picture together ([essentials.md](essentials.md#edit-sound-and-text)): a quiet hold, one single sound on the name, or a hard stop on the last hit. Once the last picture has settled, a stranger needs time to read whatever it says: read it aloud twice at a normal pace. In the films so far a name needed about 1.5 seconds, with the lettering turned to within 10 degrees of the camera.
- **Can each shot be read by itself?** An object two shots share across a match cut must explain itself the first time it is seen. A machine must be seen doing its work, not standing there. An empty cup one frame before a full one reads as a mistake.
- **What belongs to this film and not to the product** (a table, a jug, a hand tool) is built in `shots.py` or as a `library` part ([project-files.md](project-files.md#parts)). Whatever stands among the product's own parts counts as product in every check, also in the next film.
- **Something moves within the first 6 frames,** and frame 0 already shows an edge of the product, because feeds use it as the cover.

## The state table

Shots are built one by one, so each tends to start clean. In one film a carton was dusty in one shot and spotless in the next, full of food and then empty: six shots had to become four. Fill this in before building, one row per cut:

| Cut | Where things stand | Marks and traces | Open or closed, full or empty | Still in the air | Light |
| --- | --- | --- | --- | --- | --- |
| A to B | Box 40 mm left of the axis | Its print in the cloth | Open, lid leaning on its left side | Two ribbons | Key from the left, warm |

- What the end of a shot leaves is what the next one starts with. The pieces still in the air on the last frame are the ones that land afterwards; save them to a file and load it in the next shot.
- Small things that lie around in several shots (beads, petals, paper) are placed once, moved once for the whole film, and loaded by every shot. `check_framing.py` compares both sides of each cut.
- When two states cannot be made to fit, join the shots into one, or put something between them that explains the change.
