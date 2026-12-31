# SPDX-License-Identifier: GPL-3.0-or-later
"""Projection for photos whose cameras have been solved. Needs only numpy.
Axes, in mm: x to the right, y into the picture, z up, seen from the front photo (az = 0)."""
import json
from pathlib import Path

import numpy as np


class Cam:
    def __init__(s, d):
        s.R, s.t, s.f = np.array(d["R"]), np.array(d["t"]), d["f"]
        s.c, s.size, s.ortho = np.array(d["center"]), d["size"], d["model"] == "ortho"
        s.C = -s.R.T @ s.t          # camera position (for an orthographic photo just a point on the view axis)
        s.file = d.get("file")

    def proj(s, X):
        """3D points (mm) to pixels"""
        q = np.asarray(X, float) @ s.R.T + s.t
        z = 1 if s.ortho else q[..., 2:]
        return s.f * q[..., :2] / z + s.c

    def ray(s, uv):
        """pixels to (origin, direction) of rays in 3D"""
        uv = (np.asarray(uv, float) - s.c) / s.f
        one = np.ones(uv.shape[:-1] + (1,))
        if s.ortho:
            o = (np.concatenate([uv, 0 * one], -1) - s.t) @ s.R
            return o, np.broadcast_to(s.R[2], o.shape)
        return np.broadcast_to(s.C, uv.shape[:-1] + (3,)), np.concatenate([uv, one], -1) @ s.R

    def at_plane(s, uv, axis, value):
        """lift pixels onto the plane axis = value, e.g. at_plane(uv, 1, 0.0) is the plane y = 0"""
        o, d = s.ray(uv)
        return o + d * ((np.asarray(value, float) - o[..., axis]) / d[..., axis])[..., None]

    def blender_matrix(s, unit=0.001):
        """camera matrix for Blender, where the camera looks along its -Z"""
        M = np.eye(4)
        M[:3, 0], M[:3, 1], M[:3, 2] = s.R[0], -s.R[1], -s.R[2]
        M[:3, 3] = s.C * unit
        return M


def load(path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return {n: Cam(c) for n, c in d["cameras"].items()}, {n: np.array(v) for n, v in d["points"].items()}


def look(az, el, roll=0.0):
    """Camera direction: az 0 = front (camera at -y), 90 = from the right (+x), 180 = from behind; positive el = looking down.
    Returns the world-to-camera matrix: row 0 right, row 1 down, row 2 view direction."""
    a, e, r = np.radians([az, el, roll])
    d = np.array([np.sin(a) * np.cos(e), -np.cos(a) * np.cos(e), np.sin(e)])
    f = -d
    x = np.array([np.cos(a), np.sin(a), 0.0])       # still defined when looking straight down or up
    R = np.array([x, np.cross(f, x), f])
    c, k = np.cos(r), np.sin(r)
    return np.array([[c, -k, 0], [k, c, 0], [0, 0, 1]]) @ R


def triangulate(cams, uvs):
    """the 3D point closest to a set of rays, one ray per photo"""
    A, b = np.zeros((3, 3)), np.zeros(3)
    for c, uv in zip(cams, uvs):
        o, d = c.ray(np.asarray(uv, float))
        d = d / np.linalg.norm(d)
        P = np.eye(3) - np.outer(d, d)
        A += P
        b += P @ o
    return np.linalg.solve(A, b)


def dense(p, n=400):
    """resample a polyline to n points evenly spaced along its length"""
    p = np.asarray(p, float)
    L = np.r_[0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]
    t = np.linspace(0, L[-1], n)
    return np.stack([np.interp(t, L, p[:, i]) for i in range(p.shape[1])], -1)


def match_curves(cam_a, curve_a, cam_b, curve_b, axis, lo, hi, n=600):
    """The same contour drawn on two photos: for each point in photo a, find the depth along axis, within lo..hi, at which
    its projection lands on the contour of photo b. Returns (3D points, error in pixels)."""
    B = dense(curve_b, 1500)
    v = np.linspace(lo, hi, n)
    X, E = [], []
    for p in np.asarray(curve_a, float):
        q3 = cam_a.at_plane(np.repeat([p], n, 0), axis, v)
        d = np.linalg.norm(cam_b.proj(q3)[:, None] - B[None], axis=2).min(1)
        i = d.argmin()
        X.append(q3[i])
        E.append(d[i])
    return np.array(X), np.array(E)
