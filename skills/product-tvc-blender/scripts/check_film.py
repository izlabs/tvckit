# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks an exported film.  python check_film.py out/film.mp4
python check_film.py out/new-master.mp4 --against out/versions/old-master.mp4      which frames differ from an older master, down to small lettering

Covers: frame count, duration, BT.709 tags, loudness, jumps that are not cuts, black frames mid-film, a black or motionless opening,
a black tail, stripes in dark gradients (banding) measured on the compressed file itself, flashing that can harm people with epilepsy (WCAG 2.3.1),
unplanned silence, a cut-off or crushed sound, and marks that do not sit on the frame where the picture really jolts.
It prints the sound's half-second levels: arc, breath and ending can be read there without listening.
A hard impact also makes the picture jump: list it in marks.json with jolt=True (motion_kit.mark) and it is not reported.
Frozen stretches are checked by finish_film.py on the rendered frames.
It CANNOT find flicker: comparing each frame with its neighbors was tried and raised false alarms even on an approved film, since glossy objects change brightness so fast.
Look for flicker by eye, frame by frame, above all on gems, metal rims and fine mesh."""
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402
from tvc_common import load_project, result  # noqa: E402


def stairs(Y, run):
    """share of the picture where a smooth dark gradient has turned into visible stripes: rows (and columns) with two or more long runs of equal
    brightness that differ by one or two steps. Y: 8-bit luma, 16-235"""
    def rows(Y):
        H, W = Y.shape
        b = np.ones((H, W), bool)
        b[:, 1:] = Y[:, 1:] != Y[:, :-1]
        at = np.flatnonzero(b.ravel())
        n, v, row = np.diff(np.r_[at, H * W]), Y.ravel()[at].astype(int), at // W
        lin = (np.clip(v - 16, 0, 219) / 219.0) ** 2.4
        lo, hi = np.minimum(lin[:-1], lin[1:]), np.maximum(lin[:-1], lin[1:])
        d = np.abs(np.diff(v))
        step = np.flatnonzero((row[:-1] == row[1:]) & (n[:-1] >= run) & (n[1:] >= run) & (d >= 1) & (d <= 2) & ((hi - lo) / (lo + .015) >= .02))
        step = step[np.bincount(row[step], minlength=H)[row[step]] >= 2]
        m = np.zeros(len(at), bool)
        m[step] = m[step + 1] = True
        return np.repeat(m, n).reshape(H, W)
    return float((rows(Y) | rows(Y.T).T).mean())


def banding(path, w, h, frames):
    pick = "+".join(f"eq(n\\,{f})" for f in frames)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"select='{pick}',extractplanes=y", "-fps_mode", "passthrough", "-f", "rawvideo", "-"], capture_output=True).stdout
    Y = np.frombuffer(raw, np.uint8)
    if not len(Y) or len(Y) % (w * h):
        return {}
    return {f: stairs(y, max(round(16 * min(w, h) / 1080), 8)) for f, y in zip(frames, Y.reshape(-1, h, w))}


def flashing(F, fps):
    """share of the picture that flashes more than three times within one second. F: small grey frames"""
    n, h, w = F.shape
    s = max(w // 32, 1)
    B = F[:, :h // s * s, :w // s * s].reshape(n, h // s, s, w // s, s).mean((2, 4)).reshape(n, -1)
    L = (np.clip(B, 0, 255) / 255) ** 2.2
    lo, hi, way = L[0].copy(), L[0].copy(), np.zeros(L.shape[1], int)
    turn = np.zeros(L.shape, bool)              # frames where a swing of a tenth or more in the opposite direction is complete
    for i in range(1, n):
        lo, hi = np.minimum(lo, L[i]), np.maximum(hi, L[i])
        up, down = (L[i] - lo >= .1) & (lo < .8) & (way <= 0), (hi - L[i] >= .1) & (L[i] < .8) & (way >= 0)
        turn[i] = up | down
        way = np.where(up, 1, np.where(down, -1, way))
        lo, hi = np.where(turn[i], L[i], lo), np.where(turn[i], L[i], hi)
    c = np.cumsum(np.vstack([np.zeros((1, L.shape[1]), int), turn]), 0)
    k = min(round(fps), n)
    much = (c[k:] - c[:-k]) >= 8                # four flashes, each a pair of opposite swings
    return (float(much.mean(1).max()), int(much.mean(1).argmax())) if len(much) else (0.0, 0)


def sound_shape(path, quiet=()):
    """(half-second levels, faults) of the sound"""
    sr = 48000
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-map", "0:a", "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32)
    db = lambda n: 20 * np.log10(np.maximum([np.sqrt((x[i:i + n] ** 2).mean()) for i in range(0, max(len(x) - n // 2, 1), n)], 1e-6))      # noqa: E731
    H, bad = db(sr // 2), []
    mid = np.median(H[H > H.max() - 30])
    run = []
    for i, v in enumerate([*H, 99]):
        if v < mid - 20:
            run.append(i)
            continue
        if len(run) >= 4 and not any(a < run[-1] / 2 and b > run[0] / 2 for a, b, *_ in quiet):
            bad.append(f"silence from {run[0] / 2:.1f} to {(run[-1] + 1) / 2:.1f} s that music.py did not plan (Mix.quiet)")
        run = []
    if db(sr // 20)[:3].max() < -35 and not any(a <= .05 for a, *_ in quiet):
        bad.append("the film starts silent: the first .15 s decide whether somebody stays (Mix.quiet if it is meant)")
    if np.abs(x[-sr // 10:]).max() > .01:
        bad.append("the sound is cut off at the end")
    return H, bad


def check(path, total, fps, cuts, silent=False, limit=None, jolts=(), quiet=()):
    bad = []
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)], capture_output=True, text=True, encoding="utf-8").stdout)
    v = next((s for s in j.get("streams", ()) if s["codec_type"] == "video"), None)
    if not v:
        sys.exit(f"{path} is " + ("not a film that ffmpeg can read" if Path(path).is_file() else "missing. finish_film.py writes the films into out/"))
    au = [s for s in j["streams"] if s["codec_type"] == "audio"]
    w, h = v["width"], v["height"]
    g = 256, max(round(256 * h / w), 2)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vf", f"scale={g[0]}:{g[1]}:flags=area,format=gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    F = np.frombuffer(raw, np.uint8).reshape(-1, g[1], g[0]).astype(np.float32)
    if len(F) != total:
        bad.append(f"{len(F)} frames, expected {total}")
    dur = float(j["format"]["duration"])
    if abs(dur - total / fps) > 1.5 / fps:
        bad.append(f"{dur:.2f} s long, expected {total / fps:.2f}")
    tags = [v.get(k) for k in ("color_space", "color_primaries", "color_transfer")]
    if tags != ["bt709"] * 3:
        bad.append(f"BT.709 tags missing: {tags}")
    if len(F) > 2:
        d = np.abs(np.diff(F, axis=0)).mean((1, 2))
        ref = np.array([np.median(d[max(i - 6, 0):i + 7]) for i in range(len(d))])
        jump = [int(i) + 1 for i in np.flatnonzero((d > 5 * ref + 2)) if not any(abs(i + 1 - c) <= 1 for c in cuts) and not any(-1 <= i + 1 - j <= 3 for j in jolts)]
        if jump:
            bad.append(f"the picture jumps away from any cut at frames {', '.join(map(str, jump[:10]))}: look at them; if the jolt is intended, give its mark jolt=True in marks.json")
        for q in sorted(jolts):         # does the picture jolt where the mark says?
            k = [i for i in range(max(int(q) - 14, 0), min(int(q) + 13, len(d))) if not any(abs(i + 1 - c) <= 1 for c in cuts)]
            if len(k) < 6:
                continue
            p = max(k, key=lambda i: d[i])
            if d[p] < 1.5 * max(np.median(d[k]), .05):
                print(f"  frame {q:g}: the picture shows no jolt there that can be measured")
            elif not -1 <= p + 1 - q <= 3:
                bad.append(f"marks.json has a jolt at {q:g}, but the picture changes most at {p + 1}: move the mark, or the key")
        area, at = flashing(F, fps)
        if area > .1:
            bad.append(f"{area:.0%} of the picture flashes more than three times within the second from frame {at}: dangerous for people with epilepsy, and platforms may refuse it")
        dark = np.flatnonzero(F.mean((1, 2)) < 1)
        tail = 0
        while tail < len(F) and F[len(F) - 1 - tail].mean() <= 17 and F[len(F) - 1 - tail].std() < 3:
            tail += 1
        mid = [int(i) for i in dark if 12 < i < len(F) - max(12, tail)]
        if mid:
            bad.append(f"black frames mid-film: {mid[:10]}")
        if tail / fps >= .3:
            bad.append(f"ends on {tail / fps:.1f} s of black: a loop or the next clip starts late")
        if F[0].mean() <= 16 and F[0].std() < 6:
            bad.append(f"frame 0 is black (mean {F[0].mean():.1f}): feeds and chats show it as the cover. Start with light already on an edge of the product")
        first = next((i for i in range(1, len(F)) if (np.abs(F[i] - F[0]) > 12).mean() > .02), len(F))
        if first > max(6, fps / 4):
            bad.append(f"hardly anything moves until frame {first} ({first / fps:.2f} s): people have scrolled on by then")
        x = [0, *cuts, len(F)]
        pick = sorted({(p + q) // 2 for p, q in zip(x, x[1:])} | {int(q) for q in np.linspace(0, len(F) - 1, 12)})[:24]
        band = banding(path, w, h, [q for q in pick if q < len(F)])
        worst = max(band, key=band.get) if band else None
        if not band:
            bad.append("stripes in dark gradients were NOT looked at, ffmpeg gave no frames: is it older than 5.1?")
        if band and (band[worst] >= .1 or np.mean(list(band.values())) >= .04):
            bad.append(f"stripes in dark gradients on {sum(q >= .04 for q in band.values())} of {len(band)} frames looked at, worst at frame {worst} ({band[worst]:.0%} of the picture): grain at .008 or more, .012 for a dark film, or a brighter gradient")
    loud = "no sound"
    if au:
        t = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(path), "-map", "0:a", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr
        t = t[t.rindex("Summary"):]
        i, pk = (float(re.search(k + r":\s+(-?[\d.]+|-inf)", t).group(1)) for k in ("I", "Peak"))
        loud = f"{i:.1f} LUFS, peak {pk:.1f} dBTP"
        if not -15 <= i <= -13.3:
            bad.append(f"loudness {i:.1f} LUFS, social platforms sit around -14")
        if pk > -.8:
            bad.append(f"peak {pk:.1f} dBTP, likely to distort once a platform recompresses it")
        if pk - i < 8:
            bad.append(f"only {pk - i:.0f} dB between loudness and peaks: the mix is crushed, turn its loudest layer down")
        H, more = sound_shape(path, quiet)
        bad += more
    elif not silent:
        bad.append("the film has no sound")
    mb = Path(path).stat().st_size / 1e6
    if limit and mb > limit:
        bad.append(f"{mb:.1f} MB, over {limit:.0f} MB")
    print(f"{Path(path).name}: {w}x{h}, {len(F)} frames, {dur:.2f} s, {mb:.1f} MB, {loud}")
    if au:
        print("  sound every half second, dB: " + " ".join(f"{v:.0f}" for v in H))
    for b in bad:
        print("  CHECK:", b)
    return bad


def against(new, old):
    """compare two masters frame by frame at full size"""
    d = Path(new).resolve().parent
    log = f"psnr-{Path(new).stem}.txt"          # a drive letter's colon would break the filter
    if subprocess.run(["ffmpeg", "-v", "error", "-i", str(Path(new).resolve()), "-i", str(Path(old).resolve()), "-lavfi", f"[0:v][1:v]psnr=stats_file={log}", "-f", "null", "-"], cwd=d).returncode:
        sys.exit("ffmpeg could not compare the two films: same size and frame rate?")
    p = np.array([float(q) for q in re.findall(r"psnr_avg:(\S+)", (d / log).read_text())])
    (d / log).unlink()
    p = np.minimum(p, 99)
    usual = float(np.percentile(p, 90))          # not the median: the changed shot may be more than half of the film
    odd = np.flatnonzero(p < min(usual, 48) - 6)
    from finish_film import spans
    result(f"{len(p)} frames compared, the least changed frames differ by {usual:.0f} dB. " + (f"Clearly different: {spans(odd.tolist())}, most at frame {int(p.argmin())} ({p.min():.0f} dB)" if len(odd) else "No frame stands out" + (": the whole film changed alike, or not at all" if usual < 45 else ", they are the same film")))


if __name__ == "__main__":
    from motion_kit import load_marks
    from render_film import shots_of
    cfg = load_project()
    S, total = shots_of(cfg["root"])
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    if "--against" in sys.argv:
        k = sys.argv.index("--against")
        against(next(q for q in sys.argv[1:] if q not in ("--against", sys.argv[k + 1])), sys.argv[k + 1])
        sys.exit(0)
    n, j = 0, cfg["root"] / "out" / "music.json"
    calm = json.loads(j.read_text(encoding="utf-8")).get("quiet", ()) if j.exists() else ()
    for f in sys.argv[1:]:
        n += len(check(f, total, cfg["fps"], [x for x, _ in S.values()][1:], jolts=[k["frame"] for k in load_marks() if k["jolt"]], quiet=calm))
    result(f"checked {len(sys.argv) - 1} files, {n} things to check")
