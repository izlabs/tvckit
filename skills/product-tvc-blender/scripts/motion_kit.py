# SPDX-License-Identifier: GPL-3.0-or-later
"""Motion worked out directly in numpy: recoil after an impact, bounces, throws, slow motion, containers, and the list of impacts.
Runs the same inside Blender and outside, so shots.py, music.py and the checks all use one and the same motion.
mm, seconds, z up; gravity 9810 mm/s2. Nothing has to be baked, so frames render in any order.

Keep the film's own motion in one plain numpy file of the project (motion.py), imported by shots.py, music.py and any check:

    from motion_kit import *
    LAND = 48                                                       # film frame of the landing
    def lid(t): return drop(t, height=60, restitution=.3)[0]        # t in seconds after it is let go
    if __name__ == "__main__":
        save_marks([mark(LAND, "land", .8, jolt=True)])             # writes marks.json: sound, checks and review strips read it"""
import json
from pathlib import Path

import numpy as np

G = 9810.0


def ease(t):
    u = np.clip(t, 0, 1)
    return u * u * (3 - 2 * u)


def ease5(t):
    """a softer start and stop than ease, for heavy or precious things; make the move a quarter longer to keep the same top speed"""
    u = np.clip(t, 0, 1)
    return u ** 3 * (u * (6 * u - 15) + 10)


def through(x, X, Y):
    """A smooth curve through the points (X, Y) that never swings past them: between two equal values it stands still, between two others it goes one way.
    For a move that is known at a few frames. Constant before the first and after the last point."""
    X, Y = np.asarray(X, float), np.asarray(Y, float)
    h, d = np.diff(X), np.diff(Y) / np.diff(X)
    m = np.zeros_like(Y)
    m[0], m[-1] = d[0], d[-1]
    for i in range(1, len(X) - 1):
        m[i] = 0 if d[i - 1] * d[i] <= 0 else 2 * d[i - 1] * d[i] / (d[i - 1] + d[i])
    x = np.clip(x, X[0], X[-1])
    i = np.clip(np.searchsorted(X, x, "right") - 1, 0, len(h) - 1)
    t = (x - X[i]) / h[i]
    return Y[i] * (1 + 2 * t) * (1 - t) ** 2 + h[i] * m[i] * t * (1 - t) ** 2 + Y[i + 1] * t * t * (3 - 2 * t) + h[i] * m[i + 1] * t * t * (t - 1)


def push_home(f, click, start, hold=3.0, wait=6, home=4, deep=.35, rest=5, glide=None, fps=24):
    """Something pushed into a slot, a socket or under a lid until it clicks: the millimeters still to go at film frame f. It comes gliding from `start` mm (where
    the visible move begins, not the depth of the slot) in `glide` frames, meets the springs `hold` mm before the end and stands almost still for `wait` frames,
    goes home in `home` frames, `deep` mm too far, and lies still `rest` frames later. Without the hold and the way back nobody sees a click. The numbers carried
    one film (memory cards from 98 mm, glide 88, 24 frames a second): start from them, then look. Without `glide` it follows from the way: short ways take less
    time. `hold` is a distance, the same for a long and a short thing, as long as start is well beyond it. On `click` begin the sound and the mark, and what
    stops stops; what answers (a light, dust) begins one to four frames later."""
    k = fps / 24
    if start < 1.6 * hold:
        raise ValueError(f"push_home: start {start:g} mm is hardly further away than hold {hold:g} mm. Begin further out, or give a smaller hold")
    near = min(2.2 * hold, (start + 1.17 * hold) / 2)
    glide = glide or home + wait + 8 + min(max(16 * (start - near) / (near - 1.17 * hold) / 3, 8), 70)          # the way in is faster than its last 8 frames, so it never speeds up before the springs
    if glide < home + wait + 12:
        raise ValueError("push_home needs a glide at least 12 frames longer than wait and home")
    return through(f, [click - glide * k, click - (home + wait + 8) * k, click - (home + wait) * k, click - home * k, click - home / 2 * k, click, click + .4 * rest * k, click + rest * k],
                   [start, near, 1.17 * hold, 1.02 * hold, .63 * hold, -deep, .35 * deep, 0])


def follow(target, fps, hz=3.0, damping=.35, sub=16):
    """What hangs, wobbles or sloshes behind a moving carrier: straps, tags, laces, chains, the tilt of a drink. target: the carrier's position or
    angle on every frame, (frames,) or (frames, k); returns the lagging part's own. Begin 24 frames before the shot. 2.4-5 swings per second, each
    part its own. In slow motion work it out in real seconds first, then stretch it with Clock."""
    T = np.asarray(target, float)
    x, v, w, dt = np.array(T[0]), T[0] * 0.0, 2 * np.pi * hz, 1 / fps / sub
    out = [x.copy()]
    for a, b in zip(T[:-1], T[1:]):
        for i in range(1, sub + 1):
            v = v + (w * w * (a + (b - a) * i / sub - x) - 2 * damping * w * v) * dt
            x = x + v * dt
        out.append(np.array(x))
    return np.array(out)


# ---- after an impact
def recoil(t, depth, freq=5.0, damping=.22):
    """A springy thing struck at t = 0: it gives way by exactly `depth` (mm, or degrees), swings back past rest and dies out.
    freq: swings per second, higher for small stiff things. damping: 0.1 rings on, 0.3 one visible counter-swing, 1 none.
    Subtract it from the rest position. Zero before t = 0, and it starts at full speed, the way a blow does; an eased start looks like a decision."""
    t = np.asarray(t, float)
    z = min(max(damping, 1e-3), .999)
    w = 2 * np.pi * freq
    d = w * np.sqrt(1 - z * z)
    top = np.arctan2(np.sqrt(1 - z * z), z) / d              # when it is deepest
    f = lambda u: np.exp(-z * w * u) * np.sin(d * u)
    return np.where(t > 0, depth * f(np.maximum(t, 0)) / f(top), 0.0)


def drop(t, height, restitution=.35, smallest=.3):
    """Let go from `height` above the floor at t = 0. Returns the height at times t and the landings [(second, speed mm/s), ...].
    restitution: the share of speed kept at each bounce (steel ball on stone .8, wood .5, carton .2-.3, food .1)."""
    t = np.asarray(t, float)
    z = np.where(t <= 0, float(height), 0.0)
    t0, v = 0.0, 0.0
    hits, h = [], float(height)
    while True:
        end = t0 + (v + np.sqrt(v * v + 2 * G * h)) / G
        m = (t > t0) & (t <= end)
        u = t - t0
        z = np.where(m, h + v * u - G / 2 * u * u, z)
        speed = np.sqrt(v * v + 2 * G * h)
        hits.append((float(end), float(speed)))
        t0, v, h = end, speed * restitution, 0.0
        if v * v / (2 * G) < smallest:                       # a bounce lower than this is not seen any more
            return np.maximum(z, 0), hits


def vanishes(places, size, rest=.1):
    """Pieces that lie still, are somewhere else one or two frames later, and lie still again. Nobody sees that as movement: the piece disappears
    here and appears there. places (frames, n, 3) in mm, seen from the surface they lie on; size: their diameter, mm.
    Returns [(way in mm, piece, last frame at rest, frames it took), ...], longest first. A hop needs at least 4 frames in the air."""
    P, s = np.asarray(places, float), np.broadcast_to(np.asarray(size, float), np.shape(places)[1:2])
    out = {}
    for Q in (P, P[..., :2]):                     # also from above alone: a shaking floor hides the jump in the height
        d = np.linalg.norm(np.diff(Q, axis=0), axis=-1)
        go = d > rest * s + .1
        for k in (1, 2):
            for i in range(1, len(d) - k):
                way = np.linalg.norm(Q[i + k] - Q[i], axis=-1)
                for j in np.nonzero(go[i:i + k].all(0) & ~go[i - 1] & ~go[max(i - 2, 0)] & ~go[i + k] & ~go[min(i + k + 1, len(d) - 1)] & (way > s))[0]:         # two quiet steps: the top of an arc has one
                    out[int(j), i] = max(out.get((int(j), i), (0,))[0], float(way[j])), int(j), i, k
    return sorted(out.values(), reverse=True)


def ride(surface, t0, t1, restitution=.18, dt=1 / 4800):
    """An object lying loose on a moving surface: carried upwards, thrown when the surface falls away faster than gravity, landing again.
    surface(t) gives the height in mm. Returns times, heights and the landings [(second, speed), ...]; read it with np.interp(t, T, Z)."""
    T = np.arange(t0, t1, dt)
    C = np.asarray(surface(T), float)
    Z, hits = np.empty(len(T)), []
    z, v, air = C[0], 0.0, 0
    for i in range(len(T)):
        v -= G * dt
        z += v * dt
        if z <= C[i]:
            vc = (C[i] - C[i - 1]) / dt if i else 0.0
            if air > .008 / dt:
                hits.append((float(T[i]), float(vc - v)))
            z, v, air = C[i], max(vc, vc - restitution * (v - vc)), 0
        else:
            air += 1
        Z[i] = z
    return T, Z, hits


# ---- slow motion
class Clock:
    """Film frames to real seconds when the speed changes: Clock([(156, .42), (169, .05), (252, .05), (263, .10)], fps=24).
    1 is real time, .05 almost stands still; before the first and after the last key the speed stays as it is there. clock(f) is the real second, clock.rate(f) the speed, clock.frame(t) the way back.
    Everything in the shot uses the same clock, and a velocity handed to motion blur is multiplied by rate(f)."""

    def __init__(s, keys, fps=24):
        f, r = np.array([k[0] for k in keys], float), np.array([k[1] for k in keys], float)
        s.f = np.r_[f[0] - 1e5, np.linspace(f[0] - 4, f[-1] + 4, int((f[-1] - f[0] + 8) * 16) + 1), f[-1] + 1e5]
        i = np.clip(np.searchsorted(f, s.f, "right") - 1, 0, max(len(f) - 2, 0))
        if len(f) > 1:
            u = ease((s.f - f[i]) / (f[i + 1] - f[i]))
            s.r = r[i] * (1 - u) + r[i + 1] * u
        else:
            s.r = np.full(len(s.f), r[0])
        t = np.r_[0, np.cumsum((s.r[1:] + s.r[:-1]) / 2 * np.diff(s.f))] / fps
        s.t = t - np.interp(f[0], s.f, t)

    def __call__(s, f):
        return np.interp(f, s.f, s.t)

    def rate(s, f):
        return np.interp(f, s.f, s.r)

    def frame(s, t):
        return np.interp(t, s.t, s.f)


# ---- through the air
def flight(p, v, u, tau):
    """thrown from p with speed v, u seconds later, slowed by the air: tau is the time constant in seconds
    (.02-.07 fine powder, .1-.4 crumbs, above 5 anything heavy). Returns place and velocity; p and v (n, 3), u and tau (n,)"""
    p, v = np.asarray(p, float), np.asarray(v, float)
    u, tau = np.broadcast_to(np.asarray(u, float), p.shape[:1]), np.broadcast_to(np.asarray(tau, float), p.shape[:1])
    vt = np.stack([np.zeros_like(tau), np.zeros_like(tau), -G * tau], -1)
    e = np.exp(-u / tau)[..., None]
    return p + vt * u[..., None] - (v - vt) * (tau * np.expm1(-u / tau))[..., None], vt + (v - vt) * e


def throw(places, seconds, up=(860, 1900), side=4.0, scatter=120.0, spin=(5, 13), seed=0, reach=None):
    """Throw a heap of items into the air at t = 0. Returns velocities (n, 3) in mm/s, spin axes and spin speeds (rad/s).
    Three rules, each learned from a fault: the higher an item lies, the faster it leaves (otherwise the lower ones run into it);
    an item that comes down again within `seconds` goes straight up, so it lands where it lay; and its spin is small, stopping at contact.
    reach: farthest distance from the axis (mm) that is still in the picture."""
    L, rng = np.asarray(places, float), np.random.default_rng(seed)
    n, h = len(L), L[:, 2]
    r = np.empty(n)
    r[np.argsort(h, kind="stable")] = np.arange(n) / max(n - 1, 1)
    v = np.zeros((n, 3))
    v[:, 2] = up[0] + (up[1] - up[0]) * r
    home = 2 * v[:, 2] / G < seconds + .03
    v[:, :2] = np.where(home[:, None], 0, L[:, :2] * side + rng.normal(size=(n, 2)) * scatter)
    if reach:
        r0, r1 = np.linalg.norm(L[:, :2], axis=1), np.linalg.norm(L[:, :2] + v[:, :2] * seconds, axis=1)
        v[:, :2] *= np.clip((reach - r0) / np.maximum(r1 - r0, 1e-3), 0, 1)[:, None]
    ax = rng.normal(size=(n, 3))
    return v, ax / np.linalg.norm(ax, axis=1)[:, None], rng.uniform(*spin, n) * (.15 + .85 * r) * np.where(home, .28, 1)


def thrown(places, v, t):
    """where the items of throw() are after t real seconds: at rest before the throw, in the air, or back on the spot they left"""
    p = np.asarray(places, float) + v * t + np.array([0, 0, -G / 2 * t * t])
    back = p[:, 2] <= np.asarray(places, float)[:, 2]
    return np.where((back | (t <= 0))[:, None], places, p)


def spread(make, radius, azimuth, tries=1500, width=None, lowest=None):
    """Try many seeds of a throw and keep those in which the items hide and touch each other least in the camera's picture.
    make(seed) returns places (moments, n, 3); radius (n,) of the items; azimuth of the camera in degrees at each moment (0 = front);
    width: half the visible width in mm; lowest: only items above this height count. Returns [(score, seed, hidden, touching), ...], best first.
    Afterwards check collisions on the real shapes: spheres are only a first sieve."""
    R = np.asarray(radius, float)
    rr = R[:, None] + R[None]
    az = np.radians(np.asarray(azimuth, float))
    out = []
    for s in range(tries):
        P = np.asarray(make(s), float)
        x, z = P[..., 0] * np.cos(az)[:, None] + P[..., 1] * np.sin(az)[:, None], P[..., 2]
        up = np.ones(z.shape, bool) if lowest is None else z > lowest
        m = up[:, :, None] & up[:, None] & np.triu(np.ones((len(R),) * 2, bool), 1)[None]
        flat = np.hypot(x[:, :, None] - x[:, None], z[:, :, None] - z[:, None]) / rr
        real = np.linalg.norm(P[:, :, None] - P[:, None], axis=3) / rr
        hide, touch = float((np.clip(1.06 - flat, 0, None) * m).sum()), float((np.clip(.93 - real, 0, None) * m).sum())
        lined = float(((np.abs(z[:, :, None] - z[:, None]) < .4 * rr / 2) & (flat < 1.6) & m).sum()) * .05       # side by side at one height looks arranged
        gone = float((np.clip(np.abs(x) - width, 0, None) * up).sum()) / 20 if width else 0
        out.append((hide + 4 * touch + lined + gone, s, round(hide, 2), round(touch, 2)))
    return sorted(out)


class Stacks:
    """Flat round things in stacks (coins, chips, biscuits, lids) that a blow throws up. Thrown by hand they pass through each other in the first frames, because
    they lie on top of one another. Here the upper ones leave faster, a piece begins to turn only once it is clear of the stack, and a search over seeds takes the
    throw in which nothing meets.
        S = Stacks.search(places, radius=10.2, thick=2.1, seconds=.4, land=[(-51, -14), (47, -18)], keep_off=lambda p: np.hypot(p[..., 0], p[..., 1]) - 29)
        p, q = S.at(t)                      # places (n, 3) and quaternions (n, 4) t real seconds after the blow: scene_kit.key(o, f, mm(p[i]), quat=q[i])
    places: the middle of every piece, mm. land: spots (x, y) on the ground where a piece comes down flat again, the nearest one each; the others fly on out of the
    picture. keep_off(points): distance in mm from something in the way, negative inside it."""

    def __init__(s, places, radius, thick, seed=0, up=790, more=215, out=(2.5, 7.5), scatter=70, turns=(1, 3), land=()):
        s.p, r = np.asarray(places, float), np.random.default_rng(seed)
        s.R, s.H, n = radius, thick / 2, len(s.p)
        s.seed, s.floor = seed, s.p[:, 2].min()
        vz = up + more * np.round((s.p[:, 2] - s.floor) / thick) + r.uniform(-.05, .05, n) * up
        s.v = np.c_[s.p[:, :2] * r.uniform(*out, (n, 1)) + r.normal(size=(n, 2)) * scatter, vz]
        s.T, s.lands, free = 2 * vz / G, np.zeros(n, bool), list(range(n))
        for g in land:
            i = min(free, key=lambda i: float(np.linalg.norm(s.p[i, :2] - g)))
            free.remove(i)
            s.lands[i], s.T[i] = True, (vz[i] + np.sqrt(vz[i] ** 2 + 2 * G * (s.p[i, 2] - s.floor))) / G
            s.v[i, :2] = (np.asarray(g, float) - s.p[i, :2]) / s.T[i]
        a = r.normal(size=(n, 2))
        s.axis = np.c_[a / np.linalg.norm(a, axis=1)[:, None], np.zeros(n)]
        s.angle = np.pi * r.integers(turns[0], turns[1] + 1, n) * r.choice([-1, 1], n)          # whole half turns: what lands lies flat

    def at(s, t):
        k = np.clip(t, 0, np.where(s.lands, s.T, np.inf))
        p = s.p + s.v * k[:, None] + np.array([0, 0, -G / 2]) * (k ** 2)[:, None]
        x, h = k / s.T, .22
        a = s.angle * np.where(s.lands, 1 / (1 - h / 2), 1) * np.where(x < h, x * x / (2 * h), x - h / 2)
        w = t - s.T
        on = s.lands & (w > 0)                      # down: a short hop and a tremble, then rest
        p[on, 2] = s.floor + np.abs(.8 * s.H * np.exp(-w[on] * 11) * np.sin(w[on] * 40))
        a[on] += .2 * np.exp(-w[on] * 8) * np.sin(w[on] * 52)
        q = np.c_[np.cos(a / 2), s.axis * np.sin(a / 2)[:, None]]
        tilt = s.R * np.abs(np.sin(a)) + s.H * np.abs(np.cos(a)) - s.H
        p[s.lands, 2] = np.maximum(p[s.lands, 2], s.floor + tilt[s.lands] * (x[s.lands] > .5))          # comes down on its rim and tips over
        return p, q

    def clash(s, times, keep_off=None, slack=.3):
        """(sum, worst) in mm of how deep the pieces reach into each other and into what is in the way, at these moments"""
        c = np.linspace(0, 2 * np.pi, 20, endpoint=False)
        rim = np.concatenate([np.c_[r * np.cos(c), r * np.sin(c), np.full(20, z)] for z in (-s.H, s.H) for r in (s.R, .55 * s.R)])
        total = worst = 0.0
        for t in times:
            p, q = s.at(t)
            A = np.array([matrix(x) for x in q])
            W = np.einsum("nij,kj->nki", A, rim) + p[:, None]
            I, J = np.nonzero((np.linalg.norm(p[:, None] - p[None], axis=-1) < 2 * s.R + 1) & ~np.eye(len(p), dtype=bool))
            L = np.einsum("nki,nij->nkj", W[I] - p[J][:, None], A[J])
            d = [np.minimum(s.H - np.abs(L[..., 2]), s.R - np.hypot(L[..., 0], L[..., 1])).max(1)] if len(I) else []
            d += [-keep_off(W).min(1)] if keep_off else []
            for x in d:
                x = np.clip(x - slack, 0, None)
                total, worst = total + float(x.sum()), max(worst, float(x.max(initial=0)))
        return total, worst

    @classmethod
    def search(cls, places, radius, thick, seconds, tries=200, keep_off=None, **more):
        times = np.r_[np.arange(.004, min(.25, seconds), .008), np.arange(.25, seconds, .02)]
        best = min(((cls(places, radius, thick, k, **more).clash(times, keep_off), k) for k in range(tries)), key=lambda q: q[0])
        s = cls(places, radius, thick, best[1], **more)
        s.score = best[0]
        print(f"stacks: seed {best[1]} of {tries}, at worst {best[0][1]:.1f} mm into each other. Check it on the real shapes: check_collisions.py")
        return s


# ---- turning
def qmul(a, b):
    """b first, then a; quaternions w, x, y, z as in Blender"""
    w, x, y, z = a
    W, X, Y, Z = b
    return np.array([w * W - x * X - y * Y - z * Z, w * X + x * W + y * Z - z * Y, w * Y - x * Z + y * W + z * X, w * Z + x * Y - y * X + z * W])


def turn(axis, angle):
    a = np.asarray(axis, float)
    return np.r_[np.cos(angle / 2), a / (np.linalg.norm(a) + 1e-12) * np.sin(angle / 2)]


def matrix(q):
    w, x, y, z = np.asarray(q, float) / np.linalg.norm(q)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


# ---- open containers: carton, cup, bowl
class Container:
    """An open container standing on z = 0, axis on z, inner sizes in mm. Container((55, 56), (72, 72), 120) is a tapered carton
    (width, depth at the base and at the rim), Container(30, 40, 95) a round cup (radius at the base and at the rim)."""

    def __init__(s, base, rim, height):
        s.round = np.ndim(base) == 0
        s.b, s.r, s.h = (np.asarray(q, float) for q in (base, rim, height))

    def wall(s, p):
        """distance beyond the wall at that height, sideways; negative is inside"""
        p = np.asarray(p, float)
        u = np.clip(p[..., 2] / s.h, 0, 1)
        if s.round:
            return np.hypot(p[..., 0], p[..., 1]) - (s.b + (s.r - s.b) * u)
        half = (s.b + (s.r - s.b) * u[..., None]) / 2
        return np.maximum(np.abs(p[..., 0]) - half[..., 0], np.abs(p[..., 1]) - half[..., 1])

    def holds(s, p, margin=0.0):
        p = np.asarray(p, float)
        return (s.wall(p) < -margin) & (p[..., 2] > 0) & (p[..., 2] < s.h)

    def crossed(s, P, margin=0.0):
        """which small things pass through the wall below the rim. P (moments, n, 3), measured from the container (subtract its own motion).
        Take at least two moments per frame; small fast things jump a wall between two frames."""
        P = np.asarray(P, float)
        d, z = s.wall(P), P[..., 2]
        low = (z > 0) & (z < s.h - 1)
        bad = (low & (np.abs(d) < margin)).any(0)
        a, b = d[:-1], d[1:]
        cut = a * b < 0
        k = np.where(cut, a / np.where(cut, a - b, 1), 0)
        zc = z[:-1] + (z[1:] - z[:-1]) * k
        return bad | (cut & (zc > 0) & (zc < s.h - 1)).any(0)

    def tuck(s, p, lift=0.0):
        """grains that would lie inside go to the bottom, out of sight. lift: how high the container itself stands right now.
        A fixed hiding height, or a zone wider than the walls, shows as a straight colored line along the wall."""
        q = np.array(p, float)
        q[:, 2] -= lift
        m = s.holds(q)
        q[m] = (0, 0, 2)
        q[:, 2] += lift
        return q


# ---- impacts, shared by picture, sound and checks
def mark(frame, kind, strength=1.0, pan=0.0, jolt=False, **more):
    """one impact: film frame (may be 48.5), kind (land, hit, snap ...), strength 0-1, pan -1 to 1 where it happens in the picture,
    jolt=True when the picture is meant to jump there"""
    return dict(frame=float(frame), kind=kind, strength=float(strength), pan=float(pan), jolt=bool(jolt), **more)


def marks_file(path=None):
    if path:
        return Path(path)
    from tvc_common import project_dir
    return project_dir() / "marks.json"


def save_marks(marks, path=None):
    f = marks_file(path)
    M = sorted(marks, key=lambda k: k["frame"])
    f.write_text(json.dumps(M, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"RESULT: {len(M)} impacts in {f.name}: " + ", ".join(f"{k['kind']} {k['frame']:g}" for k in M[:12]) + (" ..." if len(M) > 12 else ""))
    return M


_said = set()


def load_marks(kind=None, path=None):
    f = marks_file(path)
    M, q = json.loads(f.read_text(encoding="utf-8")) if f.exists() else [], f.parent / "motion.py"
    if M and q.exists() and q.stat().st_mtime > f.stat().st_mtime + 2 and f not in _said:
        _said.add(f)
        print("note: motion.py is newer than marks.json. If the timing changed, run it again: run_python.py motion.py", flush=True)
    return [k for k in M if kind is None or k["kind"] == kind]
