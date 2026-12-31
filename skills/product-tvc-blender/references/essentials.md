# The essentials on one page

What every film of an ordinary product needs. These are principles to weigh, not a mold: any of them may be broken when the reason fits in one sentence, except physics and light. Numbers are first values; the still beside a real photograph decides.

## Idea

- Find something true of this product and not of others: in its material, its making or its use. Turn it into one event that can be told in one sentence.
- The product causes what happens. It does not stand there while effects play around it.
- The setting suits the product and the brand's own style ([step 5](step-5-idea.md)): a place where its quality shows by itself. An empty ground is fine when the brand looks that way and something happens on it.
- Nothing is louder than the product, no prop, no effect, no color.
- Give viewers something to wait for, and answer it.
- No two films alike. After each one note idea, setting, camera, rhythm, light and ending in `docs/journal.md`, and read the earlier notes before the next idea.

## Shape and materials

- Build at real size, texture and grain too. The eye notices wrong scale even when it cannot name it.
- No edge is perfectly sharp: give each a small rounding that catches light. Walls have thickness, joints are real gaps.
- No surface is perfectly even. Let the gloss drift a little (`vary` in `material()`), more where hands touch and dust gathers.
- Gloss, satin or matte: ask the owner or look at a plain snapshot, never at a campaign picture, where everything shines. `daylight.py` shows the choice on your model.
- Neighboring materials differ clearly in gloss: cloth matt, leather in between, glass and polished metal smooth.
- A surface is metal or it is not, never half. Nothing is fully black or fully white.
- A place is believable with something near, something far, a trace of use, and no two things exactly alike.

## Light

- First ask where the light comes from in this place: a window, a lamp, the sky. That is the one main source. The others only help, and all shadows and reflections agree with it.
- Put it beside or behind the product. Light from beside the camera makes everything flat; low light from the side shows cloth and leather.
- On a shiny surface one sees the reflection of the source. So use large, soft sources that fade from bright to dark, with dark areas beside them. Small lamps give glare dots, brightness all around gives a flat grey.
- Polished metal needs something to mirror (`light_card` in `scene_kit.py`). Clear glass is lit from behind or the sides, not from the front.
- Whatever stands on something has a contact shadow, darkest where they touch.
- The product parts from the background along every edge: change the background's brightness or add a rim of light.

## Camera

- One shot, one point. Drop a shot that says nothing new about the product.
- A long lens, about 85 mm for a thing the size of a shoe, keeps the shape true. Wide lenses are for places, or for one moment of impact.
- Stand level with the product or a little above. Looking down on an evenly lit table is the view of a catalogue.
- The camera moves for a reason or stands still. Choose how each move starts and stops, make it truly slow or truly fast, and hold still while something lands or clicks.
- The detail that matters is in focus. The background may be soft, but one can still say where it is.

## Motion and physics

- Ask of every movement: what causes it, what reacts, how long does it take, what trace is left?
- Things have weight. What falls gets faster until it hits. Then it touches, what it lands on gives way, it bounces a little and rests: `drop()` and `recoil()` in `motion_kit.py`.
- Heavy things bounce little, soft ones flatten and recover, straps and cloth follow late and settle.
- A reaction begins where and when things touch, never before.
- Nothing simply disappears. For everything that flies, falls or lands, know where it is one second later.
- What lies on a moving thing moves with it. Slow motion slows everything in the shot alike.

## Color

- The product keeps its true color. Choose all others to lift it, and write them down before building.
- One strong color area, the product or the background, unless the brand is colorful on purpose.
- Separate by brightness first: in black and white the product is still found first.
- Choose the view transform before the lights and keep it for the whole film. `neutral` stays closest to printed colors; `agx` is softer in hard light and dulls bright ones.
- One look for all shots: put a frame of each on one sheet, very small. What jumps out is off. Grading does not rescue wrong light.

## Edit, sound and text

- Rhythm is the difference between fast and slow. Let shots differ in length, and end on a picture that stays.
- Between two views of the product change the size clearly or the angle by 30 degrees or more, or the cut stumbles. Cut while something moves. An effect at every cut looks like a template.
- Every impact has a sound that fits its material, on its frame or a little later, never earlier. Leave a short silence before the biggest moment.
- One message, few words, strong contrast, away from the edges that phone apps cover (`line()` in `finish_kit.py` checks this). Claim nothing that cannot be proven.

## Does it look real?

Choose a photograph of the same kind of thing, about as close, in similar light, no white shop cut-out. Put the still beside it and say in words what gives it away, and where. Then ask in this order, and change one thing at a time:

1. Is our picture about as wide, and the camera as high, as in the photograph?
2. Does the light come from the side or behind, and is there real dark in gaps, undersides and contact shadows?
3. Is the room there, as sharp or as blurred as in the photograph?
4. Does everything shine alike? What is missing at this size: fibers, wear, dust, a fingerprint?
5. Does light enter thin paper, wax or skin, as it does in life?
6. Is the shape right, of the props too? Look at pictures of the real thing.

Only then turn roughness and color. Nothing may look like plastic, unless it is plastic or the owner wants a style such as cartoon; then compare with that.

## Not covered in this version

Liquids, still or running, ice, condensation, foam, steam, crusts, powder, heaps, food outside its package, things that break, and light spots thrown by cut stones: there is no tested method for them here. When and how to say so: [SKILL.md](../SKILL.md#what-this-version-does-not-cover). Choose an idea without them; only a closed bottle whose liquid stands still may be tried, with one still of it before the idea is approved. If the film cannot do without one of these effects, test it alone first, as one still and then two seconds of movement, and keep a plain shot ready to take its place.
