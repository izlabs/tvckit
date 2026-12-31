# SPDX-License-Identifier: GPL-3.0-or-later
"""Instruments and sound effects in numpy, so the film carries no music rights. Use in the project's music.py:

    from music_kit import *
    m = Mix(seconds=15, bpm=120)                                     # frames per second come from project.json
    m.add(pad((50, 57, 65), 4, cut=900), m.beat(0), .24, wet=.5)      # notes are MIDI numbers, 69 = A at 440 Hz
    m.add(thud(52), m.frame(192), .6, job="hero")                     # exactly on frame 192, where the object lands
    for k in m.marks("land"): m.add(thud(60), k["t"], .7 * k["strength"], k["pan"], job="join")    # every landing the picture has, from marks.json
    m.dip(m.frame(192))                                               # the music steps back just before the big hit
    m.write("out/music.wav")                                          # also says which hits drown in the music, or vanish on a phone

A sound with a job is an effect, everything else is the music. Jobs: hero (the one big hit, at most one in 8-10 s), logo, join (cuts and
smaller landings), whoosh, click, cloth (paper, crumbs, crunch), riser, room.
These are instruments, not a tune: every film writes its own melody, rhythm and sounds to suit the product and its story.

python music_kit.py sounds.wav     every instrument for a second, one after the other, with its name and time. Listen before using one in a film."""
import wave
from pathlib import Path

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

SR = 48000
rng = np.random.default_rng(2)


def time_axis(d):
    return np.arange(int(d * SR)) / SR


def hz(m):
    return 440 * 2 ** ((m - 69) / 12)


def filt(x, kind, f, order=2):
    """kind: low, high, band; f in Hz (a pair for band)"""
    return sosfilt(butter(order, f, kind, fs=SR, output="sos"), x)


def noise(n):
    return rng.standard_normal(n)


# ---- notes
def pluck(m, d=1.1):
    t, f = time_axis(d), hz(m)
    return (np.sin(2 * np.pi * f * t) * np.exp(-t * 5) + .35 * np.sin(2 * np.pi * f * 3.93 * t) * np.exp(-t * 16) + .12 * np.sin(2 * np.pi * f * 9.2 * t) * np.exp(-t * 34)) * np.minimum(t / .002, 1)


def pad(notes, d, attack=.5, release=.8, cut=1500):
    """sustained background chord; a low cut is dark, a high one is bright"""
    t = time_axis(d)
    x = sum(np.sin(2 * np.pi * hz(m) * t * k + 2 * np.pi * rng.random() + .25 * np.sin(2 * np.pi * .6 * t + m)) / k ** 1.5 for m in notes for k in (1, 1.003, 2, 2.996, 4))
    return filt(x, "low", cut) * np.minimum(t / attack, 1) * np.minimum((d - t) / release, 1) / len(notes)


def bass(m, d):
    t = time_axis(d)
    return (np.sin(2 * np.pi * hz(m) * t) + .3 * np.sin(4 * np.pi * hz(m) * t)) * np.minimum(t / .01, 1) * np.minimum((d - t) / .06, 1)


def growl(m, d, cut=260):
    """thick, tense low note"""
    t, f = time_axis(d), hz(m)
    x = sum(((f * q * t) % 1) * 2 - 1 for q in (1, 1.006, .994))
    return filt(x, "low", cut, 4) * np.minimum(t / .02, 1) * np.minimum((d - t) / .08, 1) / 2


def sheen(d, m):
    """a shimmer that rises and falls, for a highlight sweeping over a surface"""
    t = time_axis(d)
    return sum(np.sin(2 * np.pi * hz(m + k) * t + 3 * np.sin(2 * np.pi * .4 * t + k)) / (1 + i) for i, k in enumerate((0, 7, 12, 19))) * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2


# ---- hits and effects
def kick(d=.4, body=.35):
    """body: the part a phone can play. Without it a rhythm built on this disappears there (27 dB lower)"""
    t = time_axis(d)
    return np.sin(2 * np.pi * (46 * t + 90 / 38 * (1 - np.exp(-t * 38)))) * np.exp(-t * 9) + body * (np.sin(2 * np.pi * (190 * t + 120 / 40 * (1 - np.exp(-t * 40)))) * np.exp(-t * 30) + .5 * filt(noise(len(t)), "band", (900, 4000)) * np.exp(-t * 180))


def thud(f, d=.5, contact=1.0):
    """an object lands: low f is heavy, contact is the grit of the surface"""
    t = time_axis(d)
    return np.sin(2 * np.pi * (f * t + f * 1.1 / 30 * (1 - np.exp(-t * 30)))) * np.exp(-t * 11) + contact * filt(noise(len(t)), "band", (300, 2600)) * np.exp(-t * 60)


def boom(d=1.6, f=36, body=.5):
    """a deep blow. body is the part a phone can play: without it the whole sound disappears there (30 dB lower)"""
    t = time_axis(d)
    return np.sin(2 * np.pi * (f * t + 70 / 20 * (1 - np.exp(-t * 20)))) * np.exp(-t * 3.2) + body * (np.sin(2 * np.pi * (7 * f * t + 60 / 25 * (1 - np.exp(-t * 25)))) * np.exp(-t * 13) + .6 * filt(noise(len(t)), "band", (250, 1100)) * np.exp(-t * 22))


def punch(x, drive=2.5):
    """the same hit with its body raised towards its peak: louder without a higher peak, so the limiter leaves it alone"""
    x = x / max(np.abs(x).max(), 1e-9)
    return np.tanh(x * drive) / np.tanh(drive)


def shaker(d=.07):
    t = time_axis(d)
    return filt(noise(len(t)), "high", 6500) * np.exp(-t * 55)


def snaps(d=.13, n=26, lo=1800, hi=9000, front=2.6):
    """a handful of tiny cracks close together: crisp crust, gravel, ice, foil, dry leaves. More of them over a longer d is a rustle.
    front: higher crowds them towards the start"""
    x = np.zeros(int(d * SR) + SR // 20)
    for t in np.sort(rng.beta(1.2, front, n)) * d:
        k = time_axis(.012)
        s = filt(noise(len(k)), "band", (lo * rng.uniform(.7, 1.4), hi * rng.uniform(.7, 1.1))) * np.exp(-k * rng.uniform(280, 900))
        i = int(t * SR)
        x[i:i + len(s)] += s * rng.uniform(.1, 1) ** 1.6
    return x


def crunch(d=.25, density=11300, lo=800, hi=4300, tau=.035, seed=0):
    """dense grit whose cracks come in clusters: a bite into a crust, gravel, sand under a sole. snaps() is for a few single cracks.
    tau .035 is one bite, .12 a slide; loose crumbs: density 3400, lo 650, hi 3900. Another seed for every repeat"""
    r = np.random.default_rng([7, seed])
    n = int((d + 6 * tau) * SR)
    t, x = np.arange(n) / SR, np.zeros(n)
    k = r.integers(0, n, int(density * n / SR))
    np.add.at(x, k, r.choice([-1, 1], len(k)) * r.uniform(.25, 1, len(k)) ** 2)

    def drift(f):
        y = filt(r.standard_normal(n), "low", f)
        return y / y.std()
    x = filt(x * np.clip(1 + .46 * drift(76) + .32 * drift(201), 0, None), "band", (lo, hi))
    x *= np.minimum(t / .0004, 1) * np.exp(-np.maximum(t - max(d - 4 * tau, 0), 0) / tau)
    return x / max(np.abs(x).max(), 1e-9)


def fizz(d, pops=20):
    """a sparkling drink just opened: swells for .3 s, then dies down"""
    t = time_axis(d)
    g = np.zeros(len(t))
    g[rng.integers(0, len(t), int(3000 * d))] = 1
    x = .05 * filt(noise(len(t)), "high", 6000) * np.minimum(fftconvolve(g, np.exp(-np.arange(300) / SR / .001))[:len(t)], 3)
    for s in rng.uniform(0, d, int(pops * d)):
        b = bubble(rng.uniform(.3, .6))
        i = int(s * SR)
        n = min(len(b), len(x) - i)
        x[i:i + n] += .12 * rng.uniform(.2, 1) ** 2 * b[:n]
    return x * np.minimum(t / .3, 1) * .5 ** (np.maximum(t - .3, 0) / 2)


def fry(d, rate=1500):
    """hot oil: thousands of 1 ms grains, a few louder spits"""
    x, n = np.zeros(int(d * SR) + SR // 10), int(d * SR)
    lvl = 1 + .4 * np.sin(2 * np.pi * .7 * np.linspace(0, d, n) + 1)
    k = np.flatnonzero(rng.random(n) < rate / SR * lvl)
    x[k] = rng.choice([-1, 1], len(k)) * rng.random(len(k)) ** 3
    x = filt(fftconvolve(x, np.exp(-np.arange(100) / SR / .0004))[:len(x)], "band", (5000, 12000))
    for s in rng.uniform(0, d, int(4 * d)):
        t = time_axis(.03)
        i = int(s * SR)
        x[i:i + len(t)] += .5 * rng.uniform(.3, 1) * filt(noise(len(t)), "band", (2000, 6000)) * np.exp(-t * 200)
    return x * np.minimum(np.arange(len(x)) / SR / .05, 1)


def air(d, lo=300, hi=2600):
    """a breath of moving air: something large passes, falls or opens"""
    t = time_axis(d)
    return filt(noise(len(t)), "band", (lo, hi)) * np.sin(np.pi * np.clip(t / d, 0, 1)) ** 2


# what a struck thing is made of is heard in the ratios of its tones and in how long they ring: ratios, seconds until 60 dB lower, strengths, pitch
MATERIALS = dict(glass=((1, 2.32, 4.25, 6.63, 9.38), (1.2, .9, .5, .3, .2), (1, .6, .4, .25, .15), 2100), ceramic=((1, 2.7, 5.1, 8.2), (.25, .12, .06, .04), (1, .6, .4, .3), 1300),
                 metal=((1, 2.756, 5.404, 8.933), (1.6, 1.0, .6, .3), (1, .5, .25, .12), 900), wood=((1, 2.3, 4.1), (.04, .02, .01), (1, .6, .4), 700),
                 plastic=((1, 1.8, 2.9), (.03, .015, .01), (1, .6, .3), 1000))


def ring(material, f0=None, hard=.5):
    """a tap on glass, ceramic, metal, wood or plastic; larger objects ring lower. Two glasses touching: a second tap 35 ms later at 1.12 * f0"""
    ratio, t60, amp, f = MATERIALS[material]
    f = f0 or f
    t = time_axis(max(t60) * 1.1 + .02)
    x = sum(a * np.sin(2 * np.pi * f * r * t + r) * 10 ** (-3 * t / q) for r, q, a in zip(ratio, t60, amp) if f * r < 20000)
    return x / sum(amp) + hard * filt(noise(len(t)), "high", 1500) * np.exp(-t * 900)


def bubble(r=1.6):
    """one air bubble of radius r mm in a liquid: small ones chirp high, large ones glug"""
    f = 3260 / r
    d = .043 * f + .0014 * f ** 1.5
    t = time_axis(min(7 / d, .5))
    return np.sin(2 * np.pi * f * (1.2 * t - .4 / d * (1 - np.exp(-t * d / 2)))) * np.exp(-d * t) * np.minimum(t / .0015, 1)


def pour(d, rate=120, r=1.6, full=.25):
    """a liquid being poured: many bubbles over soft noise, climbing in pitch as the glass fills (full: how much smaller the last bubbles are)"""
    x = np.zeros(int(d * SR) + SR)
    for t in np.sort(rng.uniform(0, d, int(d * rate))):
        b = bubble(r * np.exp(.5 * rng.standard_normal()) * (1 - full * t / d))
        i = int(t * SR)
        x[i:i + len(b)] += b * rng.uniform(.15, 1) ** 2
    t = time_axis(d)
    x[:len(t)] += .04 * filt(noise(len(t)), "low", 3000)
    x[:len(t)] *= np.minimum(t / .05, 1)
    return x


def tick(f=5200):
    t = time_axis(.05)
    return (np.sin(2 * np.pi * f * t) * .4 + filt(noise(len(t)), "high", 5000)) * np.exp(-t * 130)


def click(f=1900):
    """a latch, clasp or lid snapping"""
    t = time_axis(.12)
    return np.sin(2 * np.pi * f * t) * np.exp(-t * 70) * .6 + filt(noise(len(t)), "band", (1500, 7000)) * np.exp(-t * 120) * .8 + np.sin(2 * np.pi * 170 * t) * np.exp(-t * 38)


def clap():
    t = time_axis(.25)
    return filt(noise(len(t)), "band", (900, 3800)) * (np.exp(-t * 26) + .5 * np.exp(-np.abs(t - .012) * 400))


def swell(d, lo, hi):
    """rising air leading into a cut; place it so that it ends exactly on the cut"""
    t = time_axis(d)
    u, x = t / d, noise(len(t))
    return (filt(x, "band", (lo, lo * 3)) * (1 - u) + filt(x, "band", (hi / 3, hi)) * u) * u ** 2.4 * np.minimum((d - t) / .02, 1)


# ---- how loud is it, to an ear and on a phone
def ear(x):
    """the ear's weighting used by loudness meters (BS.1770), at 48 kHz"""
    x = sosfilt([[1.53512485958697, -2.69169618940638, 1.19839281085285, 1, -1.69065929318241, .73248077421585]], x)
    return sosfilt([[1, -2, 1, 1, -1.99004745483398, .99007225036621]], x)


def phone(x):
    """what is left of a sound on a phone's speaker"""
    return filt(x, "high", 300, 4)


def loudness(x):
    """LUFS of a stereo array (2, n)"""
    k = np.stack([ear(c) for c in x]) ** 2
    s = np.concatenate([[0], np.cumsum(k.sum(0))])
    n, h = int(.4 * SR), int(.1 * SR)
    p = (s[n:] - s[:-n])[::h] / n if len(s) > n + 1 else np.array([k.sum(0).mean()])
    db = -.691 + 10 * np.log10(np.maximum(p, 1e-12))
    p = p[db > -70]
    if not len(p):
        return -99.0
    p = p[-.691 + 10 * np.log10(p) > -.691 + 10 * np.log10(p.mean()) - 10]
    return float(-.691 + 10 * np.log10(p.mean()))


JOBS = dict(hero=(4, 6), logo=(4, 6), join=(2, 5), whoosh=(1, 3), click=(3, 5), cloth=(2, 4), riser=(3, 5), room=(-12, -8))    # dB above the music


class Mix:
    def __init__(s, seconds, bpm=120, fps=None):
        if fps is None:
            from tvc_common import load_project
            fps = load_project()["fps"]
        s.n, s.bpm, s.fps = int(round(SR * seconds)), bpm, fps
        s.L, s.R, s.W = (np.zeros(s.n + SR * 8) for _ in range(3))
        s.EL, s.ER, s.EW = (np.zeros(s.n + SR * 8) for _ in range(3))       # effects, apart from the music
        s.count, s.hits, s.times, s.dips, s.still = 0, [], [], [], []
        q = 60 * s.fps / bpm
        if abs(q - round(q)) > .01:
            print(f"  {bpm} BPM is {q:.1f} frames per beat at {s.fps} fps, so cuts on the beat get rounded; {60 * s.fps / round(q):g} BPM is exactly {round(q)}")

    def beat(s, k):
        """second of beat k (0 is the first beat)"""
        return k * 60 / s.bpm

    def frame(s, f):
        """second of frame f"""
        return f / s.fps

    def marks(s, kind=None):
        """the impacts in marks.json (motion_kit.save_marks), each with its second as "t": the sound uses the very list the picture was made from"""
        from motion_kit import load_marks
        return [dict(k, t=k["frame"] / s.fps) for k in load_marks(kind) if k["frame"] / s.fps < s.n / SR]

    def quiet(s, first, last, why):
        """silence that is meant, in seconds, so that check_film.py does not report it"""
        s.still.append((first, last, why))

    def dip(s, t, dB=3, ms=100):
        """the music steps back by dB during the last ms before second t"""
        s.dips.append((t, dB, ms / 1000))

    def add(s, x, t, gain=1.0, pan=0.0, wet=0.0, job=None, at="start", crisp=False):
        """pan -1 left, 1 right; wet is the share sent to the reverb. at="peak": the loudest sample falls on t (a sound with a soft start would
        otherwise come late); at="end": it ends on t, for a riser into a cut. crisp=True: this one must be heard as crisp (a bite, a crust, foil), so its
        highs from 2.5 to 11 kHz are measured too; needs a job"""
        if job and job not in JOBS:
            raise ValueError(f"unknown job {job}, use one of {', '.join(JOBS)}")
        if crisp and not job:
            raise ValueError('crisp=True needs a job, such as job="cloth": without one nothing is measured')
        x = np.asarray(x, float)
        top = int(np.abs(x).argmax())
        i = int(round(t * SR)) - dict(start=0, peak=top, end=len(x))[at]
        if i < 0 or i >= s.n:
            raise ValueError(f"sound placed at {i / SR:.2f} s, outside a film of {s.n / SR:.2f} s")
        n = min(len(x), len(s.L) - i)
        L, R, W = (s.EL, s.ER, s.EW) if job else (s.L, s.R, s.W)
        L[i:i + n] += x[:n] * gain * np.sqrt((1 - pan) / 2) * 1.41
        R[i:i + n] += x[:n] * gain * np.sqrt((1 + pan) / 2) * 1.41
        W[i:i + n] += x[:n] * gain * wet
        s.count += 1
        s.times += [t, (i + top) / SR]
        if job:
            y = x[:n] * gain
            s.hits.append(dict(job=job, t=t, i=max(i + n - int(.2 * SR), i) if job == "riser" else i + top, x=y, start=i, len=int((.2 if job == "riser" else .06) * SR), crisp=crisp))

    def judge(s, music, whole):
        """compare every hit with the music under it, the way an ear and a phone hear them"""
        say, last = [], None
        lift = 10 ** ((-14 - loudness(whole)) / 20)
        mono = music.mean(0)
        sides = {k: g(mono) for k, g in (("", ear), ("phone", lambda q: ear(phone(q))))}
        high = lambda q: filt(q, "band", (2500, 11000))         # noqa: E731
        hiss = high(mono) if any(h["crisp"] for h in s.hits) else None
        for h in sorted(s.hits, key=lambda q: q["t"]):
            f, a, n = round(h["t"] * s.fps), h["i"], h["len"]
            pre = h["x"][:max(a - h["start"], 0) + n + SR // 10]
            lvl = {}
            for k, g in (("", ear), ("phone", lambda q: ear(phone(q)))):
                y = g(np.concatenate([np.zeros(SR // 20), pre]))[SR // 20 + a - h["start"]:][:n]
                b = sides[k][a:a + n]
                lvl[k] = 10 * np.log10(max((y ** 2).mean() / 1.0, 1e-12)), 10 * np.log10(max((b ** 2).mean(), 1e-12)) if len(b) else -120
            e, m = lvl[""]
            lo, hi = JOBS[h["job"]]
            if m > -55 and not lo - .5 <= e - m <= hi + 3:
                say.append(f"frame {f} {h['job']}: {e - m:+.0f} dB over the music, wanted {lo:+d} to {hi:+d}: " + (f"raise its gain {10 ** ((lo + hi) / 2 / 20 - (e - m) / 20):.1f} times, or turn the music down" if e - m < lo else "lower it, or it will sound pasted on"))
            pe, pm = lvl["phone"]
            if h["job"] in ("hero", "logo", "join") and (pe - pm < 1 and pm > -65 or pm <= -65 and pe - e < -20):
                say.append(f"frame {f} {h['job']}: gone on a phone ({pe - e:.0f} dB there): add a layer between 300 and 2000 Hz on the same frame")
            if h["crisp"]:
                y, b = high(np.concatenate([np.zeros(SR // 20), pre]))[SR // 20 + a - h["start"]:][:n], hiss[a:a + n]
                c = 10 * np.log10(max((y ** 2).mean(), 1e-12) / max((b ** 2).mean() if len(b) else 0, 1e-12))
                loud = 10 * np.log10(max((y ** 2).mean(), 1e-12) / max((pre[-n:] ** 2).mean(), 1e-12))
                if c < 6:
                    say.append(f"frame {f} {h['job']}: meant to be crisp, but its highs are only {c:+.0f} dB over the music, wanted +6: add crunch() or shaker() on the same frame")
                elif loud < -14:
                    say.append(f"frame {f} {h['job']}: meant to be crisp, but the highs are {-loud:.0f} dB below the rest of the sound: more crunch, less thud")
            took = 20 * np.log10(max(np.abs(whole[:, a:a + n]).max() * lift / .82, 1e-9)) if a < s.n else 0
            if h["job"] in ("hero", "logo") and took > 3:
                say.append(f"frame {f} {h['job']}: the limiter will take {took:.0f} dB off its peak: use punch(), or a longer body instead of more gain")
            if h["job"] == "hero":
                if last is not None and h["t"] - last < 3:
                    say.append(f"frame {f}: two heroes within {h['t'] - last:.1f} s, neither will feel big")
                last = h["t"]
        drown = [q for q in say if "raise its gain" in q]
        if len(drown) > max(len(s.hits) / 2, 2):
            say = [q for q in say if q not in drown] + [f"{len(drown)} of {len(s.hits)} hits drown in the music: turn the music down, not every hit up. First: {drown[0]}"]
        big = sum(h["job"] == "hero" for h in s.hits)
        if big > 1 and s.n / SR / big < 5:
            say.append(f"{big} heroes in {s.n / SR:.0f} s: when everything is big, nothing is")
        return say

    def write(s, path, room=1.9, decay=3.4, wet=.55, fade=.9):
        t = time_axis(room)
        ir = [filt(noise(len(t)), "band", (250, 6000)) * np.exp(-t * decay) * np.minimum(t / .012, 1) for _ in "LR"]
        two = []
        for L, R, W in ((s.L, s.R, s.W), (s.EL, s.ER, s.EW)):
            x = np.stack([c + fftconvolve(W, i / np.sqrt((i ** 2).sum()))[:len(c)] * wet for c, i in zip((L, R), ir)])[:, :s.n]
            two.append(np.stack([filt(c, "high", 28) for c in x]))
        T, g = np.arange(s.n) / SR, np.ones(s.n)
        for t0, dB, d in s.dips:
            g *= 10 ** (-dB / 20 * np.clip(np.minimum((T - t0 + d) / (d * .5), (t0 + .04 - T) / .04), 0, 1))
        two[0] = two[0] * g
        x = two[0] + two[1]
        x *= np.clip((s.n / SR - .1 - T) / fade, 0, 1) ** 1.3           # the last tenth of a second is silent, so nothing is cut off
        gain = .89 / max(np.abs(x).max(), 1e-9)                         # only a gain: finish_film.py sets the loudness and does the only limiting
        for line in s.judge(two[0], x):
            print("  CHECK:", line)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), "wb") as w:
            w.setnchannels(2)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes((x * gain * 32767).T.astype("<i2").tobytes())
        import json

        from tvc_common import sha
        try:
            from tvc_common import load_project
            marks = sha(load_project()["root"] / "marks.json")
        except SystemExit:
            marks = "gone"
        path.with_suffix(".json").write_text(json.dumps(dict(seconds=s.n / SR, marks=marks, times=sorted({round(q, 3) for q in s.times}), quiet=s.still)), encoding="utf-8")
        print(f"RESULT: {path}, {s.n / SR:.2f} s, {s.count} sounds, {loudness(x * gain):.1f} LUFS before finishing")


if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2 or sys.argv[1].startswith("-"):
        sys.exit(__doc__)
    ALL = dict(pluck=pluck(69), pad=pad((50, 57, 65), 1.4, .3, .4), bass=bass(38, .9), growl=growl(33, .9), sheen=sheen(1.2, 81), kick=kick(), thud=thud(60), boom=boom(), punch=punch(boom()), shaker=shaker(), snaps=snaps(),
               crunch=crunch(), slide=crunch(.6, tau=.12, seed=1), crumbs=crunch(.4, 3400, 650, 3900, .1, 2), air=air(.7), glass=ring("glass"), ceramic=ring("ceramic"), metal=ring("metal"), wood=ring("wood"), plastic=ring("plastic"),
               bubble=bubble(), pour=pour(1.2), fizz=fizz(1.5), fry=fry(1.2), tick=tick(), click=click(), clap=clap(), swell=swell(.8, 300, 5000))
    x, at = [], 0.0
    for n, y in ALL.items():
        y = np.append(y, np.zeros(int(max(1.0 - len(y) / SR, .35) * SR)))
        print(f"{at:5.1f} s  {n}")
        x.append(.7 * y / np.abs(y).max())
        at += len(y) / SR
    with wave.open(sys.argv[1], "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.concatenate(x) * 32767).astype("<i2").tobytes())
    print(f"RESULT: {sys.argv[1]}, {len(ALL)} sounds, {at:.0f} s")
