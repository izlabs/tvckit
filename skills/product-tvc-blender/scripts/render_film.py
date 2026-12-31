# SPDX-License-Identifier: GPL-3.0-or-later
"""Renders the shots one after another, resumes after a shutdown, retries when the graphics card crashes Blender.

python render_film.py look                          the whole film in Workbench, in a minute or two, as out/look.mp4: movement, framing, cuts, timing
python render_film.py approve --approved "..." [--frames 24,72]     keep these stills as the ones the owner approved (out/approved), instead of older ones
python render_film.py sheet [--every 6] [--clip 24-149]   what the owner decides on: 4 frames a second of the whole film exactly as the final render makes them, and
                                                    the stretches around the impacts in marks.json as moving pictures, 720 on the short side (--size).
                                                    --clip none (the sheet alone, half the time: not even the frames around the cuts), or all, or 24-60,96-130. Goes on where it stopped; finish_film.py sheet puts both together
python render_film.py approve --sheet --approved "..."   the owner said yes to the sheet: its frame nearest the middle of every shot (or --frames) becomes the approved still
python render_film.py estimate                      time final-size frames of every shot on a card that is already hot, report when the finished film is ready.
                                                    Never work this out from the preview: a film announced as 90 minutes that way took 2 hours 40
python render_film.py preview [--shots A,B] [--skim] [--size 720]   the whole film at half size, 16 samples; --size is the short side in pixels;
                                                    --skim renders every 8th frame of every shot first
python render_film.py full --approved "the owner's OK, word for word"     the final render
python render_film.py status                        while it renders, from another window: frames done, when it will be ready, and whether that is later than promised
python render_film.py pause [--minutes 15]          let a test render go first: the film stops after the frame in work, frees the card, and goes on by itself
python render_film.py resume                        end the pause now
python render_film.py shelve --name first-idea      the owner wants another film of the same product: everything rendered for this one moves to out/versions/first-idea,
                                                    its code is copied there, what its simulations computed moves too, and the folders are clean. The product stays

A preview or final render first wants docs/review.md filled in for every shot: lettering, continuity, separation, framing, realism, afterwards. review_pack.py stills
makes the pictures and the empty table. A film rendered from unreviewed stills was thrown away three times in a row.
While another Blender is running it waits (up to --wait minutes) instead of skipping shots.
Finished frames are skipped. After editing a shot add --redo to render just that one again: preview --shots B --redo. --redo deletes the frames of each
shot when its turn comes, so if it is interrupted run the command again WITHOUT --redo: it finishes what is left.
When shots.py, a texture or the product changed since a shot was rendered, every 8th frame and the frames around its impacts are rendered again and
compared: if the picture is the same the shot is kept, otherwise the script says so and stops there. Noise does not count in that comparison, so a cure
for flicker other than SAMPLES needs --redo. Approved stills are compared too, so the film cannot drift away from them.
A shot whose length, position, size, look or --samples changed no longer counts as finished; the script names it.
Do not edit the project while it renders; copy the folder to try something.
The final render requires the approval sentence, because a long render nobody had approved was the costliest mistake so far. It also requires an estimate,
because the owner says yes to a time as well. Both are logged in docs/journal.md, and at the end what it really took."""
import argparse
import ast
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
import run_blender  # noqa: E402
from motion_kit import load_marks  # noqa: E402
from tvc_common import approved, eight_bit, imread, load_post, load_project, parse_frames, pause_left, png_complete, result, stale, stills, write_whole  # noqa: E402


STALL = 1200        # seconds without a finished frame or any other log line before Blender counts as hung
ENCODE = .35        # seconds finish_film.py full needs per frame and megapixel besides finish.py itself: reading, encoding three times, checking (measured: .30)
RESERVE = 1.2       # for a machine that has other things to do as well


def told(root, name, default=None):
    """a plain value written in shots.py, such as INTENT, read without Blender"""
    f = root / "shots.py"
    for n in ast.parse(f.read_text(encoding="utf-8-sig")).body if f.exists() else ():
        if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == name for t in n.targets):
            try:
                return ast.literal_eval(n.value)
            except ValueError:
                sys.exit(f"{name} in shots.py (line {n.lineno}) must be written out in plain numbers and names, such as {{\"A\": 48}}: the scripts read it without running the file")
    return default


def shots_of(root):
    """read SHOTS without Blender: shots.py imports bpy, so it cannot simply be run here"""
    f = root / "shots.py"
    if not f.exists():
        sys.exit("The project has no shots.py yet")
    try:
        code = ast.parse(f.read_text(encoding="utf-8-sig")).body
    except SyntaxError as e:
        sys.exit(f"shots.py, line {e.lineno}: {e.msg}: {(e.text or '').strip()}")
    try:
        S = next(ast.literal_eval(n.value) for n in code if isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "SHOTS" for t in n.targets))
        S = {k: (int(x), int(y)) for k, (x, y) in S.items()}
    except (StopIteration, ValueError, TypeError, AttributeError):
        S = {}
    if not S:
        sys.exit('shots.py must contain SHOTS = {"A": (0, 47), "B": (48, 95)} written out in plain numbers, first and last frame of every shot')
    prev = -1
    for k, (x, y) in S.items():
        if x != prev + 1 or y < x:
            sys.exit(f"Shot {k} starts at frame {x}, expected {prev + 1}. Shots must be numbered without gaps.")
        prev = y
    return S, prev + 1


def ledger(cfg, mode, S):
    """out/<mode>/made.json keeps the frame range, size and look each shot was rendered with. Frames are numbered through the whole film,
    so a longer shot A moves every later shot and their old files hold the wrong picture. Returns the record, what applies now, and the outdated shots."""
    d = cfg["root"] / "out" / mode
    f, made = d / "made.json", {}
    if f.exists():
        try:
            made = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            try:
                made = json.loads(f.with_name("made.json.bak").read_text(encoding="utf-8"))
                print(f"{f} is damaged, the copy from the render before is used")
            except (OSError, ValueError):
                sys.exit(f"{f} is damaged. Delete it, then render the shots again with --redo")
    now = {n: [x, y, *cfg["size"], cfg["look"], cfg["view"]] for n, (x, y) in S.items()}
    old = [n for n, (x, y) in S.items() if made.get(n, [])[:6] != now[n] and any((d / f"{q:04d}.png").exists() for q in range(x, y + 1))]
    return made, now, old


def clock(t):
    return time.strftime("%H:%M" if time.strftime("%j", time.localtime(t)) == time.strftime("%j") else "%H:%M on %d %B", time.localtime(t))


def read(f):
    """a small record, {} when it is missing or was cut short"""
    try:
        return json.loads(Path(f).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def one(e, k):
    """estimated seconds for frame k of a shot, counted from its first frame, read off between the frames that were timed"""
    q = sorted((int(n), v) for n, v in e["frames"].items())
    return float(np.interp(k, [n for n, _ in q], [v for _, v in q]))


def to_go(root, S, pick, out, E):
    """(estimated seconds for the frames of these shots that are still missing, their number)"""
    s, n, hold = 0.0, 0, told(root, "HOLD", {}) or {}
    for k in pick:
        x, y = S[k]
        a, b = hold.get(k, (0, -1))
        miss = [f for f in range(x, y + 1) if not png_complete(out / f"{f:04d}.png")]
        n += len(miss)
        if miss:
            s += E[k]["start"] + sum(one(E[k], f - x) for f in miss if not (a < f < b and f != (a + b) // 2))
    return s, n


def probes(root, S, n, out):
    """the finished frames of a shot that are rendered again when a file it was made from has changed, [] when nothing changed"""
    x, y = S[n]
    done = [f for f in range(x, y + 1) if png_complete(out / f"{f:04d}.png")]
    if not done or stale(root, out / f"used-{n}.json") == []:
        return []
    near = {int(k["frame"]) + i for k in load_marks(path=root / "marks.json") for i in range(-2, 6)}      # a moved impact shows only here; a mark may be 48.5
    return sorted({f for f in done if (f - x) % 8 == 0 or f in near} | {done[0], done[-1]})


def to_compare(root, S, pick, out, E):
    """estimated seconds for looking whether these finished shots still make their picture"""
    return sum(2 * E[n]["start"] + sum(one(E[n], f - S[n][0]) for f in q) for n in pick if (q := probes(root, S, n, out)))


def status(root, S, E):
    """how far the final render is, and whether the time the owner was told still holds. Returns None when nothing is under way"""
    out = root / "out" / "full"
    run, F = read(out / "run.json"), E.get("shots", {})
    if not run or not set(run["shots"]) <= set(F) & set(S):
        return None
    if run.get("done"):
        return f"all frames of shot {', '.join(run['shots'])} were done at {clock(run['done'])}. Next: finish_film.py full"
    if run.get("failed"):
        return f"the final render STOPPED by itself: {run['failed']}"
    log = re.findall(r"^\0*(\d+) (\S+) (\d+) ([\d.]+)$", (out / "times.txt").read_text(errors="replace"), re.M) if (out / "times.txt").exists() else []        # a power cut leaves zeros
    log = [(float(t), one(F[n], int(k))) for w, n, k, t in log if n in F and float(w) >= run["begun"]][-24:]
    pace = sum(t for t, _ in log) / sum(t for _, t in log) if log else 1.0
    s, n = to_go(root, S, run["shots"], out, F)
    made = read(out / "made.json")
    if again := to_compare(root, S, [k for k in run["shots"] if made.get(k) != ["redo"]], out, F):
        s += again
    end = time.time() + s * pace + E["finish"] + pause_left(root)
    all_ = sum(S[k][1] - S[k][0] + 1 for k in run["shots"])
    text = f"{all_ - n} of {all_} frames done" + (f", the last {len(log)} took {pace:.2f} times the estimate" if log else "") + ("; finished shots are still to be compared with the files that changed" if again else "") + f"; the finished film is ready about {clock(end)}"
    late = (end - run["promised"]) / 60
    if late > max(5, .1 * (run["promised"] - run["begun"]) / 60):
        text += f". That is {late:.0f} min LATER than the {clock(run['promised'])} that was promised: tell the owner the new time now, not when it has passed"
    return text


def breathe(root):
    """wait while the film is paused"""
    if s := pause_left(root):
        print("paused: a test render goes first. render_film.py status tells until when, resume ends it", flush=True)
        while s := pause_left(root):
            time.sleep(min(s, 3))


TOPICS = ("Lettering", "Continuity", "Separation", "Framing", "Realism", "Afterwards")


def review_gaps(root, shots):
    """what docs/review.md still lacks: [(shot, topic, why)]. A cell counts when it says what was seen; an empty one, or one starting with "fault", does not"""
    f = root / "docs" / "review.md"
    if not f.exists():
        return [(n, "everything", "docs/review.md does not exist") for n in shots]
    rows, head = {}, list(TOPICS)
    for line in f.read_text(encoding="utf-8-sig").splitlines():
        c = [q.strip() for q in line.strip()[1:].removesuffix("|").split("|")]
        if line.strip().startswith("|") and len(c) > 2:
            if c[0].strip("*` ").lower() == "shot":
                head = [q.strip("*` ").capitalize() for q in c[1:]]
            else:
                rows[c[0].strip("*` ")] = dict(zip(head, c[1:]))
    out, real = [], real_of(root, shots)
    for n in shots:
        if n not in rows:
            out.append((n, "everything", "no row for this shot"))
            continue
        for t in TOPICS:
            v = rows[n].get(t, "")
            if t not in head:
                out.append((n, t, "the table has no such column yet, review_pack.py stills adds it"))
            elif len(v) < 2 or re.match(r"[\W_]*fault", v, re.I):
                out.append((n, t, "empty" if len(v) < 2 else v))
            elif t == "Realism" and not real_photos(root, real.get(n))[1]:
                out.append((n, t, f"compared with what? {unreal(root, real.get(n))}"))
    return out


def brand_look(root):
    """what docs/brand-look.md says: "none" (no brand, with the reason, or a project made before version 4), "seen" (its first table is filled in) or "" """
    f = root / "docs" / "brand-look.md"
    text = [q.strip() for q in f.read_text(encoding="utf-8-sig").splitlines()] if f.exists() else ["none: no such file"]
    if any(re.match(r"none\s*:\s*\S", q, re.I) for q in text):
        return "none"
    first = text[:next((i for i, q in enumerate(text) if q.startswith("## ")), None)]         # the table below says what the film uses, not what was seen
    rows = [[c.strip() for c in q.strip("|").split("|")] for q in first if q.startswith("|")]
    return "seen" if sum(len(c) > 1 and len(c[1]) > 2 and c[1] != "Seen" and not set(c[1]) <= set("-: ") for c in rows) >= 4 else ""


def brand_gap(root):
    """why docs/brand-look.md does not count yet, "" when it does"""
    if brand_look(root):
        return ""
    return "docs/brand-look.md is still empty. A film that passed every check was turned down because it did not look like the brand. Look at the maker's own pages, fill in the table (or write \"none: why\" where there is no brand), compare the film with it"


def finish_gap(root):
    """parts in docs/detail-table.md whose finish nobody wrote down, as a sentence, "" when there are none (or the table is older than that column)"""
    f = root / "docs" / "detail-table.md"
    rows = [[c.strip() for c in q.strip().strip("|").split("|")] for q in f.read_text(encoding="utf-8-sig").splitlines() if q.strip().startswith("|")] if f.exists() else []
    col = next((i for i, c in enumerate(rows[0]) if c.lower().startswith("finish")), None) if rows else None
    if col is None:
        return ""
    bare = [c[0] for c in rows[1:] if len(c[0]) > 1 and not set(c[0]) <= set("-: ") and (len(c) <= col or len(c[col]) < 4)]
    return f"docs/detail-table.md does not say how these parts are finished: {', '.join(bare[:6])}{' and more' if len(bare) > 6 else ''}. Gloss, satin or matte, and how we know (a campaign picture is no evidence). A whole sheet was made with a glossy can, and the real one is matte" if bare else ""


NO_REAL = 'REAL in shots.py names no photograph: REAL = {"A": "photos/real/pour.jpg"}, or "seen: <address>, what it shows" for one that may only be looked at, or "none: the client wants a clay look" where a photograph is not the goal'


def real_of(root, shots):
    """REAL from shots.py, for every shot; one text or list for the whole film counts for all of them"""
    v = told(root, "REAL", {}) or {}
    return v if isinstance(v, dict) else dict.fromkeys(shots, v)


def real_photos(root, what):
    """([photographs], is this answered) for one entry of REAL in shots.py: a file, a list of files, "seen: address, what it shows", or "none: why" """
    what = [what] if isinstance(what, str) else list(what or ())
    said = [q for q in what if re.match(r"(none|seen)\s*:\s*\S", q)]
    f = [root / q for q in what if q not in said and (root / q).is_file()]
    return f, bool(what) and len(f) + len(said) == len(what)


def unreal(root, what):
    """why an entry of REAL does not count"""
    gone = [q for q in ([what] if isinstance(what, str) else what or ()) if not re.match(r"(none|seen)\b", q) and not (root / q).is_file()]
    return f"REAL in shots.py names {', '.join(gone)}, and there is no such file" if gone else NO_REAL


def review_late(root, S, shots, when=None):
    """{shot: [stills]} that were rendered after docs/review.md was written: the review speaks about another picture"""
    f = root / "docs" / "review.md"
    when = when or (f.stat().st_mtime if f.exists() else 0)
    have = stills(root, S)[0]
    late = {n: [k for k in have[n] if (root / "out" / "still" / f"{k:04d}.png").stat().st_mtime > when + 5] for n in shots}
    return {n: k for n, k in late.items() if k}


def compare(a, b):
    """(is it the same picture, share of the picture that differs, box around that, (how many blocks, by how much at most)). Blocks of 8 pixels are averaged
    first, so noise does not count"""
    import cv2
    import numpy as np
    A, B = (eight_bit(imread(q, cv2.IMREAD_UNCHANGED)).astype(np.float32) for q in (a, b))
    if A.shape != B.shape:
        return False, 1.0, None, (0, 255.0)
    h, w = A.shape[0] // 8, A.shape[1] // 8
    d = np.abs(cv2.resize(A, (w, h), interpolation=cv2.INTER_AREA) - cv2.resize(B, (w, h), interpolation=cv2.INTER_AREA)).max(-1)
    n, top, d = int((d > 3).sum()), float(d.max()), d > 3
    if n <= 1:
        return True, 0.0, None, (n, top)
    y, x = np.nonzero(d)
    return False, float(d.mean()), (int(x.min()) * 8, int(y.min()) * 8, int(x.max()) * 8 + 8, int(y.max()) * 8 + 8), (n, top)


def unseen(q):
    """a difference nobody sees, from compare(): a part that sits a fraction of a pixel elsewhere stopped a film that was right (3 blocks, by 4 of 255)"""
    return not q[0] and q[3][0] <= 12 and q[3][1] <= 8


def still_true(root, n, out, frames, args, wait):
    """render a few finished frames of a shot again: does today's project still make that picture? Returns the frames that differ, None when it failed"""
    d = root / "out" / "probe"
    shutil.rmtree(d, ignore_errors=True)
    a = ["--shot", n, *args, "--out", "out/probe", "--frames", ",".join(map(str, frames))]
    if not shoot(root, a, wait, tries=2)[0]:
        return None
    bad = []
    for f in frames:
        ok, share, where, _ = q = compare(out / f"{f:04d}.png", d / f"{f:04d}.png")
        if not ok and not unseen(q):
            bad.append(f"frame {f}: {share:.1%} of the picture" + (f", inside {','.join(map(str, where))}" if where else ", another size"))
    old, new = read(out / f"used-{n}.json"), read(d / f"used-{n}.json")
    was, will = old.get("samples"), new.get("samples")
    if was and will and was != will:            # noise does not count in the comparison, so a change of SAMPLES would go unseen
        bad.insert(0, f"they have {was} samples, today's shots.py asks for {will}")
    if not bad:
        write_whole(out / f"used-{n}.json", json.dumps(new | {"frames": old.get("frames", [])}, indent=0, sort_keys=True))
    return bad


def shoot(root, args, wait, may_pause=True, tries=4):
    """render_shots.py once, and once more after every pause: (did it work, its log)"""
    while True:
        if may_pause:
            breathe(root)
        ok = run_blender.run("render_shots.py", args, root, tries=tries, quiet=True, wait=wait, stall=STALL)
        logs = sorted((root / "out" / "logs").glob("*render_shots.log"), key=lambda q: q.stat().st_mtime)
        log = logs[-1].read_text(encoding="utf-8", errors="replace") if logs else ""
        if not ok or not may_pause or ": PAUSED after" not in log:
            return ok, log


def events(marks, say=False):
    """the impacts without a ticking that only runs along: a kind that comes six times or more at even steps, moves nothing (no objects, no jolt), when there are
    other kinds"""
    at = {}
    for k in marks:
        at.setdefault(k.get("kind"), []).append(k)
    beat = {n: len(v) for n, v in at.items() if len(v) > 5 and not any(k.get("jolt") or k.get("objects") for k in v)
            and max(gap := np.diff(sorted(k["frame"] for k in v))) - min(gap) < 1.01 and min(gap) > 3}
    if len(beat) == len(at):
        return list(marks)
    if beat and say:
        print("note: " + ", ".join(f"{v} x {n}" for n, v in beat.items()) + " in marks.json taken for a ticking that only runs along: no moving pictures of these. If something lands there, name the frames with --clip", flush=True)
    return [k for k in marks if k.get("kind") not in beat]


def stretches(text, marks, total, fps):
    """[[first, last], ...] of the film that the owner sees moving: what --clip says, else ("impacts") a second on both sides of every impact"""
    text = "" if text == "impacts" else text
    if text == "none":
        return []
    if text and text != "all":
        try:
            out = [[int(q.partition("-")[0]), int(q.partition("-")[2] or q)] for q in text.split(",")]
        except ValueError:
            sys.exit(f"--clip wants none, all, impacts, or film frames such as 24-60,96-130, got {text}")
        if any(x < 0 or y < x or y >= total for x, y in out):
            sys.exit(f"--clip {text}: the film has the frames 0-{total - 1}")
    else:
        out = [[0, total - 1]] if text else [[max(int(k["frame"]) - fps, 0), min(int(k["frame"]) + fps, total - 1)] for k in events(marks, True) if k["frame"] < total]
    got = []
    for x, y in sorted(out):
        if got and x - got[-1][1] <= fps // 2:          # a gap of less than half a second is no pause, it is a stumble
            got[-1][1] = max(got[-1][1], y)
        else:
            got.append([x, y])
    return got


def same_still(root, n, d, k, F, wait):
    """does today's project still make these pictures of a shot in out/sheet or out/clip? A few of them are rendered again. True, the reason why not, or None when
    that could not be found out"""
    if not F:
        return "nothing to compare"
    near = {int(q["frame"]) + i for q in events(load_marks(path=root / "marks.json")) for i in range(-1, 5)}
    probe = sorted({*F[::max(len(F) // 3, 1)], F[-1]} | (near & set(F) if d.name == "clip" else set()))
    with_ = read(d / f"used-{n}.json").get("samples")           # with as many samples as they have; whether that is the right number, the caller has looked at
    bad = still_true(root, n, d, probe, ["--mode", "full", "--scale", f"{k:.6f}"] + (["--samples", str(with_)] if with_ else []), wait)
    return None if bad is None else "; ".join(bad[:2]) or True


def sheet(root, cfg, S, pick, total, a):
    """4 frames a second as the final render makes them, and the moments in which things touch as moving pictures. Without --shots every shot is looked at: one
    that is out of date is compared first and kept if it still looks the same. Shots named with --shots were edited on purpose: from zero, the others are compared"""
    note, t0, miss, made = root / "out" / "sheet" / "sheet.json", time.time(), [], {}
    was = read(note)
    long, was = was.get("total", total), was.get("asked", {})
    if long != total and a.clip is None and re.match(r"\d", was.get("clip") or ""):          # these frames show something else by now
        print(f"note: the film had {long} frames and has {total} now, so --clip {was.pop('clip')} is not used again. Name the frames as they are today, otherwise the clip shows the impacts", flush=True)
    ask = {k: (getattr(a, k) if getattr(a, k) is not None else was.get(k)) or None for k in ("every", "clip", "size", "samples")}
    if any(v is not None and getattr(a, k) is None for k, v in ask.items()):
        print("as last time: " + " ".join(f"--{k} {v}" for k, v in ask.items() if v is not None and getattr(a, k) is None), flush=True)
    every, size = ask["every"] or max(round(cfg["fps"] / 4), 1), ask["size"] or 720
    F = sorted({*range(0, total, every)} | {(x + y) // 2 for x, y in S.values() if not any(x <= f <= y for f in range(0, total, every))})
    clip = stretches(ask["clip"], load_marks(path=root / "marks.json"), total, cfg["fps"])
    if not clip:
        print("note: no moving pictures" + ("" if ask["clip"] else ": marks.json lists no impact") + ". Stills cannot show a click, a stop or a swing; name the stretch that matters with --clip 24-60", flush=True)
    cuts = {f for x, _ in S.values() if x for f in range(x - 4, x + 4) if f < total and ask["clip"] != "none"}          # not for the owner: review_pack.py shows both sides of every cut
    note.parent.mkdir(parents=True, exist_ok=True)
    write_whole(note, json.dumps(dict(every=every, frames=F, clip=clip, total=total, asked=ask)))
    jobs = (("sheet", F, 1.0), ("clip", sorted(cuts | {f for x, y in clip for f in range(x, y + 1)}), min(size / min(cfg["size"]), 1.0)))
    for what, want, k in jobs:
        d = root / "out" / what
        for n in S:
            x, y = S[n]
            mine, have = [f for f in want if x <= f <= y], [f for f in range(x, y + 1) if png_complete(d / f"{f:04d}.png")]
            if n not in pick and not have:
                continue
            used, will = read(d / f"used-{n}.json"), ask["samples"] or (told(root, "SAMPLES", {}) or {}).get(n, 20)
            other = "another size" if abs(used.get("scale", 0) - k) > 1e-6 else f"{used.get('samples')} samples instead of {will}" if used.get("samples") != will else ""
            if have and (other or stale(root, d / f"used-{n}.json") != []):         # old and new pictures must never stand side by side
                keep = [f for f in have if f in set(mine) & set(used.get("frames", ()))]         # one that was another shot's before a cut moved is not its own
                why = other or ("edited" if a.shots and n in pick else same_still(root, n, d, k, keep, a.wait))
                if why is None:
                    print(f"{what}, shot {n}: something changed since it was rendered, but the frames for the comparison could not be made, see the newest file in out/logs. Nothing was deleted", flush=True)
                    miss.append(f"shot {n} not compared")
                    continue
                if why is True:
                    print(f"{what}, shot {n}: something changed since it was rendered, the pictures are still the same, kept", flush=True)
                    for f in set(have) - set(keep):          # not compared, so nobody knows
                        (d / f"{f:04d}.png").unlink()
                else:
                    print(f"{what}, shot {n}: {len(have)} frames thrown away and rendered again ({why})", flush=True)
                    for f in range(x, y + 1):
                        (d / f"{f:04d}.png").unlink(missing_ok=True)
                    (d / f"used-{n}.json").unlink(missing_ok=True)
            done = set(read(d / f"used-{n}.json").get("frames", ()))
            if set(mine) <= done and all(png_complete(d / f"{f:04d}.png") for f in mine):          # also when there is nothing to do here
                made[what] = made.get(what, 0) + len(mine)
                continue
            t = time.time()
            args = ["--shot", n, "--mode", "full", "--out", f"out/{what}", "--scale", f"{k:.6f}", "--frames", ",".join(map(str, mine))] + (["--samples", str(ask["samples"])] if ask["samples"] else [])
            ok, _ = shoot(root, args, a.wait)
            gone = [f for f in mine if not png_complete(d / f"{f:04d}.png")]
            miss += gone if ok or gone else [n]
            made[what] = made.get(what, 0) + len(mine) - len(gone)
            print(f"{what}, shot {n}: {len(mine) - len(gone)} frames, {time.time() - t:.0f} s", flush=True)
    result(f"{made.get('sheet', 0)} frames for the sheet, {made.get('clip', 0)} for the clip and the cuts, ran {(time.time() - t0) / 60:.1f} min. Next: finish_film.py sheet, look at it yourself, then estimate: the owner gets the time together with the sheet"
           + (f"; MISSING: {miss[:12]}. The same command goes on where it stopped" if miss else ""), ok=not miss)


FILM = ("approved", "clip", "estimate", "full", "lights", "look", "preview", "probe", "proof", "review", "sheet", "spots", "still", "still-crop", "still-graded", "still-grey", "steam", "test", "tryout", "view")          # folders in out/ that belong to one film, not to the product
CODE = ("shots.py", "motion.py", "music.py", "finish.py", "steam.py", "simulate.py", "materials.py", "project.json", "docs/shot-list.md")


def shelve(root, name, note):
    """put everything of this film aside under a name; the next idea starts with clean folders"""
    if not name or re.search(r'[\\/:*?"<>|]', name) or name.strip(". ") != name:
        sys.exit("Give the film that is put aside a plain name: shelve --name first-idea")
    d = root / "out" / "versions" / name
    half = d / "not-finished"                   # there while things are being moved: the same command goes on after an interruption
    if d.exists() and not half.exists():
        sys.exit(f"{d} exists already, nothing was moved. Take another name")
    if pause_left(root):
        sys.exit("The film is paused, and a waiting render would write new frames into the empty folders. Stop that process, then render_film.py resume, then this again; nothing was moved")
    run_blender.worker_stop(root)
    if run_blender.running_blenders():
        sys.exit("A Blender is running. If it renders this film, wait or stop it first; nothing was moved")
    out = root / "out"
    go = [out / n for n in FILM] + sorted(out.glob("*.mp4")) + sorted(out.glob("*-sheet.jpg")) + [out / n for n in ("music.wav", "music.json", "master.wav")] + [root / "marks.json", root / "docs" / "review.md"]
    go = [q for q in go if q.exists()]
    ran = root / "sim" / "out"                  # what a simulation computed belongs to the film too: the next idea would write over it
    if not go and not half.exists():
        sys.exit("Nothing has been rendered for this film yet, there is nothing to put aside")
    kept = {q for q in CODE if (root / q).exists()}
    for q in out.glob("*/used-*.json"):         # curves, poured heaps, modules of its own: whatever the shots were made from
        kept |= {k for k in read(q).get("files", {}) if not k.startswith(("skill/", "out/", "sim/out/", "tex/", "photos/", "parts/")) and (root / k).is_file()}
    kept |= {q.relative_to(root).as_posix() for q in (root / "sim").glob("*") if q.suffix in (".py", ".npz", ".json") and not q.stem.endswith("-field")}
    kept -= {"marks.json", "docs/review.md"}    # these move
    d.mkdir(parents=True, exist_ok=True)
    if not half.exists() or half.read_text(encoding="utf-8") != "copied":
        half.write_text("", encoding="utf-8")
        for q in sorted(kept):
            (d / q).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / q, d / q)
        half.write_text("copied", encoding="utf-8")
    stuck = []
    if ran.exists() and any(ran.iterdir()):
        go.append(ran)
        (d / "sim").mkdir(exist_ok=True)
    for q in go:
        try:
            q.rename(d / "sim" / "out" if q == ran else d / q.name)
        except OSError:
            stuck.append(q.name)
    if stuck:
        sys.exit(f"{', '.join(stuck)} could not be moved, probably open in a player or another window. {len(go) - len(stuck)} others are in {d}. Close it and run the same command again")
    half.unlink()
    left = [q.name for q in sorted(out.iterdir()) if q.is_dir() and q.name not in ("versions", "logs", "worker", "match", "views") and any(q.glob("[0-9][0-9][0-9][0-9].png"))]
    note(f"film \"{name}\" put aside in out/versions/{name}: {', '.join(q.name for q in go)}; copies of {', '.join(sorted(kept))}")
    result(f"{len(go)} folders and files moved to out/versions/{name}, {len(kept)} files copied. The product is untouched. shots.py and the others here still tell the old film: write the new one over them"
           + (f". Folders of your own with frames in them stayed in out/: {', '.join(left)}" if left else ""))


def look(root, cfg, S, pick, total, wait):
    """a draft of the whole film without light"""
    d = root / "out" / "look"
    made, now, old = ledger(cfg, "look", S)
    if set(old) - set(pick):
        print(f"shot {', '.join(n for n in old if n not in pick)}: moved to other frames since the last draft, drawn again too", flush=True)
        pick = [n for n in S if n in pick or n in old]
    for n in pick:
        x, y = S[n]
        t = time.time()
        if not run_blender.run("render_shots.py", ["--shot", n, "--mode", "look", "--again"], root, quiet=True, wait=wait):
            sys.exit(f"Shot {n} failed, see the log above")
        made[n] = now[n]
        write_whole(d / "made.json", json.dumps(made))
        print(f"shot {n}: {time.time() - t:.0f} s for {y - x + 1} frames", flush=True)
    if any(not png_complete(d / f"{f:04d}.png") for f in range(total)):
        result(f"drafts of shot {', '.join(pick)} in out/look; look.mp4 is made once every shot has one")
        return
    wav = root / "out" / "music.wav"
    snd = ["-i", str(wav), "-map", "0:v", "-map", "1:a", "-c:a", "aac"] if wav.exists() else []
    if subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", str(cfg["fps"]), "-start_number", "0", "-i", str(d / "%04d.png"), *snd, "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p", "-t", f"{total / cfg['fps']:.5f}", str(root / "out" / "look.mp4")]).returncode:
        sys.exit("ffmpeg failed while making look.mp4")
    result(f"out/look.mp4, {total} frames{' with the music' if snd else ''}. Judge movement, framing and cuts here; light, material and sharpness mean nothing in it")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("look", "sheet", "approve", "estimate", "preview", "full", "status", "pause", "resume", "shelve"))
    p.add_argument("--shots")
    p.add_argument("--samples", type=int, help="for a test. The number a shot needs belongs into SAMPLES in shots.py, else it has 20. sheet: default as last time, 0 = as in the film")
    p.add_argument("--redo", action="store_true")
    p.add_argument("--skim", action="store_true")
    p.add_argument("--size", type=int, help="preview: short side in pixels, 720 for a 720p preview; default: as last time, else half size. sheet: the same for the clip, default 720")
    p.add_argument("--wait", type=float, default=120, help="minutes to wait for another Blender")
    p.add_argument("--minutes", type=float, default=15, help="pause only: how long")
    p.add_argument("--warm", type=float, default=60, help="estimate only: seconds of work before the first timing counts")
    p.add_argument("--no-review", metavar="WHY", help="for a technical test: go past the review, the brand look and the finish of every part; the reason is logged in docs/journal.md")
    p.add_argument("--approved")
    p.add_argument("--frames", help="approve only: the stills the owner saw, when out/still holds more than one of a shot")
    p.add_argument("--sheet", action="store_true", help="approve only: the owner said yes to the sheet, take the frames from there")
    p.add_argument("--every", type=int, help="sheet only: one frame out of so many; default: 4 a second")
    p.add_argument("--clip", help="sheet only: what the owner sees moving: none, all, film frames such as 24-60,96-130, or impacts: a second around every impact; default: as last time, else impacts")
    p.add_argument("--name", help="shelve only: under which name")
    a = p.parse_args()
    cfg = load_project()
    root = cfg["root"]
    S, total = shots_of(root)
    pick = a.shots.split(",") if a.shots else list(S)
    if set(pick) - set(S):
        sys.exit(f"No shot {', '.join(set(pick) - set(S))}")
    if a.size and a.what not in ("preview", "sheet"):
        sys.exit("--size is for the preview and for the clip beside the sheet; the final film has the size in project.json")
    if a.skim and a.what != "preview":
        sys.exit("--skim is a quick look at the preview, the other commands render everything")
    a.samples = a.samples if a.what == "sheet" else a.samples or None
    if a.frames and a.what != "approve":
        sys.exit("--frames is for approve. Single frames are rendered with run_blender.py render_shots.py -- --shot X --frames 60-66 --mode full --out out/test")

    def note(text):
        log = root / "docs" / "journal.md"
        log.parent.mkdir(exist_ok=True)
        with open(log, "a", encoding="utf-8") as f:
            f.write(f"- {time.strftime('%Y-%m-%d %H:%M')} {text}\n")
    if a.what == "look":
        look(root, cfg, S, pick, total, a.wait)
        return
    if a.what == "shelve":
        shelve(root, a.name, note)
        return
    E = read(root / "out" / "estimate" / "times.json")
    if a.what == "status":
        text = status(root, S, E)
        run = read(root / "out" / "full" / "run.json")
        if text and not run.get("done") and not run.get("failed") and not run_blender.running_blenders() and not pause_left(root):
            text += ". NOTHING IS RENDERING at this moment: if that is still so in a minute, the render was interrupted. Start the same full command again, without --redo"
        result(text or "no final render is under way")
        return
    stop = root / "out" / "pause"
    if a.what == "resume":
        stop.unlink(missing_ok=True)
        result("no pause any more, the film goes on within seconds")
        return
    if a.what == "pause":
        t = time.time()
        write_whole(stop, str(t + 3600))
        while run_blender.running_blenders() and time.time() - t < 900:          # a film or a sheet stops after the frame in work
            time.sleep(1)
        write_whole(stop, str(time.time() + 60 * a.minutes))
        free = not run_blender.running_blenders()
        result(f"{'the card is free' if free else 'another Blender is still running, and it is not this film'}. The film goes on by itself at {clock(time.time() + 60 * a.minutes)}, or with render_film.py resume", ok=free)
        return
    good = root / "out" / "approved"
    at, lost = approved(root, S)
    lost = [q.name for q in lost if a.what != "approve" and (q.stem.rpartition("-")[0] in pick or q.stem.rpartition("-")[0] not in S)]
    if lost:
        lost = f"approved still {', '.join(lost)} in out/approved fits no shot of today's film, so nothing is compared with it. Was the shot renamed, rename the picture too (shot, dash, frame inside the shot). Is that moment gone, approve a new still and delete this one"
        if a.what == "full":
            sys.exit(lost[0].upper() + lost[1:])
        print(f"note: {lost}", flush=True)
    if not a.skim:                              # a skim is itself a way of looking. approve and estimate ask too: by the time of the final render the owner has said yes, and it must not refuse
        gaps = review_gaps(root, pick)
        saved = root / "docs" / "review.md"
        when = lambda q: clock(q.stat().st_mtime)
        gaps += [(n, "Still", "; ".join(f"out/still/{k:04d}.png was rendered at {when(root / 'out' / 'still' / f'{k:04d}.png')}" for k in v) + f", after docs/review.md was saved ({when(saved)}). Look at it, correct the row of shot {n}, save the file") for n, v in review_late(root, S, pick).items() if n not in {q[0] for q in gaps}]
        if (why := brand_gap(root)):
            gaps.insert(0, (", ".join(pick), "Brand", why))
        if (why := finish_gap(root)):
            gaps.insert(0, (", ".join(pick), "Finish", why))
        text = "\n".join(f"  shot {n}, {t}: {why}" for n, t, why in gaps[:16])
        if a.no_review and a.what != "estimate":
            note(f"{a.what} without a review, shots {', '.join(pick)}. Reason: {a.no_review}")
        elif gaps and a.what == "estimate":
            print(f"note: the final render will refuse as long as these are open:\n{text}", flush=True)
        elif gaps:
            sys.exit(f"Not reviewed yet:\n{text}\nRun review_pack.py stills, look at the pictures (better: a fresh reviewer does), write what was seen into docs/review.md, then run this again.")
    if a.what in ("estimate", "full") and (bare := [n for n in pick if not any(S[n][0] <= f <= S[n][1] for f in at)]):
        print(f"note: shot {', '.join(bare)} has no still in out/approved, so nothing checks that the film shows what the owner saw. After their OK: render_film.py approve", flush=True)
    if a.what == "approve":
        if not (a.approved or "").strip():
            sys.exit("Write down what the owner said: --approved \"...\"")
        have = {n: [root / "out" / "still" / f"{f:04d}.png" for f in v] for n, v in stills(root, S)[0].items() if n in pick}
        if a.sheet:
            d = root / "out" / "sheet"
            F = read(d / "sheet.json").get("frames", ())
            seen, F = set(parse_frames(a.frames)) if a.frames else None, [f for f in F if png_complete(d / f"{f:04d}.png")]
            have = {n: [d / f"{f:04d}.png" for f in F if S[n][0] <= f <= S[n][1] and (seen is None or f in seen)] for n in pick}
            if seen is None:
                have = {n: sorted(v, key=lambda q: abs(int(q.stem) - sum(S[n]) / 2))[:1] for n, v in have.items()}
            thin = {n: q for n in pick if have[n] and (q := read(d / f"used-{n}.json").get("samples")) and q != (a.samples or (told(root, "SAMPLES", {}) or {}).get(n, 20))}
            if thin:
                sys.exit(f"The sheet does not have the quality of the final film: {', '.join(f'shot {n} was rendered with {q} samples' for n, q in thin.items())}. A number to keep goes into SAMPLES in shots.py, then the film gets it too; otherwise render_film.py sheet --samples 0 gives every shot the number of the film")
            for n in [n for n in pick if have[n] and stale(root, d / f"used-{n}.json") != []]:
                print(f"shot {n}: something changed since the sheet was rendered, comparing", flush=True)
                why = same_still(root, n, d, 1.0, [f for f in F if S[n][0] <= f <= S[n][1]], a.wait)
                if why is None:
                    sys.exit(f"Shot {n} could not be compared with the sheet, see the newest file in out/logs; nothing was approved")
                if why is not True:
                    sys.exit(f"Shot {n} no longer looks like the sheet ({why}), so the owner has not seen what the film would show now. Run render_film.py sheet again and show it; nothing was approved")
        if a.frames:
            seen = set(parse_frames(a.frames))
            have = {n: [q for q in v if int(q.stem) in seen] for n, v in have.items()}
            none = seen - {int(q.stem) for v in have.values() for q in v}
            if none:
                place = "out/sheet" if a.sheet else "out/still that shows today's moment"
                sys.exit(f"No still of frame {', '.join(map(str, sorted(none)))} in {place}" + (f" for shot {a.shots}" if a.shots else "") + ", nothing was approved")
        elif any(len(v) > 1 for v in have.values()):
            sys.exit("More than one still of the same shot is in out/still: " + "; ".join(f"{n}: {', '.join(str(int(q.stem)) for q in v)}" for n, v in have.items() if len(v) > 1) + ". Say which ones the owner saw: --frames 24,72")
        F = [q for v in have.values() for q in v]
        if not F:
            sys.exit(f"No stills in out/{'sheet' if a.sheet else 'still'} for these shots" + (" and frames" if a.frames else ""))
        good.mkdir(exist_ok=True)
        for n, v in have.items():
            if v:                       # an approval replaces the one before, also one whose moment the shot no longer has
                for q in [q for f, q in at.items() if S[n][0] <= f <= S[n][1]] + [q for q in good.glob("*.png") if q.stem.rpartition("-")[0] == n]:
                    q.unlink(missing_ok=True)
            for q in v:
                shutil.copy(q, good / f"{n}-{int(q.stem) - S[n][0]:04d}.png")
        note(f"stills approved, frames {', '.join(str(int(q.stem)) for q in F)}. Approval: \"{a.approved.strip()}\"")
        result(f"{len(F)} approved stills kept in out/approved; estimate and full compare their own frames with them")
        return
    if a.what == "full" and not (a.approved or "").strip():
        sys.exit("The final render needs --approved \"the owner's OK, word for word\". Without one, send the sheet and the clip (or a preview) and wait.")
    if a.what == "full":
        shape = {n: [S[n][1] - S[n][0], *cfg["size"], a.samples] for n in pick}
        none = [n for n in pick if E.get("shots", {}).get(n, {}).get("shape") != shape[n]]
        if none:
            sys.exit(f"Shot {', '.join(none)} was never timed at this length, size and --samples. Run render_film.py estimate{' --shots ' + ','.join(none) if len(none) < len(S) else ''}{f' --samples {a.samples}' if a.samples else ''} and tell the owner the time it gives: they say yes to that too.")
        late = [n for n in pick if stale(root, root / "out" / "estimate" / f"used-{n}.json")]
        if late:
            print(f"note: shot {', '.join(late)} changed since it was timed; if it became heavier, run estimate for it again", flush=True)
        note(f"final render, shots {', '.join(pick)}. Approval: \"{a.approved.strip()}\"")
    if a.what == "sheet":
        sheet(root, cfg, S, pick, total, a)
        return
    mode = "preview" if a.what == "preview" else "full"
    # timing frames live in their own folder, so they never mix into the film after a shot is edited
    out = root / "out" / ("estimate" if a.what == "estimate" else mode)
    t0, bad, est, run = time.time(), [lost] if lost and a.what == "estimate" else [], 0.0, out / "run.json"
    made, now, old = ledger(cfg, mode, S) if a.what != "estimate" else ({}, {}, [])
    last = next((v[7] for v in made.values() if len(v) > 7), .5)
    scale = (a.size / min(cfg["size"]) if a.size else last) if mode == "preview" else 1.0
    again = [n for n in S if made.get(n) == ["redo"]]           # a --redo that was interrupted before it came to these shots
    if a.redo and a.what != "estimate":
        out.mkdir(parents=True, exist_ok=True)
        again = [n for n in S if n in pick or n in again]
        write_whole(out / "made.json", json.dumps({**made, **{n: ["redo"] for n in pick}}))
        print(f"shot {', '.join(pick)} from zero, one after another. If this is interrupted, run the same command again without --redo", flush=True)
    if a.what != "estimate":
        old += [n for n in pick if n not in old and n in made and n not in again and (made[n][6] != a.samples or abs((made[n] + [last])[7] - scale) > 1e-6)]
    made |= {n: ["redo"] for n in again}
    if a.what == "full":
        for n in again:
            for k in range(S[n][0], S[n][1] + 1) if n in pick else ():         # they are rendered anyway; status must not count them as done
                (out / f"{k:04d}.png").unlink(missing_ok=True)
        q = read(run)
        if not q or q.get("done") or a.redo or q["shots"] != pick:
            sec = (to_go(root, S, pick, out, E["shots"])[0] + to_compare(root, S, [n for n in pick if n not in again], out, E["shots"]) + E["finish"]) * RESERVE
            out.mkdir(parents=True, exist_ok=True)
            write_whole(run, json.dumps(dict(shots=pick, begun=t0, promised=t0 + sec)))
        else:
            q.pop("failed", None)
            write_whole(run, json.dumps(q | dict(again=q.get("again", 0) + 1)))
            print(f"started again: {status(root, S, E)}", flush=True)
        print(f"promised: the finished film at {clock(read(run)['promised'])}. python render_film.py status tells how it goes", flush=True)
    for n in pick:
        x, y = S[n]
        want = range(x, y + 1, 8 if a.skim else 1)
        if a.what != "estimate":
            if n in old and n not in again:
                continue
            if n in again:              # its record says "redo" until the last old frame is gone
                for f in range(x, y + 1):
                    (out / f"{f:04d}.png").unlink(missing_ok=True)
                (out / f"used-{n}.json").unlink(missing_ok=True)
            out.mkdir(parents=True, exist_ok=True)
            write_whole(out / "made.json.bak", json.dumps(made))
            made[n] = [*now[n], a.samples, scale]
            write_whole(out / "made.json", json.dumps(made))
        blessed = [f for f in at if x <= f <= y]
        args = ["--shot", n, "--mode", mode, "--out", f"out/{out.name}", "--scale", f"{scale:.6f}"]
        if a.samples:
            args += ["--samples", str(a.samples)]
        if a.what == "estimate":
            for f in range(x, y + 1):
                (out / f"{f:04d}.png").unlink(missing_ok=True)
            args += ["--timing", str(a.warm if n == pick[0] else a.warm / 3), "--again"] + (["--frames", ",".join(map(str, blessed))] if blessed else [])
        elif a.skim:
            args += ["--frames", f"{x}-{y}:8"]
        if a.what != "estimate" and n not in again:
            done = [f for f in range(x, y + 1) if png_complete(out / f"{f:04d}.png")]
            if probe := probes(root, S, n, out):
                new = stale(root, out / f"used-{n}.json")
                print(f"shot {n}: {', '.join(new[:4]) + ' changed since it was rendered' if new else 'rendered without a record of its files'}; comparing a few frames", flush=True)
                same = still_true(root, n, out, probe, ["--mode", mode, "--scale", f"{scale:.6f}"] + (["--samples", str(a.samples)] if a.samples else []), a.wait)
                if same is None or same:
                    bad.append(f"shot {n}: the frames for the comparison could not be rendered, see the log" if same is None else f"shot {n} no longer looks like its finished frames ({'; '.join(same[:4])}{' ...' if len(same) > 4 else ''}): render_film.py {a.what} --shots {n} --redo")
                    print("  " + bad[-1], flush=True)
                    continue
                print(f"  the picture is the same on the {len(probe)} frames compared, {len(done)} frames kept. A change that shows only between them is not seen: a shot you edited on purpose needs --redo", flush=True)
        if a.what == "estimate":                    # waiting for another Blender is not part of the time a shot needs
            run_blender.worker_stop(root)
            run_blender.wait_for_others(a.wait)
        t = time.time()
        ok, log = shoot(root, args, a.wait, a.what != "estimate")
        if mode == "full" and ok:
            off = [(f, compare(at[f], out / f"{f:04d}.png")) for f in blessed if png_complete(out / f"{f:04d}.png")]
            for f, q in off:
                if unseen(q):
                    print(f"note: shot {n}, frame {f}: {q[3][0]} spots of 8 pixels differ from the approved still by at most {q[3][1]:.0f} of 255, inside {','.join(map(str, q[2]))}. Nobody sees that, it goes on", flush=True)
            off = [f"frame {f}: {q[1]:.1%} of the picture" + (f" inside {','.join(map(str, q[2]))}, by up to {q[3][1]:.0f} of 255" if q[2] else "") for f, q in off if not q[0] and not unseen(q)]
            if off:
                print(f"shot {n}: NOT what the owner approved: {'; '.join(off)}. Compare out/approved with out/{out.name}", flush=True)
                if a.what == "full":
                    write_whole(run, json.dumps(read(run) | dict(failed=f"shot {n} is not what the owner approved")))
                    sys.exit("Stopped. Either put the change back, or show the owner the new still and run render_film.py approve")
                bad.append(f"shot {n} differs from the approved still. Did the owner ask for that change? Then the time below holds, and approving the new picture replaces the old one")
        if a.what == "estimate":
            q = re.search(r"^TIMING (.*)", log, re.M)
            if not ok or not q:
                sys.exit(f"Shot {n} failed, see the log above")
            q = json.loads(q[1])
            each = {int(k) - x: v for k, v in q["frames"].items()}
            busy = sum(float(v) for v in re.findall(r"^frame \d+ ([\d.]+) s", log, re.M))
            E.setdefault("shots", {})[n] = dict(shape=[y - x, *cfg["size"], a.samples], frames=each, start=max(time.time() - t - busy, 0) + q["load"])
            s = to_go(root, S, [n], out / "none", E["shots"])[0]
            est += s
            print(f"shot {n}: {min(each.values()):.1f} to {max(each.values()):.1f} s per frame, {y - x + 1} frames, about {s / 60:.1f} min" + (f"; the card became {q['heat'] - 1:.0%} slower while it got hot" if q["heat"] > 1.1 else ""), flush=True)
            continue
        miss = [f for f in want if not png_complete(out / f"{f:04d}.png")]
        bad += miss
        if not ok and not miss:
            bad.append(n)
        print(f"shot {n}: {time.time() - t:.0f} s, {len(miss)} frames missing{'' if ok else ', script reported failure'}", flush=True)
        if a.what == "full":
            print(f"  {status(root, S, E)}", flush=True)
        new, left = None if a.skim else stale(root, out / f"used-{n}.json"), pick[pick.index(n) + 1:]
        if new and left:
            bad.append(f"stopped before shot {', '.join(left)}, because {', '.join(new[:3])} changed while shot {n} rendered")
            print("  " + bad[-1], flush=True)
            break
    if a.what == "estimate":
        f, post = sorted(out.glob("[0-9]*.png"))[-1], load_post(root)
        t = time.time()
        for _ in range(3):
            q = imread(f, -1)
            q = q[..., 2::-1].astype(np.float32) / np.iinfo(q.dtype).max
            if post:
                post(q, int(f.stem), total)
        E["finish"] = total * ((time.time() - t) / 3 + ENCODE * cfg["size"][0] * cfg["size"][1] / 1e6) + 20
        write_whole(out / "times.json", json.dumps(E, indent=0))
        rest = [n for n in S if n not in pick]                     # the owner waits for the whole film, not for the shots timed just now
        known = [n for n in rest if E["shots"].get(n, {}).get("shape") == [S[n][1] - S[n][0], *cfg["size"], a.samples]]
        past = ledger(cfg, "full", S)[2]                           # frames that show another moment by now count as missing
        more, k = map(sum, zip(*(to_go(root, S, [n], root / "out" / ("none" if n in past else "full"), E["shots"]) for n in known), (0, 0)))
        checks = to_compare(root, S, [n for n in known if n not in past], root / "out" / "full", E["shots"])
        est += more + checks
        if k:
            print(f"shot {', '.join(known)}, timed earlier: {k} frames still to render, about {more / 60:.1f} min", flush=True)
        if checks:
            print(f"the finished shots are compared again because something changed since: about {checks / 60:.1f} min", flush=True)
        if len(known) < len(rest):
            bad.append(f"shot {', '.join(n for n in rest if n not in known)} was never timed as it is now and is NOT in this time")
        sec = (est + E["finish"]) * RESERVE
        result((f"{'; '.join(bad)}. " if bad else "") + f"timed {len(pick)} shots: rendering {max(est / 60, .1):.1f} min, joining and checking {E['finish'] / 60:.1f} min, with a fifth added {sec / 60:.1f} min. Started now the finished film is ready at {clock(time.time() + sec)}: tell the owner that time, not the bare rendering. Open a few frames in out/estimate at full size.", ok=not bad)
        return
    old = [n for n in S if n in old and not (n in again and n in pick)]
    if old:
        bad.append(f"shot {', '.join(old)}: the frames on disk were rendered with another frame range, size, look or --samples. Run again with --shots {','.join(old)} --redo, or with the same --size and --samples as before")
    for n in pick:                              # somebody may have edited the project while it rendered
        new = None if n in old or a.skim else stale(root, out / f"used-{n}.json")
        if new and not any(str(q).startswith((f"shot {n} ", f"shot {n}:")) for q in bad):
            bad.append(f"shot {n}: {', '.join(new[:3])} changed while it rendered. Run the same command again{' without --redo' if a.redo else ''}: it compares, and keeps what is still right")
    have = sum(png_complete(out / f"{f:04d}.png") for n, (x, y) in S.items() if n not in old for f in range(x, y + 1))
    if a.what == "full" and not bad:
        q = read(run)
        write_whole(run, json.dumps(q | dict(done=time.time())))
        left = E["finish"] / 60
        note(f"final render of shots {', '.join(pick)} done after {(time.time() - q['begun']) / 60:.0f} min{', begun again ' + str(q['again']) + ' times, so the time in between is in it' if q.get('again') else ''}; promised were {(q['promised'] - q['begun']) / 60:.0f} min including about {left:.0f} for joining and checking")
    elif a.what == "full":
        why, gone = [q for q in bad if isinstance(q, str) and q not in S], [q for q in bad if isinstance(q, int) or q in S]
        if gone:
            why.append(f"{len(gone)} frames could not be rendered, the first is {gone[0]}. Read the newest file in out/logs, then start the same full command again, without --redo" if isinstance(gone[0], int) else f"shot {gone[0]} ended with an error, read the newest file in out/logs")
        write_whole(run, json.dumps(read(run) | dict(failed="; ".join(why[:3]))))
    result(f"{mode}: {have}/{total} frames of the film done, ran {(time.time() - t0) / 60:.1f} min" + (f"; FAILED or MISSING: {bad[:20]}" if bad else ""), ok=not bad)


if __name__ == "__main__":
    main()
