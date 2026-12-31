# When the owner will not answer midway

Use this page when the owner has said in their own words that the film should be made in one go: "run it through", "no questions until it is finished", "cứ làm hết rồi gửi anh". That sentence is standing permission for the work itself, the final render included. Copy it word for word into `docs/journal.md` and use it as `--approved "..."`. It is no permission to publish, to buy, to write to anybody else, or to use the client's pictures elsewhere.

Without such a sentence the four looks in [SKILL.md](../SKILL.md) stand. An owner who is merely silent has not said yes: finish everything that does not depend on the answer, and do not start the final render.

**What nobody can look at in the owner's place is taste.** The one film made this way so far was realistic, told its story, passed all rounds, was called commercial level, and was then rejected because it did not suit the brand. The brand table of [step 5](step-5-idea.md#first-how-does-the-brand-show-itself) is the best stand-in for the owner's taste there is. If the owner can be reached at all, one word from them is worth more than ten reviewers: send the two directions as stills, as news and not as a question, name the one the judge of look 3a chose and why, and go on with it. An answer counts at once.

**The four looks do not disappear. Somebody else looks.** A builder who is the only judge of their own work lets things pass that any stranger sees in a second: a complete film had gone through its maker's review and was turned down in one sentence.

## One message at the start

Send it before the work begins, then go on without waiting:

- What would make the film **false** if guessed: a missing view the film needs, which model or color, a claim, a price, a name that cannot be read. Ask only that. If no answer comes, film around it and say so at the end.
- **"May I save pictures from your pages and a few photographs of real things from the web, only to compare with?"** Looks 3a and 3b need them. No answer is no permission: then only look at the pages, and write down in words what was seen.
- What is decided without asking: format, length, language of the text, where it will run (table below).
- Whether the prompt needs something from [what this version does not cover](../SKILL.md#what-this-version-does-not-cover). Name it here, once, and say which idea without it you will take if no answer comes. When the product itself is one of these, there is no such idea: say that the film rests on an untested method, and test that before anything else.
- When the film will be ready, once `render_film.py estimate` has said so. Until then name the next thing they will see.

Then send pictures as they are ready, as news and not as questions. If the owner does answer, that answer counts at once, above everything here.

## Decisions that are usually asked

| Question | Decide | Unless |
| --- | --- | --- |
| Format | 1080 × 1920 for social media | The prompt or the reference shows another one |
| Length | 15 seconds | The reference is clearly shorter or longer |
| Text | The name as printed on the product, one short line at most, in the owner's language | The prompt gives a text |
| Claims, prices, awards, ingredients | None that is not on the product or in the prompt | |
| Music | Made for this film with `music_kit.py`, few and simple instruments: nobody hears it before the owner does, and some of them (`ring`, `bubble`, `pour`, `fizz`, `fry`, `crunch`) were never judged by ear ([unproven.md](unproven.md)). Say so: measured, not heard | The owner supplied one with rights |
| Logo | Only from the client's own file or photo | It cannot be read: then leave it out of close-ups |
| Reference | Its mood, picture width, darkness and rhythm | Never its shots, order or text |
| Real size | From the printed weight or volume, or the usual size of such a thing; written down as estimated | A photo shows a scale, or the shop page names it |
| A part no photo shows | Do not film it | The film needs it: build the plainest version, note it as guessed |

Write each decision and its reason in one line into `docs/journal.md`; they go into the delivery message.

## The four looks without the owner

At each look the work goes to **fresh** reviewers: agents who get the pictures, the photos and the questions, not the project, not what worries you, not what the last round said. A new round gets new ones.

| Look | Who, and what they get | Goes on when |
| --- | --- | --- |
| **1. Shape** (step 3) | One reviewer: photo and model side by side, 3 views. "Name every difference in outline, proportion, number and place of parts" | Nothing is left that shows when photo and model stand side by side at the photo's full size |
| **2. Details** (step 4) | One reviewer: close-ups beside the photos, every lettering at real size, the sides no photo shows | Nothing is left that shows in the close-ups, and every letter is right. No shot goes closer than these close-ups later without a new look at that part |
| **3a. Idea** (step 5) | Think of ten, write three, make two or three stills for each of the best two. A judge gets the prompt, the photos, the filled-in `docs/brand-look.md`, the tests of step 5 and the journals of the films made before, sees the stills beside the maker's own pictures, says first which of them could stand on the maker's page, then picks one. Then three critics read the written shot list: a stranger who retells it, one who asks what causes what, one who asks what will fail in Blender | The judge can finish "it fits the brand because" with something from the table; the stranger tells the story as meant; every objection is answered in the shot list. Changing a sentence costs nothing now |
| **3b. Stills** (step 6) | The lineup of stills and photographs first, then the pictures beside each other, then fault finding. Two reviewers who do not know of each other, one of them with an eye for the trade: photographer, barista, goldsmith | Every reason given for "computer-made" was given by the same reviewer for a real photograph too (people who are asked always find something; such a reason does not count), and no fault stands in `docs/review.md`. What both name is fixed even if both call it small |
| **Approve** | No reviewer. `render_film.py approve --approved "the standing sentence"` right after 3b, before anything else is touched | It keeps the pictures the final render is compared with |
| **4. Sheet or preview** (step 7) | The viewer with `viewer-1.md`, the fault finder with `viewer-2.md`, on film strips, cuts and impacts. `review_pack.py sheet` (or `preview`) writes both files. Nobody else looks here, so take the preview, or a clip that covers every shot in which something moves: the script names what it could not show | The viewer's sentence for each shot matches its `INTENT`; nothing is left that stops the film |

**A shot changed after `approve`?** Then its picture is out of date: new still, a fresh reviewer for that shot, its row in `docs/review.md`, `approve --shots B --approved "..."`, then `estimate` and `full`; the whole order: [step-8-final.md](step-8-final.md#changing-a-shot-afterwards).

**Fewer than two photographs in `REAL`** (the entries say `"none: ..."` or `"seen: ..."`)? Then there is no lineup; a single photograph is still laid beside its shot. Both reviewers answer the questions in [essentials.md](essentials.md#does-it-look-real) in writing for every still; what both name must be fixed, what only one names is weighed. Say in the delivery which shots were compared with a photograph and which were not.

**No pictures from the maker for look 3a?** The judge gets the words in `docs/brand-look.md` instead. No brand look at all? Then the sentence is "it fits what was asked for because ...", from the prompt, the photos and the packaging. Say that in the delivery too.

If no other agent can be started: do something else first, then answer the questions of the lineup in writing before opening its key, go through every picture at real pixel size with the questions in [essentials.md](essentials.md#does-it-look-real), and say in the delivery that nobody else has seen the film.

## When to go on, when to turn

- **A round** is: look, repair everything marked "stops the film" and whatever two people named, weigh what only one named, look again with new eyes. Go on when a round that also asked "does it look real?" brings nothing marked "stops the film".
- **When to stop asking new people.** Every fresh reviewer finds something, also in a film that is good: one had seven rounds on its previews, and from the fourth on nothing came that would have stopped it. So the end is a round without anything that stops the film, not a round without remarks.
- **Tell them what cannot be changed in this run** (no real photographs from the client, a logo nobody has), as `FIXED = ["..."]` in `shots.py`; `viewer-2.md` then says so. Otherwise that one remark comes back in every round and hides others.
- **The same fault twice:** stop nudging. The way is free: another angle, a closer or wider picture, another light, a simpler movement, another method.
- **Three rounds without passing:** replace the shot, or drop it and give its time to a better one. A film of four shots that look real beats one of seven with a plastic one among them. Never lower the bar because nobody is watching.
- **Hard effects:** at most one that has never been in a film here (the paragraph "Never made with this process" in [unproven.md](unproven.md), or a row there that knows only samples and tests). Test it alone for 2 seconds before the stills, and write down now which plain shot takes its place if it fails.
- **Before the final render** open every shot at final size and real pixels. Full HD shows what a preview hides, and here nobody else will find it before the film is done.

## Final render and after

`render_film.py full` takes the standing sentence too. Then, without being asked:

1. `finish_film.py full`, all `CHECK:` lines, `review_pack.py full`, and one more fresh viewer on the finished film.
2. A fault that must be fixed: that shot again, in the order of [step-8-final.md](step-8-final.md#changing-a-shot-afterwards). Compare with the version before.
3. Deliver, with five short things: the film; what it wants to say, in one sentence; what was decided without asking; what was guessed; the weakest spot you know. The owner's first reaction is the first real review, so note it in `docs/journal.md` word for word.
