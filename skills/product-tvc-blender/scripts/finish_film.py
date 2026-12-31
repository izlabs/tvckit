# SPDX-License-Identifier: GPL-3.0-or-later
"""Finishing, music and export.
python finish_film.py still                                    applies finish.py to the images in out/still, writes out/still-graded
python finish_film.py sheet [--slow 4]                         what the owner decides on, after render_film.py sheet: out/<name>-sheet.jpg, every picture graded, with its second and
                                                               the name of its shot, and out/<name>-clip.mp4, the moments in which things touch, with their sound
python finish_film.py preview|full [--music out/music.wav] [--limit-mb 20] [--name film-name]

The project's finish.py (optional):
    from finish_kit import *
    def post(a, f, total):            # a: frame f, float RGB 0-1; return the finished frame
        a = grain(vignette(glow(a)), f)
        return line(a, f, "Product name", "segoeui.ttf", 72, .5, .6, first=300, last=total - 1, final=True)

sheet: NAMES = {"A": "from above"} in shots.py gives the shots names on it. --slow 4 adds out/<name>-clip-slow.mp4, four times slower and silent.
preview: one file, out/<name>-preview.mp4.  full: a sharp out/<name>-master.mp4 and out/<name>-send.mp4 under --limit-mb.
Video is tagged BT.709; the sound is brought to -14 LUFS with peaks under -1 dBTP and checked on the finished AAC (out/master.wav). The cut it replaces moves to out/versions and is compared
with the new one, frame by frame: a repaired shot should be the only thing that changed. Ends by checking the files with check_film.py."""
import argparse
import json
import re
import subprocess
import sys
import time
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2  # noqa: E402
import numpy as np  # noqa: E402
from check_film import check  # noqa: E402
from motion_kit import load_marks  # noqa: E402
from render_film import ledger, read, shots_of, told  # noqa: E402
from tvc_common import fresh, imread, imwrite, load_post, load_project, png_complete, result, sha, stale, stills  # noqa: E402

# since ffmpeg 7 color tags come from the frames in the filter graph: without setparams the file loses them, even with -color_trc
TAG = "setparams=range=tv:colorspace=bt709:color_primaries=bt709:color_trc=bt709"
COLOR = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-color_range", "tv"]


def level(f):
    """(LUFS, true peak) of a sound file"""
    t = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(f), "-map", "0:a", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
    t = t[t.rindex("Summary"):]
    return [float(re.search(k + r":\s+(-?[\d.]+|-inf)", t).group(1)) for k in ("I", "Peak")]


def master_audio(wav, out, target=-14.0):
    """one fixed gain, and a limiter that catches only the peaks (loudnorm pumps quiet music up and down). Measured on the AAC the film will carry,
    since limiting and encoding both move loudness and peaks; repeated until it is right"""
    gain, top, tmp = target - level(wav)[0], .82, out.with_suffix(".m4a")
    for k in range(14):
        flt = f"volume={gain:.3f}dB,aresample=192000,alimiter=limit={top:.4f}:attack=5:release=75:level=false:latency=1,aresample=48000"
        if subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-af", flt, "-c:a", "pcm_s24le", str(out)]).returncode or subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out), "-c:a", "aac", "-b:a", "256k", str(tmp)]).returncode:
            sys.exit("ffmpeg failed while finishing the sound")
        i, pk = level(tmp)
        if pk <= -1 and (abs(i - target) <= .1 or k > 7):
            break
        gain += target - i if k < 7 else 0          # both do not always go together: then the peaks count, and it stays a little quieter
        top *= 10 ** (min(-1.1 - pk, 0) / 20)
    tmp.unlink()
    return i, pk


def same_colors(film, kept, w, h):
    """do the exported frames have the colors and the places they were given? kept: {frame: small RGB picture}"""
    if not kept:
        return []
    F = sorted({q for f in kept for q in (f - 1, f, f + 1) if q >= 0})
    pick = "+".join(f"eq(n\\,{f})" for f in F)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(film), "-vf", f"select='{pick}',scale={w}:{h}:flags=area+accurate_rnd+full_chroma_int:in_color_matrix=bt709:in_range=tv:out_range=pc,format=rgb24", "-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True).stdout
    X = np.frombuffer(raw, np.uint8)
    if not len(X):
        return ["the colors of the file were NOT compared, ffmpeg gave no frames: is it older than 5.1?"]
    X = X[:len(X) // (w * h * 3) * (w * h * 3)].reshape(-1, h, w, 3).astype(np.float32)
    got, out = dict(zip(F, X)), []
    for f, k in kept.items():
        if f not in got:
            continue
        d = (got[f] - k).mean((0, 1))
        if np.abs(d).max() > 2:
            out.append(f"frame {f} of the file is off in color by {', '.join(f'{v:+.1f}' for v in d)} levels (red, green, blue): color matrix or range")
        e = {q: np.abs(got[q] - k).mean() for q in (f - 1, f, f + 1) if q in got}
        q = min(e, key=e.get)
        if q != f and e[q] < .5 * e[f]:
            out.append(f"frame {f} of the file shows frame {q}: a frame was lost or doubled")
    return out[:3]


def tiny(path):
    """the whole film at 240 px, grey"""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", "scale=240:240:flags=area,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, 240, 240).astype(np.float32)


def put_away(f):
    """keep the cut that is about to be replaced; the last six of each kind stay"""
    if not f.exists():
        return None
    d = f.parent / "versions"
    d.mkdir(exist_ok=True)
    q = d / f"{f.stem}-{time.strftime('%m%d-%H%M%S', time.localtime(f.stat().st_mtime))}{f.suffix}"
    if q.exists():
        q.unlink()
    f.rename(q)
    for x in sorted(d.glob(f"{f.stem}-????-??????{f.suffix}"), key=lambda x: x.stat().st_mtime)[:-6]:          # by date: the names carry no year
        x.unlink()
    return q


def spans(frames):
    out = []
    for f in frames:
        if out and f - out[-1][1] <= 2:
            out[-1][1] = f
        else:
            out.append([f, f])
    return ", ".join(f"{a}-{b}" if b > a else str(a) for a, b in out)


def changed(old, new):
    """frames that differ visibly from the previous cut: grain and compression alone stay under one step on average"""
    A, B = tiny(old), tiny(new)
    n = min(len(A), len(B))
    d = np.array([cv2.GaussianBlur(np.abs(cv2.GaussianBlur(a, (0, 0), 2) - cv2.GaussianBlur(b, (0, 0), 2)), (0, 0), 4).max() for a, b in zip(A[:n], B[:n])])
    return [int(f) for f in np.flatnonzero(d > 3)], abs(len(A) - len(B))


def sound_notes(root, wav, S, total, fps):
    """was the music made for these very impacts, and for a film of this length?"""
    f, out = wav.with_suffix(".json"), []
    long, film = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(wav)], capture_output=True, text=True).stdout), total / fps
    if abs(long - film) > .1:
        out.append(f"the music is {long:.2f} s long, the film {film:.2f} s: it {'stops early' if long < film else 'is cut off at the end'}. Set Mix(seconds=...) and move the sounds to the new cuts")
    if not f.exists():
        return out
    d = json.loads(f.read_text(encoding="utf-8"))
    if d["marks"] != sha(root / "marks.json"):
        out.append("marks.json changed after the music was made: run music.py again")
    dumb = [f"{k['kind']} {k['frame']}" for k in load_marks() if k["frame"] < total and all(abs(k["frame"] / fps - t) > 1.6 / fps for t in d["times"])]
    if dumb:
        out.append(f"no sound falls on these impacts: {', '.join(dumb[:10])}. Fine if the silence is meant")
    return out


def film_name(root, name=None):
    """the --name, or the project folder in plain letters"""
    plain = "".join(c for c in unicodedata.normalize("NFD", root.name.lower().replace("đ", "d")) if not unicodedata.combining(c))
    if name and re.search(r'[\\/:*?"<>|]', name):
        sys.exit("--name is a plain name, such as shoe-film")
    return name or re.sub(r"[^a-z0-9]+", "-", plain).strip("-") or "film"


def at_second(f, fps):
    return f"{int(f / fps // 60)}:{f / fps % 60:05.2f}"


def plain_font(size, bold=False):
    """any clean font of this computer, for the captions of the sheet; nothing of it gets into the film"""
    from finish_kit import font_path
    from PIL import ImageFont
    for n in (("segoeuib.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf") if bold else ()) + ("segoeui.ttf", "Arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(font_path(n), size)
        except SystemExit:
            pass
    return ImageFont.load_default(size)


def draw_sheet(out, frames, S, names, read_, fps, title):
    """all frames on one dark sheet: the second under each, a bar and the name where a shot begins"""
    from PIL import Image, ImageDraw
    h, w = read_(frames[0]).shape[:2]
    n = len(frames)
    cols = min(range(1, n + 1), key=lambda c: abs(np.log(c * 1.03 / (-(-n // c) * (h / w + .16)))) + (-n % c) / n)          # nearly square, and no half-empty last row
    tw = min(round(4400 / cols), w)
    th, pad, lab, head = round(tw * h / w), max(tw // 30, 6), max(tw // 8, 26), max(tw // 5, 44)
    im = Image.new("RGB", (cols * (tw + pad) + pad, head + -(-len(frames) // cols) * (th + lab + pad)), (18, 18, 20))
    d, last, big, thin = ImageDraw.Draw(im), None, plain_font(round(lab * .62), True), plain_font(round(lab * .46))
    d.text((pad, round(head * .2)), title, font=plain_font(round(head * .45), True), fill=(235, 235, 235))
    for i, f in enumerate(frames):
        x, y = pad + i % cols * (tw + pad), head + i // cols * (th + lab + pad)
        im.paste(Image.fromarray(cv2.resize(read_(f), (tw, th), interpolation=cv2.INTER_AREA)), (x, y))
        d.text((x, y + th + lab * .08), at_second(f, fps), font=big, fill=(255, 205, 60))
        shot = next(k for k, (a, b) in S.items() if a <= f <= b)
        if shot != last:
            from_, say = x + d.textlength(at_second(f, fps) + " ", font=big), f"{shot}  {names.get(shot, '')}".rstrip()
            room, whole = x + (tw + pad if (i + 1) % cols and i + 1 < n else tw) - from_, say
            while len(say) > 1 and d.textlength(say, font=thin) > room - lab * .2:          # the next picture has a second of its own under it
                say = say[:-2].rstrip() + "…"
            if say != whole:
                print(f'note: "{whole}" is too long for one picture, on the sheet it reads "{say}". Shorten it in NAMES (shots.py)')
            d.text((from_, y + th + lab * .2), say, font=thin, fill=(205, 205, 210))
            d.rectangle((x - pad * .7, y, x - pad * .35, y + th + lab * .8), fill=(255, 205, 60))
            last = shot
    im.save(out, quality=90, optimize=True)
    return im.size


def draw_clip(out, spans_, read_, fps, wav=None, slow=1):
    """the stretches one after another at their own speed with the sound of just these seconds; slow: so many times slower, silent"""
    h, w = read_(spans_[0][0]).shape[:2]
    pick, many = f"[0:v]scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd,format=yuv420p,{TAG}[v]", len(spans_)
    if wav:
        cut = "".join(f"[s{i}]atrim={a / fps:.5f}:{(b + 1) / fps:.5f},asetpts=PTS-STARTPTS,afade=t=in:d=0.04,afade=t=out:st={max((b + 1 - a) / fps - .3, 0):.5f}:d=0.3[a{i}];" for i, (a, b) in enumerate(spans_))
        pick += f";[1:a]asplit={many}{''.join(f'[s{i}]' for i in range(many))};{cut}{''.join(f'[a{i}]' for i in range(many))}concat=n={many}:v=0:a=1[a]"
    part = out.with_suffix(".part.mp4")
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", f"{fps / slow:.5f}", "-i", "-", *(["-i", str(wav)] if wav else []), "-filter_complex", pick, "-map", "[v]",
                           *(["-map", "[a]", "-c:a", "aac", "-b:a", "192k"] if wav else []), "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", *COLOR, "-movflags", "+faststart", str(part)], stdin=subprocess.PIPE)
    font = plain_font(round(min(h, w) * .034), True) if many > 1 else None
    for a, b in spans_:
        for f in range(a, b + 1):
            x = read_(f)
            if x.shape[:2] != (h, w):
                ff.kill()
                ff.wait()
                part.unlink(missing_ok=True)
                sys.exit(f"out/clip: frame {f} has another size than frame {spans_[0][0]}. Run render_film.py sheet with one --size for all shots")
            if font:                    # several stretches in a row: the viewer must know where in the film each one is
                from PIL import Image, ImageDraw
                x = Image.fromarray(x)
                ImageDraw.Draw(x).text((w * .03, h * .02), at_second(f, fps), font=font, fill=(255, 205, 60), stroke_width=2, stroke_fill=(0, 0, 0))
                x = np.asarray(x)
            ff.stdin.write(x.tobytes())
    ff.stdin.close()
    if ff.wait():
        part.unlink(missing_ok=True)
        sys.exit("ffmpeg failed while making the clip")
    part.replace(out)
    return w, h


def owner_sheet(root, cfg, S, total, post, a):
    """the sheet and the clip the owner decides on"""
    d, fps, bad = read(root / "out" / "sheet" / "sheet.json"), cfg["fps"], []
    if not d:
        sys.exit("No sheet has been rendered yet: render_film.py sheet")
    if d["total"] != total or max(d["frames"]) >= total:
        sys.exit("The film has another length by now: run render_film.py sheet again")
    want = {"sheet": d["frames"], "clip": [f for x, y in d["clip"] for f in range(x, y + 1)]}
    for k, F in want.items():
        miss = [f for f in F if not png_complete(root / "out" / k / f"{f:04d}.png")]
        if miss:
            sys.exit(f"{len(miss)} frames missing in out/{k}: {miss[:12]}. Run render_film.py sheet again, it goes on where it stopped")
        old = {n: stale(root, root / "out" / k / f"used-{n}.json") for n, (x, y) in S.items() if any(x <= f <= y for f in F)}
        old = {n: q for n, q in old.items() if q != []}
        if old:
            bad.append(f"out/{k}: shot {', '.join(old)} was rendered before {', '.join(sorted({v for q in old.values() for v in q or ['an unknown state']})[:4])} changed. If the change reaches these shots, run render_film.py sheet again")

    def graded(k):
        def one(f):
            x = imread(root / "out" / k / f"{f:04d}.png", cv2.IMREAD_UNCHANGED)
            x = x[..., 2::-1].astype(np.float32) / np.iinfo(x.dtype).max
            return (np.clip(post(x, f, total) if post else x, 0, 1) * 255 + .5).astype(np.uint8)
        return one
    more = {n: (q, k) for n, (x, y) in S.items() if (q := read(root / "out" / "sheet" / f"used-{n}.json").get("samples")) and q != (k := (told(root, "SAMPLES", {}) or {}).get(n, 20))}
    if more:
        bad.append("the sheet does not have the quality of the final film: " + ", ".join(f"shot {n} has {q} samples, the final render uses {k}" for n, (q, k) in more.items()) + ". A number to keep goes into SAMPLES in shots.py, otherwise render_film.py sheet --samples 0")
    f = root / "docs" / "review.md"
    if f.exists() and max((root / "out" / "sheet" / f"{q:04d}.png").stat().st_mtime for q in d["frames"]) > f.stat().st_mtime:
        bad.append("docs/review.md is older than these pictures: look at the sheet and the clip yourself and correct its rows before the owner gets them")
    name, W, H = film_name(root, a.name), *cfg["size"]
    out, new = root / "out" / f"{name}-sheet.jpg", []
    size = draw_sheet(out.with_suffix(".new.jpg"), d["frames"], S, told(root, "NAMES", {}) or {}, graded("sheet"), fps, f"{cfg.get('name', name)}   ·   {total / fps:g} s   ·   {W} x {H}")
    made = [f"{out.name} with {len(d['frames'])} pictures, {size[0]}x{size[1]}, {out.with_suffix('.new.jpg').stat().st_size / 1e6:.1f} MB"]
    if d["clip"]:
        wav = root / a.music
        if a.silent or not wav.exists():
            bad += [] if a.silent else [f"the clip is silent, there is no music at {a.music} yet. The owner should hear the impacts"]
            wav = None
        else:
            bad += sound_notes(root, wav, S, total, fps)
            master_audio(wav, root / "out" / "master.wav")
            wav = root / "out" / "master.wav"
        for slow in (1, a.slow) if a.slow > 1 else (1,):
            q = root / "out" / f"{name}-clip{'-slow' if slow > 1 else ''}.mp4"
            w, h = draw_clip(q.with_suffix(".new.mp4"), d["clip"], graded("clip"), fps, wav if slow == 1 else None, slow)
            new.append(q)
            made.append(f"{q.name}, {len(want['clip'])} frames, {w}x{h}, {q.with_suffix('.new.mp4').stat().st_size / 1e6:.1f} MB")
    for k in ("sheet.jpg", "clip.mp4", "clip-slow.mp4"):             # only now, so that a run that is cut short leaves the old ones; an old clip beside a new sheet would be sent with it
        put_away(root / "out" / f"{name}-{k}")
    for q in (out, *new):
        q.with_suffix(".new" + q.suffix).replace(q)
    for b in bad + list(getattr(sys.modules.get("finish_kit"), "NOTES", {}).values()):
        print("  CHECK:", b)
    result(f"{'; '.join(made)}. Send them at full size, with what the film tells in three sentences, what was taken from the brand, what is a guess, and the time render_film.py estimate gave")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("still", "sheet", "preview", "full"))
    p.add_argument("--music", default="out/music.wav")
    p.add_argument("--silent", action="store_true", help="the film has no sound on purpose")
    p.add_argument("--limit-mb", type=float, default=20)
    p.add_argument("--name")
    p.add_argument("--slow", type=float, default=1, help="sheet only: a second clip, so many times slower")
    a = p.parse_args()
    cfg = load_project()
    root = cfg["root"]
    S, total = shots_of(root)
    post = load_post(root)
    if a.what == "still":
        have, lost = stills(root, S)
        now = fresh(root, have)
        for f in (f for n in have for f in have[n] if f not in now[n]):
            (root / "out" / "still-graded" / f"{f:04d}.png").unlink(missing_ok=True)
        have = now
        shots = [root / "out" / "still" / f"{f:04d}.png" for v in have.values() for f in v]
        for f in lost:
            (root / "out" / "still-graded" / f"{f:04d}.png").unlink(missing_ok=True)
            print(f"note: still {f} left out: rendered before the shots got other numbers, it shows another moment now")
        if not post or not shots:
            sys.exit("Needs the project's finish.py and at least one image in out/still, rendered by render_shots.py")
        for q in shots:
            x = imread(q, cv2.IMREAD_UNCHANGED)
            x = post(x[..., 2::-1].astype(np.float32) / np.iinfo(x.dtype).max, int(q.stem), total)
            imwrite(root / "out" / "still-graded" / q.name, (np.clip(x, 0, 1)[..., ::-1] * 255 + .5).astype(np.uint8))
        for b in getattr(sys.modules.get("finish_kit"), "NOTES", {}).values():
            print("  CHECK:", b)
        result(f"graded {len(shots)} stills into out/still-graded")
        return
    if a.what == "sheet":
        owner_sheet(root, cfg, S, total, post, a)
        return
    src = root / "out" / a.what
    miss = [f for f in range(total) if not png_complete(src / f"{f:04d}.png")]
    if miss:
        sys.exit(f"{len(miss)} frames missing in {src}: {miss[:12]}. Run render_film.py {a.what} first.")
    old = ledger(cfg, a.what, S)[2]
    if old:
        sys.exit(f"Shot {', '.join(old)}: the frames in {src} were rendered with another frame range, size or look. Run render_film.py {a.what} --shots {','.join(old)} --redo first.")
    new = {n: stale(root, src / f"used-{n}.json") for n in S}
    new = {n: q for n, q in new.items() if q is None or q}
    if new:
        sys.exit("These shots were rendered from files that have changed since: " + "; ".join(f"{n} ({', '.join(q[:3]) if q else 'no record'})" for n, q in new.items()) + f". Run render_film.py {a.what}: it compares every 8th frame and those around the impacts, and keeps every shot that still looks the same. A shot you changed on purpose: add --shots X --redo.")
    wav = root / a.music
    if not a.silent and not wav.exists():
        sys.exit(f"No music at {a.music}. Write music.py with music_kit and run it, or add --silent if that is intended.")
    name = film_name(root, a.name)
    out = root / "out" / f"{name}-{'preview' if a.what == 'preview' else 'master'}.mp4"
    part = out.with_suffix(".part.mp4")         # the old film stays in place until the new one is complete
    h, w = imread(src / "0000.png").shape[:2]
    if not a.silent:
        i, pk = master_audio(wav, root / "out" / "master.wav")
        if abs(i + 14) > .3:
            print(f"  CHECK: the sound ends at {i:.1f} LUFS instead of -14: its peaks are too high for its body, see music.py's own notes")
        wav_in = root / "out" / "master.wav"
    snd = [] if a.silent else ["-i", str(wav_in)]
    aud = ["-an"] if a.silent else ["-c:a", "aac", "-b:a", "256k"]
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb48le", "-s", f"{w}x{h}", "-r", str(cfg["fps"]), "-i", "-", *snd, "-map", "0:v", *([] if a.silent else ["-map", "1:a"]),
           "-vf", "scale=out_color_matrix=bt709:out_range=tv:flags=accurate_rnd,format=yuv420p," + TAG, "-c:v", "libx264", "-preset", "slow", "-crf", "20" if a.what == "preview" else "13", "-g", str(2 * cfg["fps"]), "-pix_fmt", "yuv420p", *COLOR, *aud,
           "-t", f"{total / cfg['fps']:.5f}", "-movflags", "+faststart", str(part)]
    keep = {min(max(q, 0), total - 1) for x, y in S.values() for q in (x + 2, (x + y) // 2, y - 2)}
    keep, kept, sw = set(sorted(keep)[::max(len(keep) // 24, 1)]), {}, (480, max(round(480 * h / w / 2) * 2, 2))
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    before, run, still = None, 0, []
    held = {f for x, y in (told(root, "HOLD", {}) or {}).values() for f in range(x, y + 1)}
    begun = time.time()
    for f in range(total):
        if f and f % 50 == 0:
            print(f"{f} of {total} frames finished, {time.time() - begun:.0f} s, {(time.time() - begun) / f * (total - f):.0f} s to go, then the copies and the checks", flush=True)
        x = imread(src / f"{f:04d}.png", cv2.IMREAD_UNCHANGED)
        if x.shape[:2] != (h, w):
            ff.kill()
            sys.exit(f"Frame {f} is {x.shape[1]}x{x.shape[0]} but frame 0 is {w}x{h}: the size in project.json changed in between. Run render_film.py {a.what} --redo")
        x = x[..., 2::-1].astype(np.float32) / np.iinfo(x.dtype).max
        small = cv2.resize(x, (160, 90), interpolation=cv2.INTER_AREA)
        run = run + 1 if before is not None and f not in held and np.abs(small - before).max() < 1e-3 else 0
        still += [f - 5] if run == 5 else []
        before = small
        if post:
            x = post(x, f, total)
            if x.shape != (h, w, 3):
                sys.exit(f"post() returned a {x.shape} frame, expected {(h, w, 3)}")
        x = np.clip(x, 0, 1)
        if f in keep:
            kept[f] = cv2.resize(x, sw, interpolation=cv2.INTER_AREA) * 255
        ff.stdin.write((x * 65535 + .5).astype("<u2").tobytes())
    ff.stdin.close()
    if ff.wait():
        part.unlink(missing_ok=True)
        sys.exit("ffmpeg failed while exporting the film")
    before_cut = put_away(out)
    part.replace(out)
    wrong = same_colors(out, kept, *sw)
    made = [out]
    if a.what == "full":
        send = root / "out" / f"{name}-send.mp4"
        sec = total / cfg["fps"]
        rate = min(a.limit_mb * 8e6 * .93 / sec - 192e3, 16e6)
        part = send.with_suffix(".part.mp4")
        two = ["-c:v", "libx264", "-preset", "slow", "-g", str(2 * cfg["fps"]), "-b:v", f"{rate:.0f}", "-maxrate", f"{rate * 1.6:.0f}", "-bufsize", f"{rate * 2:.0f}", "-pix_fmt", "yuv420p", *COLOR]
        lg = str(root / "out" / "logs" / "x264-2pass")
        (root / "out" / "logs").mkdir(exist_ok=True)               # missing when the frames came from a queue of one's own
        for k in (1, 2):
            tail = ["-an", "-f", "null", "-"] if k == 1 else ([] if a.silent else ["-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "192k"]) + ["-t", f"{sec:.5f}", "-movflags", "+faststart", str(part)]
            if subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(out), *([] if a.silent or k == 1 else ["-i", str(wav_in)]), "-vf", TAG, *two, "-pass", str(k), "-passlogfile", lg, *tail]).returncode:
                sys.exit("ffmpeg failed while making the copy to send")
        put_away(send)
        part.replace(send)
        made.append(send)
    bad = wrong + [f"rendered frames are identical from frame {f}, for 6 frames or more: nothing moves, or a per-frame image was not reloaded" for f in still]
    seen = [q.stat().st_mtime for q in (root / "out" / "approved").glob("*.png")]
    if a.what == "full" and post and seen and (root / "finish.py").stat().st_mtime > max(seen):
        bad.append("finish.py (text, logo, grade) was changed after the owner's OK, and the approved stills are compared without it. Show the owner what is different")
    if not a.silent:
        bad += sound_notes(root, wav, S, total, cfg["fps"])
    bad += list(getattr(sys.modules.get("finish_kit"), "NOTES", {}).values())
    for b in bad:
        print("  CHECK:", b)
    if before_cut:
        new, n = changed(before_cut, out)
        print(f"  compared with the previous cut (out/versions/{before_cut.name}): " + (f"{len(new)} frames look different: {spans(new)}" if new else "every frame looks the same") + (f"; it is {n} frames longer or shorter" if n else ""))
    j = wav.with_suffix(".json")
    calm = json.loads(j.read_text(encoding="utf-8")).get("quiet", ()) if j.exists() and not a.silent else ()
    for f in made:
        bad += check(f, total, cfg["fps"], [x for x, _ in S.values()][1:], silent=a.silent, limit=a.limit_mb if f.stem.endswith("-send") else None, jolts=[k["frame"] for k in load_marks() if k["jolt"]], quiet=calm)
    result(f"{', '.join(f'{f.name} {f.stat().st_size / 1e6:.1f} MB' for f in made)}; {len(bad)} things to check", ok=True)


if __name__ == "__main__":
    main()
