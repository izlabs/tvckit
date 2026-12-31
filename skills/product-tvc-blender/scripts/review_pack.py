# SPDX-License-Identifier: GPL-3.0-or-later
"""Pictures for looking at one's own work the way a stranger would, each small enough to open anywhere (under 240 KB), with frame numbers.

python review_pack.py stills [--quick]    before a film is rendered: from out/still (graded if finish.py exists). --quick: only full, real and small, between two changes
    out/review/stills/<shot>-full.jpg     the still; <shot>-real.jpg: its most detailed spots at real pixel size, where lettering and edges show
    out/review/stills/neighbors-*.jpg     every still beside the next one; small.jpg: all of them 200 px wide
    out/review/stills/<shot>-beside.jpg   the still beside the photograph of a real one that REAL in shots.py names, with the greys of both.
                                          Light is as real as the photograph when the darkest quarter is as dark and the brightest spots are as small
    out/review/lineup/01.jpg ...          stills and photographs mixed, without names, for somebody who does not know which is which: question.md;
                                          the answers are in out/review/lineup-key.json, outside the folder
    out/review/strangers/p01.jpg ...      the stills in the order of the film without shot names and frame numbers, with question.md: somebody who can read
                                          "shot E, frame 206" in a file name guesses the story instead of looking
    docs/review.md                        a table to fill in, one row per shot. render_film.py wants it complete before it renders
python review_pack.py sheet|preview|full [--shots A,B]     after a render: from out/sheet with out/clip, from out/preview or from out/full. A sheet has 4 frames a second
                                          and both sides of every cut; impacts and blinking spots are looked at only where the clip covers them
    out/review/<mode>/shot-*.jpg          12 frames across each shot; big-*.jpg: one large frame
    out/review/<mode>/cut-*.jpg           the last and first frames around every cut
    out/review/<mode>/impact-*.jpg        12 consecutive frames around every impact in marks.json. Stills cannot show these faults:
                                          things at rest on a surface that moves, dust that blinks, a snap back to the old place
    out/review/<mode>/after-*.jpg         the two seconds after every impact, four pictures a second, across the cut: where is what flew, spilled or broke, and
                                          what trace did it leave? The one fault the owner found in a finished film was water that shot up and then was not there
    out/review/<mode>/blink-*.jpg         spots that change with one frame and are calm before and after: a row each, four neighboring frames at real size.
                                          Catches what blinks in a calm shot, such as milk that changes its shade in one frame (film). It also catches
                                          drops and grains that fly past, and in a shot full of them a real fault drowns: look, then decide
    out/review/<mode>/viewer-1.md, viewer-2.md    the questions for two fresh viewers: what do you see, then what is wrong. They exist only after this command.
                                          FIXED = ["..."] in shots.py says what cannot be changed in this film, so that nobody spends his answer on it

Give the pictures to a fresh reviewer who has not seen the work; it was the most useful single step in the first two films."""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
from functools import lru_cache
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from contact_sheet import sheet  # noqa: E402
from motion_kit import load_marks  # noqa: E402
from render_film import TOPICS, brand_look, events, real_of, real_photos, review_gaps, review_late, shots_of, told, unreal  # noqa: E402
from tvc_common import eight_bit, fresh, imread, load_post, load_project, on_white, png_complete, result, stills, write_small  # noqa: E402

ONE = """Look at the pictures in this folder in the order of the frame numbers, without reading anything else about them.
They are frames of a short product film. {n} shots; shot-*.jpg run left to right, top to bottom.

1. For every shot: what do you see, and what happens, in one sentence?
2. What is being sold, and what does the film say about it?
3. Which moment do you remember? At which moment would you have scrolled on?
4. Which shots could be real footage? In the others, what gives the computer away, and where in the picture?
5. What did you not understand?

Write what you see, not what was probably meant.
"""
TWO = """Look at the pictures in this folder: frames of a short product film, with frame numbers. The product photos are in {photos}.
{brand}{fixed}{intent}
Look for faults, as someone who would refuse to pay for this. For each: shot, frame, where in the picture, what is wrong, how bad (stops the film / should be fixed / small).

- Does the product look like the photos: shape, color, lettering, material? What looks like plastic, clay or a computer picture?
- Does everything obey weight and contact: what floats, sinks in, starts to move without a cause, comes to rest too early, or stays behind when its base moves?
- Does light come from the same side, are shadows where they belong, does anything flicker, blink or change its color between neighboring frames?
- At every cut: same amount of loose things in the same places? Is the angle or the size clearly different?
- Is anything important cut off, too small to read, lost against the background, or under the app's buttons (vertical film: lower fifth and right edge)?
- Does each shot show what its sentence above says?
- Follow everything that comes into the picture, sprays, spills, breaks, lands or lights up (after-*.jpg): how does it come in, where is it one second later, what trace does it leave, also after the cut? Something that simply is there, or is gone, or a place that stays dry, clean or whole although it was hit, is a fault that stops the film, not a small one.
- What does the eye go to first in every shot? Is it the product? Which other thing is brighter, more colorful or larger, and does the picture need it?

Report only what is visible, with the frame number. No praise. Say "nothing found" for a point without a fault.
"""
LINEUP = """Some of the numbered pictures in this folder are photographs, some were made with a computer. Look at each one by itself, at full size.
Pay no attention to lettering and logos: they were added to either kind.

For every number: photograph or computer? How sure, from 1 (a guess) to 5 (certain)? What gives it away, and where in the picture? Would you stop scrolling for it?

Answer with a table. Do not look for other files, do not search for the pictures.
"""
STRANGERS = """The numbered pictures in this folder come from one short product film, in its order. Look at each one by itself, at full size, before you look at the next.

For every number: What do you see, in one sentence? What looks wrong, and where in the picture: shape, material, light, shadow, weight, something cut off or too small to
read? What would you not believe if somebody told you it was photographed? Say "nothing" where you find nothing. No praise, and no guesses about what was meant.
"""
TABLE = """# Review before rendering: {name}

One row per shot. Write what was seen, such as "ok, reads at 200 px". While something is wrong the cell starts with the word fault, for example `fault: cap cut off`.
Best filled in by a fresh reviewer who gets the pictures in out/review/stills, the product photos and nothing else.

- **Lettering**: every printed word is complete, the right way round, with clean edges at real pixel size, and matches the photo. "none" if there is none.
- **Continuity** with the shots before and after: the same loose things in the same places, the same fill, dust, stains and wear, light from the same side; and an angle or size that clearly differs, or the cut looks like a stumble.
- **Separation**: the product stands out from the background along its whole edge, above all at the ground, also when the picture is 200 px wide.
- **Framing**: nothing important cut off or closer to the edge than 5%, nothing accidental in the picture, no end of the backdrop, room for the text.
- **Realism**: could this be a photograph? Compared with a photograph of a real one (<shot>-beside.jpg), and what strangers said in the lineup.
  Name what still gives it away. "Looks fine" is no answer; "fault: the milk shines like enamel, the photograph has no highlight there" is.
- **Afterwards**: for everything in this shot that comes in, flies, sprays, spills, breaks, lands or lights up: how does it come into the picture, where is it one second
  later, which trace does it leave, and which still or frame shows that? "none" if nothing of the kind happens. No answer is a fault, never a small point.

| Shot | {topics} |
| --- | {line} |
"""


def greys(im):
    """brightness at the 2nd, 25th, 50th, 75th and 98th percentile, 0-255"""
    return "/".join(f"{v:.0f}" for v in np.percentile(cv2.cvtColor(im, cv2.COLOR_BGR2GRAY), (2, 25, 50, 75, 98)))


def label(im, text):
    im = im.copy()
    k = im.shape[1] / 250
    cv2.putText(im, text, (int(6 * k), int(24 * k)), 0, .75 * k, (0, 0, 0), max(int(4 * k), 2), cv2.LINE_AA)
    cv2.putText(im, text, (int(6 * k), int(24 * k)), 0, .75 * k, (255, 255, 255), max(int(1.6 * k), 1), cv2.LINE_AA)
    return cv2.copyMakeBorder(im, 3, 3, 3, 3, cv2.BORDER_CONSTANT, value=(255, 255, 255))


def small(im, w):
    return cv2.resize(im, (w, round(w * im.shape[0] / im.shape[1])), interpolation=cv2.INTER_AREA)


def detailed_spots(im, n=4, size=420):
    """the n squares with the most fine detail, not overlapping"""
    g = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY).astype(np.float32)
    s = min(size, im.shape[0], im.shape[1])
    e = cv2.boxFilter(np.abs(cv2.Laplacian(cv2.GaussianBlur(g, (0, 0), 1), cv2.CV_32F)), -1, (s, s), anchor=(0, 0), borderType=cv2.BORDER_CONSTANT)
    e = e[:im.shape[0] - s + 1, :im.shape[1] - s + 1].copy()
    out = []
    for _ in range(n):
        y, x = np.unravel_index(e.argmax(), e.shape)
        if e[y, x] <= 0:
            break
        out.append((x, y, s))
        e[max(y - s * 3 // 4, 0):y + s * 3 // 4, max(x - s * 3 // 4, 0):x + s * 3 // 4] = 0
    return out


def lineup(root, stills, photos):
    """stills and photographs of real ones in one row, in an order nobody can guess, each 900 px long and saved the same way"""
    d = root / "out" / "review" / "lineup"
    if d.exists():
        for q in d.glob("*.jpg"):
            q.unlink()
    if len(photos) < 2:
        print("No lineup: it needs photographs of at least two real ones in REAL (shots.py)")
        return
    d.mkdir(parents=True, exist_ok=True)
    both, key = stills + photos, {}
    for i, k in enumerate(np.random.default_rng().permutation(len(both))):
        n, im = both[k]
        s = 900 / max(im.shape[:2])
        write_small(d / f"{i + 1:02d}.jpg", cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC))
        key[f"{i + 1:02d}"] = n
    (d / "question.md").write_text(LINEUP, encoding="utf-8")
    (d.parent / "lineup-key.json").write_text(json.dumps(key, indent=0, ensure_ascii=False), encoding="utf-8")
    old, new = d.parent / "lineup-folder.txt", Path(tempfile.mkdtemp(prefix="pictures-"))          # the names of the project's own folders give the answer away
    was = Path(old.read_text(encoding="utf-8")) if old.exists() else None
    if was and was.name.startswith("pictures-") and was.parent == new.parent:
        shutil.rmtree(was, ignore_errors=True)
    for q in d.iterdir():                       # one by one: copytree would open the private folder to everybody on this computer
        shutil.copy(q, new)
    old.write_text(str(new), encoding="utf-8")
    print(f"lineup of {len(both)} pictures, copied to {new}: give that folder, and nothing else, to somebody who has not seen the film")


def leftover(I, J):
    """what is left of the change from picture I to picture J once movement is taken out, in blocks of 6 pixels, with its sign"""
    a, b = (cv2.cvtColor(q, cv2.COLOR_BGR2GRAY) for q in (I, J))
    way = cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM).calc(b, a, None)
    h, w = a.shape
    y, x = np.mgrid[:h, :w].astype(np.float32)
    x, y = x + way[..., 0], y + way[..., 1]
    d = J.astype(np.float32) - cv2.remap(I, x, y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    d[(x < 0) | (x > w - 1) | (y < 0) | (y > h - 1)] = 0
    return cv2.resize(cv2.boxFilter(d, -1, (18, 18)), (w // 6, h // 6), interpolation=cv2.INTER_AREA)


def blinks(read, first, last, skip=(), most=6):
    """[(strength, frame, x, y)]: spots that change their color with one frame, or for one frame only, and are calm before and after.
    read(f): frame f as 8-bit color; x, y in shares of the picture; frames in skip are meant to jump"""
    from concurrent.futures import ThreadPoolExecutor
    if last - first < 6:
        return []

    def tiny(f):
        im = read(f)
        return small(im, 360 if im.shape[1] < im.shape[0] else 640)
    with ThreadPoolExecutor(4) as ex:
        I = list(ex.map(tiny, range(first, last + 1)))
        R = np.stack(list(ex.map(leftover, I[:-1], I[1:])))
    n, D = len(R), np.pad(np.abs(R).max(-1), ((2, 3), (0, 0), (0, 0)), mode="reflect")
    now, one, two, three = (D[2 + k:2 + k + n] for k in range(4))
    calm = np.maximum(D[:n], D[1:1 + n])
    back = np.concatenate([np.abs(R[:-1] + R[1:]).max(-1), np.full((1, *D.shape[1:]), 99)])          # does the next frame take the change back
    Q = np.maximum(now - 1.5 * np.maximum(calm, np.maximum(one, two)), np.minimum(now, one) - 1.5 * np.maximum(calm, np.maximum(two, three)) - back)
    for f in skip:
        Q[max(f - first - 2, 0):max(f - first + 2, 0)] = 0
    out, h, w = [], *Q.shape[1:]
    while len(out) < most and Q.max() > 6:
        i, y, x = np.unravel_index(Q.argmax(), Q.shape)
        out.append((float(Q[i, y, x]), first + int(i) + 1, float((x + .5) / w), float((y + .5) / h)))
        Q[max(i - 3, 0):i + 4, max(y - 6, 0):y + 7, max(x - 6, 0):x + 7] = 0
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("stills", "sheet", "preview", "full"))
    p.add_argument("--shots")
    p.add_argument("--quick", action="store_true", help="stills: only the full picture, one spot at real size, and all of them small")
    a = p.parse_args()
    if a.quick and a.what != "stills":
        sys.exit("--quick is for stills")
    cfg = load_project()
    root, fps = cfg["root"], round(cfg.get("fps", 24))
    S, total = shots_of(root)
    pick = a.shots.split(",") if a.shots else list(S)
    if set(pick) - set(S):
        sys.exit(f"No shot {', '.join(set(pick) - set(S))}")
    post = load_post(root)
    fixed = told(root, "FIXED", "") or ""
    fixed = "This cannot be changed in this film, so leave it out: " + (fixed if isinstance(fixed, str) else "; ".join(fixed)) if fixed else ""
    src = root / "out" / ("still" if a.what == "stills" else a.what)
    flow = root / "out" / "clip" if a.what == "sheet" else src          # where neighboring frames are
    out = root / "out" / "review" / a.what
    out.mkdir(parents=True, exist_ok=True)
    made = []

    def clear():
        """pictures of an earlier version would be reviewed as if they were this one"""
        for q in out.glob("*.jpg"):
            k = q.stem.split("-")
            mine = k[0] in pick if a.what == "stills" else any(n in k[1:] for n in pick) if k[0] in ("shot", "big", "cut", "blink") else k[0] in ("impact", "after") and any(S[n][0] <= int(k[1]) <= S[n][1] for n in pick)
            if not a.shots or mine:
                q.unlink()

    @lru_cache(40 if a.what == "stills" else 4)          # grading takes most of the time, and a still is needed for five pictures
    def frame(f, src=src, w=0):
        """a graded frame. w: enough for a picture this wide, so a large frame is halved before it is graded"""
        x = imread(src / f"{f:04d}.png", cv2.IMREAD_UNCHANGED)
        if w and x.shape[1] >= 3.2 * w and x.shape[0] % 2 == x.shape[1] % 2 == 0:
            x = cv2.resize(x, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)
        if post is None:
            return eight_bit(x)
        x = post(x[..., 2::-1].astype(np.float32) / np.iinfo(x.dtype).max, f, total)
        return (np.clip(x, 0, 1)[..., ::-1] * 255 + .5).astype(np.uint8)

    def shield(im):
        """vertical films: what the app covers with its own buttons and text"""
        if post is None or im.shape[0] <= im.shape[1]:
            return im
        from finish_kit import safe_area
        x0, y0, x1, y1 = np.array(safe_area(im.shape[1], im.shape[0])) * np.tile(im.shape[1::-1], 2)
        im = im.copy()
        cv2.rectangle(im, (int(x0), int(y0)), (int(x1), int(y1)), (255, 255, 0), max(im.shape[1] // 500, 1))
        return im

    def save(name, im):
        write_small(out / f"{name}.jpg", im)
        made.append(name)

    def strip(name, frames, cols=6, w=250, src=src):
        fr = [f for f in frames if 0 <= f < total and png_complete(src / f"{f:04d}.png")]
        if fr:
            save(name, sheet([label(small(frame(f, src, w), w), str(f)) for f in fr], cols))
    if a.what == "stills":
        have, lost = stills(root, S)
        if lost:
            print(f"note: still {', '.join(map(str, lost))} left out: rendered before the shots got other numbers, it shows another moment now. Render it again or delete it")
        none = [n for n in pick if not have[n]]
        if none:
            sys.exit(f"No still in out/still for shot {', '.join(none)}. Render one per shot: run_blender.py render_shots.py -- --shot {none[0]} --frames {S[none[0]][0]}")
        have = fresh(root, have)
        clear()
        real = {n: real_photos(root, q) for n, q in real_of(root, S).items()}
        for n in pick:
            for f in have[n]:
                im = frame(f)
                for k, q in enumerate(real.get(n, ([], 0))[0] if not a.quick else ()):
                    ph = on_white(imread(q, cv2.IMREAD_UNCHANGED))
                    save(f"{n}-{f:04d}-beside{k + 1 if k else ''}", sheet([label(cv2.resize(x, (round(x.shape[1] * 800 / x.shape[0]), 800), interpolation=cv2.INTER_AREA), greys(x)) for x in (im, ph)], 2))
                    print(f"shot {n}, frame {f}: greys {greys(im)}, the photograph {q.name} {greys(ph)}")
                save(f"{n}-{f:04d}-full", label(shield(im if im.shape[1] <= 1300 else small(im, 1300)), f"{n} {f}"))
                save(f"{n}-{f:04d}-real", sheet([im[y:y + s, x:x + s] for x, y, s in detailed_spots(im, 1 if a.quick else 4)], 2))
        order = list(S)
        for n, m in zip(order, order[1:]) if not a.quick else ():
            if have[n] and have[m]:
                save(f"neighbors-{n}-{m}", sheet([label(small(frame(have[n][-1]), 560), f"{n} {have[n][-1]}"), label(small(frame(have[m][0]), 560), f"{m} {have[m][0]}")], 2))
        if not a.quick:
            d = root / "out" / "review" / "strangers"
            shutil.rmtree(d, ignore_errors=True)
            d.mkdir(parents=True, exist_ok=True)
            some = [(n, f) for n in order for f in have[n]]
            for i, (n, f) in enumerate(some):
                im = frame(f)
                write_small(d / f"p{i + 1:02d}.jpg", im if im.shape[1] <= 1300 else small(im, 1300))
            (d / "question.md").write_text(STRANGERS, encoding="utf-8")
            (d.parent / "strangers-key.json").write_text(json.dumps({f"p{i + 1:02d}": f"shot {n}, frame {f}" for i, (n, f) in enumerate(some)}, indent=0), encoding="utf-8")
            lineup(root, [(f"still {f}", frame(f)) for n in order for f in have[n]], [(q.name, on_white(imread(q, cv2.IMREAD_UNCHANGED))) for q in dict.fromkeys(q for v in real.values() for q in v[0])])
        save("small", sheet([label(small(frame(f), 200), n) for n in order for f in have[n]], 8))
        f = root / "docs" / "review.md"
        f.parent.mkdir(exist_ok=True)
        if not f.exists():
            f.write_text(TABLE.format(name=cfg.get("name", root.name), topics=" | ".join(TOPICS), line=" | ".join(["---"] * len(TOPICS))), encoding="utf-8")
        text = f.read_text(encoding="utf-8-sig").rstrip("\n")
        new = [n for n, t, why in review_gaps(root, S) if why == "no row for this shot"]
        more = sorted({t for n, t, why in review_gaps(root, S) if "no such column" in why}, key=TOPICS.index)
        when = f.stat().st_mtime
        late = [n for n in review_late(root, S, list(S), when) if n not in new]
        if new or more:
            def head(q):
                return q[:1] == "|" and q[1:].split("|")[0].strip(" *`").lower() == "shot"
            for t in more:                      # a table from before this topic existed
                text = "\n".join(q.rstrip() + (f" {t} |" if head(q) else " --- |" if set(q) <= set("|-: ") else "  |") if q.startswith("|") else q for q in text.split("\n"))
            wide = next(filter(head, text.split("\n"))).count("|") - 2
            f.write_text(text + "\n" + "".join(f"| {n} |{'  |' * wide}\n" for n in new), encoding="utf-8")
            os.utime(f, (when, when))           # adding an empty row is not a review
        none = [n for n in S if not real.get(n, ([], False))[1]]
        if none:
            for why in dict.fromkeys(unreal(root, real_of(root, S).get(n)) for n in none):
                print(f"shot {', '.join(n for n in none if unreal(root, real_of(root, S).get(n)) == why)}: nothing real to compare with. {why}")
            print("Look for photographs of the same thing, in the same kind of light, and keep them for comparing only")
        if fixed:
            print(f"Tell the reviewers too: {fixed}")
        print(f"docs/review.md: {len(review_gaps(root, S))} cells still to fill in" + (f"; stills newer than the review: {', '.join(late)}, look at those again and correct their rows" if late else ""))
    else:
        clear()
        blind = [], []
        for n in pick:
            x, y = S[n]
            strip(f"shot-{n}", [f for f in range(x, y + 1) if png_complete(src / f"{f:04d}.png")] if a.what == "sheet" else sorted({int(round(v)) for v in np.linspace(x, y, 12)}))
            mid = next((f for f in sorted(range(x, y + 1), key=lambda f: abs(f - (x + y) // 2)) if png_complete(src / f"{f:04d}.png")), None)
            if mid is not None:
                save(f"big-{n}", label(frame(mid), str(mid)))
        for n, m in zip(list(S), list(S)[1:]):
            if n in pick or m in pick:
                c = S[m][0]
                strip(f"cut-{n}-{m}", range(c - 4, c + 4), cols=4, w=300, src=flow)
                if f"cut-{n}-{m}" not in made:
                    blind[0].append(f"{n}-{m}")
        jolts, begun = [int(k["frame"]) for k in load_marks()], time.time()
        for n in pick:
            x, y = S[n]
            print(f"shot {n}: looking for spots that blink, {y - x + 1} frames, {time.time() - begun:.0f} s so far", flush=True)
            if all(png_complete(flow / f"{f:04d}.png") for f in range(x, y + 1)):
                rows = []
                for v, f, u, w in blinks(lambda f: eight_bit(imread(flow / f"{f:04d}.png", cv2.IMREAD_UNCHANGED))[..., :3], x, y, jolts):
                    for q in np.clip(range(f - 2, f + 2), x, y):
                        im = frame(q, flow)
                        H, W = im.shape[:2]
                        s = min(max(W // 4, 200), H, W)
                        cx, cy = int(np.clip(u * W - s / 2, 0, W - s)), int(np.clip(w * H - s / 2, 0, H - s))
                        rows.append(label(im[cy:cy + s, cx:cx + s], str(q)))
                    print(f"shot {n}: something changes with frame {f} around {u:.0%} from the left, {w:.0%} from the top, strength {v:.0f}")
                if rows:
                    save(f"blink-{n}", sheet(rows, 4))
            else:
                blind[1].append(n)
        if blind[0]:
            print(f"NOT LOOKED AT: the cuts {', '.join(blind[0])}, their frames were not rendered" + (". render_film.py sheet makes them" if a.what == "sheet" else ""))
        if blind[1]:
            print(f"NOT LOOKED AT for spots that blink: shot {', '.join(blind[1])}. That needs all frames of a shot" + (", so name it with render_film.py sheet --clip, or make a preview" if a.what == "sheet" else ""))
        done, lost = set(), []
        for k in events(load_marks(), True):
            f = int(k["frame"])
            if any(abs(f - q) < 5 for q in done) or not any(S[n][0] <= f <= S[n][1] for n in pick):
                continue
            done.add(f)
            strip(f"impact-{f:04d}-{k['kind']}", range(f - 2, f + 10), src=flow)
            strip(f"after-{f:04d}-{k['kind']}", [q for q in range(f, f + 2 * fps + 1) if png_complete(src / f"{q:04d}.png")] if a.what == "sheet" else range(f, f + 2 * fps + 1, max(fps // 4, 1)), cols=5)
            a0, b0 = next(S[n] for n in S if S[n][0] <= f <= S[n][1])
            if not all(png_complete(flow / f"{q:04d}.png") for q in range(max(f - 2, a0), min(f + 10, b0 + 1))):
                lost.append(f"{k['kind']} at frame {f}")
        if lost:
            print(f"NOT LOOKED AT: {', '.join(lost)}, not all of their frames were rendered" + (". Name them with render_film.py sheet --clip, or make a preview" if a.what == "sheet" else ""))
        intent = told(root, "INTENT", {})
        text = "What each shot is meant to do:\n" + "\n".join(f"- {n}, frames {S[n][0]}-{S[n][1]}: {intent.get(n, '(not written down)')}" for n in S) + "\n"
        (out / "viewer-1.md").write_text(ONE.format(n=len(S)), encoding="utf-8")
        b = root / "docs" / "brand-look.md"
        brand = f"How the maker's own pictures look is written down in {b.as_posix()}: read it first, then say where this film does not look as if it came from the same house.\n" if b.exists() and brand_look(root) == "seen" else ""
        (out / "viewer-2.md").write_text(TWO.format(photos=(root / "photos").as_posix(), intent=text, brand=brand, fixed=f"{fixed}\n" if fixed else ""), encoding="utf-8")
        if not all(n in intent for n in S):
            print('INTENT in shots.py is missing for some shots: INTENT = {"A": "one sentence: what the viewer should see and feel"}. Without it nobody can say whether a shot does its job.')
        if not done:
            print("No impacts in marks.json for these shots. If something lands, hits or snaps, list it there (motion_kit.save_marks), so its frames can be looked at.")
    result(f"{len(made)} pictures in {out.relative_to(root)}: {', '.join(made[:14])}{' ...' if len(made) > 14 else ''}")


if __name__ == "__main__":
    main()
