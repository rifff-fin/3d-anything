#!/usr/bin/env python3
"""photo_to_3d.py, part of 3d-anything (https://github.com/rifff-fin/3d-anything)

Turn ONE photo into a real 3D model (model.glb) and an interactive web viewer.
No 3D model, no API key, no GPU: the shape is rebuilt from the photo's silhouette.

    python3 photo_to_3d.py bottle.png --out out/bottle
    python3 photo_to_3d.py logo.png --mode extrude --out out/logo
    python3 photo_to_3d.py serum.jpg --back serum-back.jpg --height-cm 12 --out out/serum
    python3 photo_to_3d.py chair.glb --out out/chair          # present a real model

Modes (auto-picked, override with --mode):
    lathe    round things turned on an axis: bottles, jars, cans, cups, vases, candles
    slab     flat-fronted boxes: packaging, books, phones, cards, frames
    extrude  logos, icons, stickers, badges, flat illustrations (rounded edges)
    inflate  anything else: shoes, food, toys, bags, plants, people (soft "puffed" volume)

Output folder: model.glb, index.html, product-3d.js, cutout.png, poster.png, report.json

Needs Python 3.9+, Pillow and NumPy:  pip install pillow numpy
Optional: rembg (pip install rembg) for photos whose background is not plain.
"""

import argparse
import io
import json
import math
import os
import re
import shutil
import struct
import sys
import time

try:
    import numpy as np
    from PIL import Image, ImageFilter, ImageOps
except ImportError:  # pragma: no cover
    sys.stderr.write("3d-anything needs Pillow and NumPy. Install them with:\n"
                     "    pip install pillow numpy\n")
    sys.exit(2)

VERSION = "1.0.0"
THREE_VERSION = "0.187.0"
HERE = os.path.dirname(os.path.abspath(__file__))
ASSETS = os.path.normpath(os.path.join(HERE, "..", "assets"))

# Rotation limits the viewer uses for each mode (degrees). Photo-based shapes only
# know the front, so the viewer keeps the camera where the reconstruction is honest.
VIEW_LIMITS = {
    "lathe": (40, 12),
    "slab": (32, 12),
    "extrude": (38, 14),
    "inflate": (28, 10),
    "glb": (180, 25),
}

FINISHES = {
    # name: (roughness, metallic, clearcoat)
    "matte": (0.85, 0.0, 0.0),
    "satin": (0.55, 0.0, 0.0),
    "gloss": (0.32, 0.0, 0.55),
    "metal": (0.30, 0.55, 0.30),
}
AUTO_FINISH = {"lathe": "gloss", "slab": "satin", "extrude": "gloss", "inflate": "satin"}


class UserError(Exception):
    """A problem the person can fix (bad input, busy background, ...)."""


def log(msg):
    sys.stderr.write(msg + "\n")


# --------------------------------------------------------------------------- image in

def load_rgba(path, max_side):
    im = Image.open(path)
    im = ImageOps.exif_transpose(im)
    im = im.convert("RGBA")
    w, h = im.size
    scale = min(1.0, float(max_side) / max(w, h))
    if scale < 1.0:
        im = im.resize((max(1, round(w * scale)), max(1, round(h * scale))), Image.LANCZOS)
    return im


def _dilate4(m):
    out = m.copy()
    out[1:] |= m[:-1]
    out[:-1] |= m[1:]
    out[:, 1:] |= m[:, :-1]
    out[:, :-1] |= m[:, 1:]
    return out


def _erode4(m):
    return ~_dilate4(~m)


def _flood(seed, allowed):
    """Morphological reconstruction: grow `seed` inside `allowed` until it stops."""
    cur = seed & allowed
    while True:
        nxt = cur
        for _ in range(16):
            nxt = _dilate4(nxt) & allowed
        if np.array_equal(nxt, cur):
            return cur
        cur = nxt


def remove_plain_background(rgb, tol=None):
    """Cut the subject out of a plain (studio / single-colour) background.

    Background = pixels close to the border colour AND connected to the border, so
    a white label inside a product is kept even on a white backdrop.
    Returns (alpha float32 0..1, info dict) or raises UserError for busy backgrounds.
    """
    h, w, _ = rgb.shape
    b = max(2, min(h, w) // 200)
    border = np.concatenate([
        rgb[:b].reshape(-1, 3), rgb[-b:].reshape(-1, 3),
        rgb[:, :b].reshape(-1, 3), rgb[:, -b:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    spread = float(np.percentile(np.linalg.norm(border - bg, axis=1), 90))
    if spread > 38:
        raise UserError(
            "The background is not plain (border colour varies by %.0f). Give me a cut-out "
            "PNG with a transparent background (phone 'lift subject', remove.bg, Canva, "
            "Photoshop or `pip install rembg` all work), or a photo on a plain backdrop." % spread)
    if tol is None:
        tol = float(np.clip(spread * 2.5 + 14.0, 18.0, 60.0))
    dist = np.linalg.norm(rgb - bg, axis=2)
    cand = dist < tol
    seed = np.zeros_like(cand)
    seed[0, :] = seed[-1, :] = True
    seed[:, 0] = seed[:, -1] = True
    background = _flood(seed, cand)
    fg = ~background
    # drop specks of dust / noise, keep real thin parts
    opened = _dilate4(_dilate4(_erode4(_erode4(fg))))
    fg &= _dilate4(_dilate4(opened))
    alpha = np.asarray(Image.fromarray((fg * 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(0.8)), dtype=np.float32) / 255.0
    return alpha, {"method": "plain-background", "background_rgb": [round(float(c)) for c in bg],
                   "tolerance": round(tol, 1), "border_spread": round(spread, 1)}


def cut_out(im, bg_mode="auto", tol=None):
    arr = np.asarray(im, dtype=np.float32)
    rgb, alpha = arr[..., :3], arr[..., 3] / 255.0
    if bg_mode != "remove" and float((alpha < 0.98).mean()) > 0.005:
        return rgb, alpha, {"method": "alpha-channel"}
    try:
        a, info = remove_plain_background(rgb, tol)
        return rgb, a, info
    except UserError as busy:
        try:
            from rembg import remove  # optional dependency
        except ImportError:
            raise busy from None
        log("background is busy: using rembg")
        out = np.asarray(remove(im.convert("RGB")).convert("RGBA"), dtype=np.float32)
        return out[..., :3], out[..., 3] / 255.0, {"method": "rembg"}


def crop_to_subject(rgb, alpha):
    mask = alpha > 0.5
    if mask.sum() < 400:
        raise UserError("I could not find a subject in the photo (the cut-out is empty). "
                        "Use a photo where the product stands out from a plain background, "
                        "or pass a transparent PNG.")
    ys, xs = np.where(mask)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    h, w = mask.shape
    touches = bool(x0 == 0 or y0 == 0 or x1 == w - 1 or y1 == h - 1)
    pad = int(round(0.03 * max(x1 - x0, y1 - y0))) + 4
    x0c, x1c = max(0, x0 - pad), min(w, x1 + pad + 1)
    y0c, y1c = max(0, y0 - pad), min(h, y1 + pad + 1)
    rgb, alpha = rgb[y0c:y1c, x0c:x1c], alpha[y0c:y1c, x0c:x1c]
    # make sure there is transparent margin on every side so outlines close
    pl, pr = pad - (x0 - x0c), pad - (x1c - 1 - x1)
    pt, pb = pad - (y0 - y0c), pad - (y1c - 1 - y1)
    if max(pl, pr, pt, pb) > 0:
        widths = ((max(pt, 0), max(pb, 0)), (max(pl, 0), max(pr, 0)))
        alpha = np.pad(alpha, widths)
        rgb = np.pad(rgb, widths + ((0, 0),), mode="edge")
    return np.ascontiguousarray(rgb), np.ascontiguousarray(alpha), touches


def prepare_subject(path, bg_mode, bg_tol, tex_max, work_side=1024):
    """Find the subject on a small copy (fast), then crop it from the full-size photo.

    Returns rgb (float32 HxWx3), alpha (0..1), cut-out info and whether the subject
    touches the photo's edge. The crop's long side is at most tex_max pixels, so labels
    keep their detail even when the product fills only part of the photo.
    """
    full = load_rgba(path, 4096)
    work = full if max(full.size) <= work_side else load_rgba(path, work_side)
    rgb_w, alpha_w, info = cut_out(work, bg_mode, bg_tol)
    m = alpha_w > 0.5
    if m.sum() < 400:
        raise UserError("I could not find a subject in the photo (the cut-out is empty). "
                        "Use a photo where the product stands out from a plain background, "
                        "or pass a transparent PNG.")
    ys, xs = np.where(m)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
    hw, ww = m.shape
    touches = bool(x0 == 0 or y0 == 0 or x1 == ww - 1 or y1 == hw - 1)
    f = full.size[0] / float(work.size[0])
    # crop box in full-res pixels (1 work px of slack each side)
    fx0, fy0 = max(0, int((x0 - 1) * f)), max(0, int((y0 - 1) * f))
    fx1, fy1 = min(full.size[0], int((x1 + 2) * f) + 1), min(full.size[1], int((y1 + 2) * f) + 1)
    crop = full.crop((fx0, fy0, fx1, fy1))
    if info["method"] == "alpha-channel":
        crop_alpha = crop.getchannel("A")
    else:
        aw = Image.fromarray(np.clip(alpha_w * 255, 0, 255).astype(np.uint8), "L")
        crop_alpha = aw.resize(full.size, Image.BILINEAR).crop((fx0, fy0, fx1, fy1))
        if info["method"] == "rembg":
            crop = Image.fromarray(np.clip(rgb_w, 0, 255).astype(np.uint8), "RGB").resize(
                full.size, Image.LANCZOS).crop((fx0, fy0, fx1, fy1)).convert("RGBA")
    scale = min(1.0, float(tex_max) / max(crop.size))
    if scale < 1.0:
        size = (max(1, round(crop.size[0] * scale)), max(1, round(crop.size[1] * scale)))
        crop = crop.resize(size, Image.LANCZOS)
        crop_alpha = crop_alpha.resize(size, Image.LANCZOS)
    rgb = np.asarray(crop.convert("RGB"), dtype=np.float32)
    alpha = np.asarray(crop_alpha, dtype=np.float32) / 255.0
    rgb, alpha, _ = crop_to_subject(rgb, alpha)
    return rgb, alpha, info, touches


def bleed_colors(rgb, known, iters=16):
    """Spread subject colours outward so texture edges never show the old background."""
    rgb = rgb.copy()
    known = known.copy()
    for _ in range(iters):
        acc = np.zeros_like(rgb)
        cnt = np.zeros(known.shape, np.float32)
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            k = np.roll(known, (dy, dx), (0, 1))
            acc += np.roll(rgb, (dy, dx), (0, 1)) * k[..., None]
            cnt += k
        grow = (~known) & (cnt > 0)
        if not grow.any():
            break
        rgb[grow] = acc[grow] / cnt[grow][:, None]
        known |= grow
    if (~known).any():
        rgb[~known] = rgb[known].mean(axis=0)
    return rgb


# --------------------------------------------------------------------------- analysis

def analyse(rgb, alpha):
    m = alpha > 0.5
    h, w = m.shape
    ys, xs = np.where(m)
    x0, x1, y0, y1 = xs.min(), xs.max(), ys.min(), ys.max()
    obj_w, obj_h = x1 - x0 + 1, y1 - y0 + 1
    fill = float(m.sum()) / float(obj_w * obj_h)

    rows = np.where(m.any(axis=1))[0]
    left = m.argmax(axis=1)
    right = w - 1 - m[:, ::-1].argmax(axis=1)
    centers = (left[rows] + right[rows]) / 2.0
    widths = (right[rows] - left[rows] + 1).astype(np.float64)
    cx = float(np.median(centers))

    # mirror symmetry about the vertical axis through cx
    xi = np.arange(w)
    mx = np.clip(np.round(2 * cx - xi).astype(int), 0, w - 1)
    mirrored = m[:, mx]
    symmetry = float((m & mirrored).sum()) / float((m | mirrored).sum())

    runs = (np.diff(m[rows].astype(np.int8), axis=1) == 1).sum(axis=1) + m[rows, 0]
    single_span = float((runs <= 1).mean())

    # flat-colour artwork (logos, icons, illustrations) vs photographs
    q = (rgb[m].astype(np.int32) >> 4)
    keys = (q[:, 0] << 8) | (q[:, 1] << 4) | q[:, 2]
    counts = np.bincount(keys, minlength=4096)
    graphic = float(np.sort(counts)[-12:].sum()) / float(len(keys))

    # cylinders darken toward their left/right edges and have rounded top corners
    lum = rgb[..., 0] * 0.299 + rgb[..., 1] * 0.587 + rgb[..., 2] * 0.114
    edge_l, mid_l = [], []
    for r in rows[:: max(1, len(rows) // 120)]:
        lr, rr = left[r], right[r]
        span = rr - lr + 1
        if span < 12:
            continue
        e = max(1, int(span * 0.08))
        edge_l.append((lum[r, lr:lr + e].mean() + lum[r, rr - e + 1:rr + 1].mean()) / 2)
        mid_l.append(lum[r, lr + span // 4: rr - span // 4 + 1].mean())
    edge_ratio = float(np.median(np.array(edge_l) / np.maximum(np.array(mid_l), 1.0))) if edge_l else 1.0
    k = max(1, len(widths) // 30)
    corner_round = float(min(widths[:k].mean(), widths[-k:].mean()) / widths.max())

    return {
        "object_px": [int(obj_w), int(obj_h)],
        "axis_x": round(cx, 2),
        "fill": round(fill, 3),
        "symmetry": round(symmetry, 3),
        "single_span": round(single_span, 3),
        "graphic": round(graphic, 3),
        "edge_ratio": round(edge_ratio, 3),
        "corner_round": round(corner_round, 3),
        "aspect": round(obj_h / float(obj_w), 3),
    }


def pick_mode(a):
    if a["fill"] >= 0.93:
        if a["symmetry"] >= 0.9 and (a["edge_ratio"] < 0.86 or a["corner_round"] < 0.93):
            return "lathe", "box-shaped outline but shaded like a cylinder: lathe"
        return "slab", "fills %.0f%% of its box: flat-fronted, so slab" % (a["fill"] * 100)
    if a["graphic"] >= 0.82:
        return "extrude", "flat colours (%.0f%% of pixels in 12 tones): artwork, so extrude it" % (a["graphic"] * 100)
    if a["symmetry"] >= 0.92 and a["single_span"] >= 0.95:
        return "lathe", "mirror-symmetric (%.2f) with a clean profile: turned on a lathe" % a["symmetry"]
    return "inflate", "organic outline (symmetry %.2f, fill %.2f): inflate" % (a["symmetry"], a["fill"])


# --------------------------------------------------------------------------- helpers

def bilinear_grid(img, xs, ys):
    """Sample img (H,W) at the grid xs (n,) x ys (m,) -> (m, n)."""
    h, w = img.shape
    x = np.clip(xs, 0, w - 1.0)
    y = np.clip(ys, 0, h - 1.0)
    x0 = np.floor(x).astype(int)
    y0 = np.floor(y).astype(int)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    fx, fy = x - x0, (y - y0)[:, None]
    top = img[np.ix_(y0, x0)] * (1 - fx) + img[np.ix_(y0, x1)] * fx
    bot = img[np.ix_(y1, x0)] * (1 - fx) + img[np.ix_(y1, x1)] * fx
    return top * (1 - fy) + bot * fy


def bilinear_points(img, px, py):
    h, w = img.shape
    x = np.clip(px, 0, w - 1.0)
    y = np.clip(py, 0, h - 1.0)
    x0 = np.floor(x).astype(int)
    y0 = np.floor(y).astype(int)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    fx, fy = x - x0, y - y0
    return ((img[y0, x0] * (1 - fx) + img[y0, x1] * fx) * (1 - fy)
            + (img[y1, x0] * (1 - fx) + img[y1, x1] * fx) * fy)


def vertex_normals(pos, tris):
    p0, p1, p2 = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    n = np.zeros_like(pos)
    for k in range(3):
        np.add.at(n, tris[:, k], fn)
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    n = n / np.where(ln > 1e-12, ln, 1.0)
    n[ln[:, 0] <= 1e-12] = (0.0, 0.0, 1.0)
    return n.astype(np.float32)


def smooth1d(v, k):
    if k <= 1 or len(v) < k:
        return v
    pad = k // 2
    vp = np.pad(v, pad, mode="edge")
    return np.convolve(vp, np.ones(k) / k, mode="valid")


def median1d(v, k):
    if k <= 1 or len(v) < k:
        return v
    pad = k // 2
    vp = np.pad(v, pad, mode="edge")
    win = np.lib.stride_tricks.sliding_window_view(vp, k)
    return np.median(win, axis=1)


# --------------------------------------------------------------------------- lathe

def build_lathe(rgb_tex, alpha, a, s, ybot, back_tex=None, segments=96, max_rows=150):
    """Revolve the silhouette's half-width profile around a vertical axis.

    Texture atlas = [front photo | back strip]. The front hemisphere is projected
    from the photo, so it matches it exactly; the back strip is either a second
    photo or a seamless wrap made from each row's edge and body colours.
    """
    h, w = alpha.shape
    m = alpha > 0.5
    rows = np.where(m.any(axis=1))[0]
    top, bot = int(rows[0]), int(rows[-1])
    cx = a["axis_x"]

    k = int(min(max_rows, bot - top + 1))
    pys = np.linspace(top + 0.5, bot + 0.5, k)
    half = np.zeros(k)
    for i, py in enumerate(pys):
        r = int(min(bot, max(top, round(py - 0.5))))
        idx = np.where(alpha[r] > 0.5)[0]
        if len(idx):
            # sub-pixel edges from the soft alpha
            l, rr = idx[0], idx[-1]
            al = alpha[r, l - 1] if l > 0 else 0.0
            ar = alpha[r, rr + 1] if rr + 1 < w else 0.0
            half[i] = max(0.5, (rr - l + 1 + al + ar) / 2.0)
    half = smooth1d(median1d(half, 5), 3)

    # bottom -> top
    pys, half = pys[::-1], half[::-1]
    Y = (ybot - pys) * s
    R = half * s
    dR = np.gradient(R)
    dY = np.gradient(Y)
    nl = np.hypot(dR, dY) + 1e-12
    n_r, n_y = dY / nl, -dR / nl

    S = segments // 2
    pos, nor, uv, idx = [], [], [], []
    base = 0
    for side in ("front", "back"):
        th = np.linspace(-math.pi / 2, math.pi / 2, S + 1) if side == "front" else \
            np.linspace(math.pi / 2, 3 * math.pi / 2, S + 1)
        st, ct = np.sin(th), np.cos(th)
        P = np.stack([R[:, None] * st[None, :], np.repeat(Y[:, None], S + 1, 1), R[:, None] * ct[None, :]], -1)
        N = np.stack([n_r[:, None] * st[None, :], np.repeat(n_y[:, None], S + 1, 1), n_r[:, None] * ct[None, :]], -1)
        if side == "front":
            U = (cx + half[:, None] * st[None, :]) / w * 0.5
        elif back_tex is not None:
            U = 0.5 + (cx - half[:, None] * st[None, :]) / w * 0.5
        else:
            U = np.repeat((0.5 + 0.5 * (np.arange(S + 1) / S))[None, :], k, 0)
        V = np.repeat((pys / h)[:, None], S + 1, 1)
        pos.append(P.reshape(-1, 3))
        nor.append(N.reshape(-1, 3))
        uv.append(np.stack([np.clip(U, 0, 1), V], -1).reshape(-1, 2))
        for i in range(k - 1):
            for j in range(S):
                v00 = base + i * (S + 1) + j
                v01 = v00 + 1
                v10 = v00 + (S + 1)
                v11 = v10 + 1
                # profile goes up, theta goes counter-clockwise seen from above
                idx += [v00, v01, v11, v00, v11, v10]
        base += k * (S + 1)

    # caps (flat discs, solid colour from the back strip's centre column)
    for end, yy, rr, ny_, prow in (("bottom", Y[0], R[0], -1.0, pys[0]), ("top", Y[-1], R[-1], 1.0, pys[-1])):
        if rr < 1e-6:
            continue
        th = np.linspace(0, 2 * math.pi, segments + 1)
        ring = np.stack([rr * np.sin(th), np.full_like(th, yy), rr * np.cos(th)], -1)
        P = np.vstack([[0.0, yy, 0.0], ring])
        pos.append(P)
        nor.append(np.tile([0.0, ny_, 0.0], (len(P), 1)))
        if back_tex is None:
            cap_uv = np.tile([0.75, prow / h], (len(P), 1))
        else:
            cap_uv = np.tile([cx / w * 0.5, prow / h], (len(P), 1))
        uv.append(cap_uv)
        c = base
        for j in range(segments):
            a1, a2 = c + 1 + j, c + 2 + j
            idx += [c, a1, a2] if ny_ > 0 else [c, a2, a1]
        base += len(P)

    pos = np.vstack(pos).astype(np.float32)
    nor = np.vstack(nor).astype(np.float32)
    nor /= np.linalg.norm(nor, axis=1, keepdims=True) + 1e-12
    uv = np.vstack(uv).astype(np.float32)
    tris = np.array(idx, dtype=np.uint32).reshape(-1, 3)
    tris = fix_winding(pos, nor, tris)

    # atlas
    front = rgb_tex
    if back_tex is None:
        back = lathe_back_strip(rgb_tex, alpha)
    else:
        back = back_tex
    atlas = np.concatenate([front, back], axis=1)
    return [{"pos": pos, "nor": nor, "uv": uv, "tris": tris, "material": 0}], atlas


def lathe_back_strip(rgb, alpha):
    """Seamless back for a lathe: each row fades from its edge colour to its body colour."""
    h, w, _ = rgb.shape
    m = alpha > 0.5
    out = np.zeros_like(rgb)
    valid = np.zeros(h, bool)
    t = np.linspace(0.0, 1.0, w)
    wr = np.clip(1.0 - t / 0.35, 0, 1) ** 1.5       # weight of the right edge colour
    wl = np.clip((t - 0.65) / 0.35, 0, 1) ** 1.5    # weight of the left edge colour
    wb = 1.0 - wr - wl
    for r in range(h):
        idx = np.where(m[r])[0]
        if len(idx) < 4:
            continue
        l, rr = idx[0], idx[-1]
        e = max(1, (rr - l) // 25)
        cl = rgb[r, l + 1:l + 1 + e].mean(axis=0)
        cr = rgb[r, rr - e:rr].mean(axis=0)
        body = np.median(rgb[r, l + (rr - l) // 5: rr - (rr - l) // 5 + 1], axis=0)
        out[r] = wr[:, None] * cr + wl[:, None] * cl + wb[:, None] * body
        valid[r] = True
    if valid.any():
        vi = np.where(valid)[0]
        for r in range(h):
            if not valid[r]:
                out[r] = out[vi[np.argmin(np.abs(vi - r))]]
    out = np.asarray(Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).filter(
        ImageFilter.GaussianBlur(1.2)), dtype=np.float32)
    return out


def fix_winding(pos, nor, tris):
    """Make every triangle face the way its vertex normals point (outward)."""
    p0, p1, p2 = pos[tris[:, 0]], pos[tris[:, 1]], pos[tris[:, 2]]
    fn = np.cross(p1 - p0, p2 - p0)
    vn = nor[tris[:, 0]] + nor[tris[:, 1]] + nor[tris[:, 2]]
    flip = (fn * vn).sum(1) < 0
    tris = tris.copy()
    tris[flip] = tris[flip][:, [0, 2, 1]]
    return tris


# --------------------------------------------------------------------------- height fields

def march(V, g):
    """Marching squares on grid V (inside where V >= 0.5).

    Returns vertex 2D positions (pixels), polygons (lists of vertex ids, in the
    cell walk order) and contour segments (pairs of vertex ids).
    """
    ny, nx = V.shape
    inside = V >= 0.5
    ids = {}
    pts = []
    on_contour = []

    def vid(key, xy, contour):
        i = ids.get(key)
        if i is None:
            i = len(pts)
            ids[key] = i
            pts.append(xy)
            on_contour.append(contour)
        return i

    def corner(i, j):
        return vid(("c", i, j), (i * g, j * g), False)

    def edge(a, b):
        (i0, j0), (i1, j1) = a, b
        va, vb = V[j0, i0], V[j1, i1]
        t = (0.5 - va) / (vb - va) if vb != va else 0.5
        t = min(max(t, 0.0), 1.0)
        key = ("e",) + (a + b if a < b else b + a)
        return vid(key, ((i0 + t * (i1 - i0)) * g, (j0 + t * (j1 - j0)) * g), True)

    polys, segs = [], []
    js, is_ = np.where(inside[:-1, :-1] | inside[1:, :-1] | inside[:-1, 1:] | inside[1:, 1:])
    for j, i in zip(js.tolist(), is_.tolist()):
        cs = ((i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1))
        ins = [bool(inside[c[1], c[0]]) for c in cs]
        n = sum(ins)
        if n == 4:
            polys.append([corner(*cs[0]), corner(*cs[1]), corner(*cs[2]), corner(*cs[3])])
            continue
        if n == 2 and ins[0] == ins[2]:
            centre = (V[j, i] + V[j, i + 1] + V[j + 1, i + 1] + V[j + 1, i]) / 4.0
            if centre < 0.5:  # two separate corners
                for k in range(4):
                    if ins[k]:
                        prev_, next_ = (k - 1) % 4, (k + 1) % 4
                        c0 = corner(*cs[k])
                        e_next = edge(cs[k], cs[next_])
                        e_prev = edge(cs[prev_], cs[k])
                        polys.append([c0, e_next, e_prev])
                        segs.append((e_next, e_prev))
                continue
        seq = []
        for k in range(4):
            a, b = k, (k + 1) % 4
            if ins[a]:
                seq.append(corner(*cs[a]))
            if ins[a] != ins[b]:
                seq.append(edge(cs[a], cs[b]))
        polys.append(seq)
        L = len(seq)
        for q in range(L):
            u, v = seq[q], seq[(q + 1) % L]
            if on_contour[u] and on_contour[v]:
                segs.append((u, v))
    return np.array(pts, dtype=np.float64), polys, segs, np.array(on_contour, bool)


def contour_distance(points, contour_pts, chunk=2048):
    """Distance (pixels) from each point to the nearest contour sample."""
    out = np.empty(len(points), np.float64)
    B = contour_pts.astype(np.float32)
    for s in range(0, len(points), chunk):
        P = points[s:s + chunk].astype(np.float32)
        d2 = ((P[:, None, :] - B[None, :, :]) ** 2).sum(-1)
        out[s:s + chunk] = np.sqrt(d2.min(axis=1))
    return out


def build_heightfield(rgb_tex, alpha, mode, a, s, ybot, depth, bevel, relief=0.0,
                      back="mirror", back_tex=None, detail=150):
    h, w = alpha.shape
    g = max(w, h) / float(detail)
    nx = int(math.ceil((w - 1) / g)) + 1
    ny = int(math.ceil((h - 1) / g)) + 1
    V = bilinear_grid(alpha, np.arange(nx) * g, np.arange(ny) * g)
    V[0, :] = V[-1, :] = V[:, 0] = V[:, -1] = 0.0
    pts, polys, segs, on_c = march(V, g)
    if not polys:
        raise UserError("The cut-out is too thin to build a surface from.")

    # triangles in walk order (clockwise as seen from the front); flipped later
    tri = []
    for p in polys:
        for q in range(1, len(p) - 1):
            tri.append((p[0], p[q], p[q + 1]))
    tri = np.array(tri, dtype=np.int64)

    # distance to outline: densify contour segments a little for smooth bevels
    seg = np.array(segs, dtype=np.int64)
    A, B = pts[seg[:, 0]], pts[seg[:, 1]]
    samples = [A, (2 * A + B) / 3, (A + 2 * B) / 3]
    contour_pts = np.vstack(samples)
    dist = contour_distance(pts, contour_pts)
    dist[on_c] = 0.0

    obj_w, obj_h = a["object_px"]
    short = float(min(obj_w, obj_h))
    T = depth * short  # full thickness, pixels

    if mode == "inflate":
        dref = max(np.percentile(dist[~on_c], 98) if (~on_c).any() else 1.0, 1.0)
        t = np.clip(dist / (dref * 0.9), 0.0, 1.0)
        prof = np.sqrt(1.0 - (1.0 - t) ** 2)
        zf = 0.5 * T * prof
        zb = -0.5 * T * prof * 0.85
    elif mode == "extrude":
        b = max(bevel * short, 1.5 * g)
        t = np.clip(dist / b, 0.0, 1.0)
        prof = np.sqrt(1.0 - (1.0 - t) ** 2)
        zf = 0.5 * T * prof
        zb = -zf
    else:  # slab: flat faces + walls
        zf = np.full(len(pts), 0.5 * T)
        zb = -zf

    if relief and mode == "inflate":
        lum = rgb_tex @ np.array([0.299, 0.587, 0.114], np.float32)
        blur = np.asarray(Image.fromarray(np.clip(lum, 0, 255).astype(np.uint8)).filter(
            ImageFilter.GaussianBlur(max(2.0, g * 1.5))), dtype=np.float32)
        hp = (lum - blur) / 255.0
        zf = zf + relief * short * bilinear_points(hp, pts[:, 0], pts[:, 1]) * np.clip(dist / (2 * g), 0, 1)

    cx = (np.where((alpha > 0.5).any(0))[0][[0, -1]].mean())
    X = (pts[:, 0] - cx) * s
    Yw = (ybot - pts[:, 1]) * s
    uv = np.stack([pts[:, 0] / w, pts[:, 1] / h], -1).astype(np.float32)

    nv = len(pts)
    if mode == "slab":
        front_pos = np.stack([X, Yw, zf * s], -1)
        back_pos = np.stack([X, Yw, zb * s], -1)
        pos = np.vstack([front_pos, back_pos])
        tris = np.vstack([tri[:, [0, 2, 1]], tri + nv])
        uvs = np.vstack([uv, uv])
        nor = np.zeros_like(pos)
        nor[:nv, 2] = 1.0
        nor[nv:, 2] = -1.0
        # walls along the outline (hard edges)
        wp, wn, wu, wt = [], [], [], []
        for (i0, i1) in segs:
            p0, p1 = pts[i0], pts[i1]
            d = p1 - p0
            # segments follow the marching-squares walk, which keeps the inside on the
            # left (image coords), so the right-hand normal always points outward
            nrm = np.array([d[1], -d[0]])
            ln = np.hypot(*nrm)
            if ln < 1e-9:
                continue
            nrm /= ln
            nw = np.array([nrm[0], -nrm[1], 0.0])  # image y down -> world y up
            base = len(wp)
            for (p, z) in ((p0, zf[i0]), (p1, zf[i1]), (p1, zb[i1]), (p0, zb[i0])):
                wp.append(((p[0] - cx) * s, (ybot - p[1]) * s, z * s))
                wn.append(nw)
                wu.append((p[0] / w, p[1] / h))
            wt += [(base, base + 1, base + 2), (base, base + 2, base + 3)]
        off = len(pos)
        pos = np.vstack([pos, np.array(wp)])
        nor = np.vstack([nor, np.array(wn)])
        uvs = np.vstack([uvs, np.array(wu)])
        tris = np.vstack([tris, np.array(wt) + off])
        pos, nor = pos.astype(np.float32), nor.astype(np.float32)
        tris = fix_winding(pos, nor, tris.astype(np.uint32))
        front_count = len(tri)
    else:
        # front and back share the outline vertices so the rim is smooth and closed
        back_ids = np.arange(nv) + nv
        back_ids[on_c] = np.where(on_c)[0]
        pos = np.vstack([np.stack([X, Yw, zf * s], -1), np.stack([X, Yw, zb * s], -1)])
        tris = np.vstack([tri[:, [0, 2, 1]], back_ids[tri]])
        uvs = np.vstack([uv, uv])
        used = np.unique(tris)
        remap = np.full(len(pos), -1, np.int64)
        remap[used] = np.arange(len(used))
        pos, uvs, tris = pos[used], uvs[used], remap[tris]
        pos = pos.astype(np.float32)
        nor = vertex_normals(pos, tris)
        front_count = len(tri)
        # front faces must point +z
        tris = tris.astype(np.uint32)

    pos = pos.astype(np.float32)
    nor = nor.astype(np.float32)
    uvs = uvs.astype(np.float32)
    front = {"pos": pos, "nor": nor, "uv": uvs, "tris": tris[:front_count], "material": 0}
    back_t = tris[front_count:]
    prims = [front]
    if back == "solid":
        prims.append({"pos": pos, "nor": nor, "uv": uvs, "tris": back_t, "material": 1})
    elif back_tex is not None:
        # seen from behind, the object's right side shows on the photo's left
        buv = uvs.copy()
        buv[:, 0] = (2.0 * cx - buv[:, 0] * w) / w
        prims.append({"pos": pos, "nor": nor, "uv": buv, "tris": back_t, "material": 2})
    else:
        front["tris"] = tris
    return prims


# --------------------------------------------------------------------------- GLB writer

class GLB:
    def __init__(self, generator):
        self.bin = bytearray()
        self.j = {"asset": {"version": "2.0", "generator": generator},
                  "scene": 0, "scenes": [{"nodes": [0]}], "nodes": [], "meshes": [],
                  "materials": [], "textures": [], "images": [], "samplers": [],
                  "accessors": [], "bufferViews": [], "buffers": []}
        self.ext_used = set()
        self._acc_cache = {}

    def _view(self, data, target=None):
        while len(self.bin) % 4:
            self.bin.append(0)
        off = len(self.bin)
        self.bin += data
        v = {"buffer": 0, "byteOffset": off, "byteLength": len(data)}
        if target:
            v["target"] = target
        self.j["bufferViews"].append(v)
        return len(self.j["bufferViews"]) - 1

    def accessor(self, arr, kind, minmax=False, target=34962, share=False):
        key = (id(arr), kind)
        if share and key in self._acc_cache:
            return self._acc_cache[key][0]
        arr = np.ascontiguousarray(arr)
        if arr.dtype == np.float32:
            ctype = 5126
        elif arr.dtype == np.uint16:
            ctype = 5123
        elif arr.dtype == np.uint32:
            ctype = 5125
        else:
            raise ValueError(arr.dtype)
        view = self._view(arr.tobytes(), target)
        acc = {"bufferView": view, "componentType": ctype, "count": int(arr.shape[0]), "type": kind}
        if minmax:
            acc["min"] = [float(x) for x in arr.min(axis=0)]
            acc["max"] = [float(x) for x in arr.max(axis=0)]
        self.j["accessors"].append(acc)
        i = len(self.j["accessors"]) - 1
        if share:
            self._acc_cache[key] = (i, arr)  # keep arr alive so its id is not reused
        return i

    def texture(self, img_bytes, mime):
        if not self.j["samplers"]:
            self.j["samplers"].append({"magFilter": 9729, "minFilter": 9987, "wrapS": 33071, "wrapT": 33071})
        view = self._view(img_bytes)
        self.j["images"].append({"bufferView": view, "mimeType": mime})
        self.j["textures"].append({"sampler": 0, "source": len(self.j["images"]) - 1})
        return len(self.j["textures"]) - 1

    def material(self, name, tex=None, color=(1, 1, 1), finish="satin"):
        rough, metal, coat = FINISHES[finish]
        pbr = {"baseColorFactor": [float(color[0]), float(color[1]), float(color[2]), 1.0],
               "metallicFactor": metal, "roughnessFactor": rough}
        if tex is not None:
            pbr["baseColorTexture"] = {"index": tex}
        m = {"name": name, "pbrMetallicRoughness": pbr}
        if coat > 0:
            m["extensions"] = {"KHR_materials_clearcoat": {"clearcoatFactor": coat,
                                                           "clearcoatRoughnessFactor": 0.12}}
            self.ext_used.add("KHR_materials_clearcoat")
        self.j["materials"].append(m)
        return len(self.j["materials"]) - 1

    def mesh(self, name, prims):
        out = []
        for p in prims:
            nv = len(p["pos"])
            idx = p["tris"].reshape(-1)
            idx = idx.astype(np.uint16) if nv < 65535 else idx.astype(np.uint32)
            out.append({
                "attributes": {
                    "POSITION": self.accessor(p["pos"], "VEC3", minmax=True, share=True),
                    "NORMAL": self.accessor(p["nor"], "VEC3", share=True),
                    "TEXCOORD_0": self.accessor(p["uv"], "VEC2", share=True),
                },
                "indices": self.accessor(idx, "SCALAR", target=34963),
                "material": p["material"],
            })
        self.j["meshes"].append({"name": name, "primitives": out})
        self.j["nodes"].append({"name": name, "mesh": len(self.j["meshes"]) - 1})

    def write(self, path):
        j = dict(self.j)
        if self.ext_used:
            j["extensionsUsed"] = sorted(self.ext_used)
        for k in ("textures", "images", "samplers"):
            if not j[k]:
                del j[k]
        while len(self.bin) % 4:
            self.bin.append(0)
        j["buffers"] = [{"byteLength": len(self.bin)}]
        js = json.dumps(j, separators=(",", ":")).encode("utf-8")
        js += b" " * ((4 - len(js) % 4) % 4)
        total = 12 + 8 + len(js) + 8 + len(self.bin)
        with open(path, "wb") as f:
            f.write(struct.pack("<4sII", b"glTF", 2, total))
            f.write(struct.pack("<I4s", len(js), b"JSON"))
            f.write(js)
            f.write(struct.pack("<I4s", len(self.bin), b"BIN\x00"))
            f.write(self.bin)
        return total


def pot(n, cap=2048):
    return int(min(cap, 2 ** max(0, round(math.log2(max(1, n))))))


def encode_texture(rgb, graphic, quality=88, power_of_two=True):
    im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")
    if power_of_two:  # UVs are 0..1, so resizing never moves the mapping
        size = (pot(im.width), pot(im.height))
        if size != im.size:
            im = im.resize(size, Image.LANCZOS)
    buf = io.BytesIO()
    if graphic:
        im.save(buf, "PNG", optimize=False)
        return buf.getvalue(), "image/png"
    im.save(buf, "JPEG", quality=quality, subsampling=0 if quality >= 90 else 2, optimize=True)
    return buf.getvalue(), "image/jpeg"


# --------------------------------------------------------------------------- page

def slug_title(path):
    base = os.path.splitext(os.path.basename(path))[0]
    base = re.sub(r"[-_]+", " ", base).strip()
    return base[:1].upper() + base[1:] if base else "Product"


def write_page(out, title, alt, preset, mode, yaw, pitch, poster, background, aspect=0.8):
    with open(os.path.join(ASSETS, "page.html"), encoding="utf-8") as f:
        html = f.read()
    if poster:
        html = html.replace("<!--PRELOAD-->", '<link rel="preload" as="image" href="%s">' % poster)
    else:
        html = html.replace("<!--PRELOAD-->\n", "")
    if background and background != "auto":
        css = "transparent" if background == "none" else background
        html = html.replace("/*BACKGROUND*/", "body { --bg: %s; }" % css.replace("<", ""))
    rep = {
        "{{TITLE}}": html_escape(title),
        "{{ALT}}": html_escape(alt),
        "{{PRESET}}": preset,
        "{{MODE}}": mode,
        "{{YAW}}": str(yaw),
        "{{PITCH}}": str(pitch),
        "{{POSTER}}": poster,
        "{{THREE}}": THREE_VERSION,
        "{{ASPECT}}": "%.3f" % aspect,
    }
    for k, v in rep.items():
        html = html.replace(k, v)
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    shutil.copyfile(os.path.join(ASSETS, "product-3d.js"), os.path.join(out, "product-3d.js"))


def write_poster(cut_im, alpha, aspect, path, fill=0.82):
    """Place the cut-out on a canvas with the viewer's aspect and framing."""
    ys, xs = np.where(alpha > 0.5)
    obj = cut_im.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    ow, oh = obj.size
    ch = oh / fill
    cw = ch * aspect
    if ow > fill * cw:
        cw = ow / fill
        ch = cw / aspect
    canvas = Image.new("RGBA", (int(round(cw)), int(round(ch))), (0, 0, 0, 0))
    canvas.paste(obj, (int(round((cw - ow) / 2)), int(round((ch - oh) / 2))))
    canvas.save(path)


def html_escape(s):
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;"))


# --------------------------------------------------------------------------- main

def prepare_back(path, front_alpha, max_side, bg_tol):
    """Cut out a back photo and fit it onto the front's canvas (same object box)."""
    rgb, alpha, _, _ = prepare_subject(path, "auto", bg_tol, max(front_alpha.shape))
    m = alpha > 0.5
    ys, xs = np.where(m)
    rgb = rgb[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    alpha_b = alpha[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    fm = front_alpha > 0.5
    fy, fx = np.where(fm)
    bw, bh = fx.max() - fx.min() + 1, fy.max() - fy.min() + 1
    rgb_r = np.asarray(Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8)).resize((int(bw), int(bh)), Image.LANCZOS), np.float32)
    al_r = np.asarray(Image.fromarray((alpha_b * 255).astype(np.uint8)).resize((int(bw), int(bh)), Image.LANCZOS), np.float32) / 255
    h, w = front_alpha.shape
    canvas = np.zeros((h, w, 3), np.float32)
    known = np.zeros((h, w), bool)
    canvas[fy.min():fy.min() + bh, fx.min():fx.min() + bw] = rgb_r
    known[fy.min():fy.min() + bh, fx.min():fx.min() + bw] = al_r > 0.9
    return bleed_colors(canvas, known)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Turn one photo into a 3D model (GLB) and a web viewer.")
    ap.add_argument("input", help="photo (png/jpg/webp) or a .glb model to present")
    ap.add_argument("--out", default=None, help="output folder (default: ./3d-<name>)")
    ap.add_argument("--mode", default="auto", choices=["auto", "lathe", "slab", "extrude", "inflate"])
    ap.add_argument("--back", default=None, help="photo of the back (lathe/slab/extrude/inflate)")
    ap.add_argument("--back-style", default="auto", choices=["auto", "mirror", "solid"],
                    help="what the back shows when there is no back photo")
    ap.add_argument("--height-cm", type=float, default=None, help="real height, for true AR scale")
    ap.add_argument("--depth", type=float, default=None, help="thickness as a fraction of the short side")
    ap.add_argument("--bevel", type=float, default=0.035, help="extrude edge roundness (fraction of short side)")
    ap.add_argument("--relief", type=float, default=0.0, help="inflate: emboss photo detail (0-0.06)")
    ap.add_argument("--finish", default="auto", choices=["auto"] + list(FINISHES))
    ap.add_argument("--preset", default="studio", choices=["studio", "warm", "night", "mono"])
    ap.add_argument("--detail", type=int, default=None,
                    help="mesh grid cells across the long side (default: inflate 150, extrude 200, slab 70)")
    ap.add_argument("--max-size", type=int, default=1536, help="long side of the subject's texture, px")
    ap.add_argument("--bg", default="auto", choices=["auto", "remove"],
                    help="'remove' ignores the alpha channel and removes a plain background")
    ap.add_argument("--bg-tol", type=float, default=None, help="background colour tolerance (18-80)")
    ap.add_argument("--title", default=None)
    ap.add_argument("--alt", default=None, help="accessible description of the object")
    ap.add_argument("--background", default="auto", help="page background CSS (or 'none')")
    ap.add_argument("--no-page", action="store_true", help="only write model.glb + report")
    ap.add_argument("--no-pot", action="store_true", help="keep the texture's own size (no power-of-two resize)")
    args = ap.parse_args(argv)

    t0 = time.time()
    src = args.input
    if not os.path.exists(src):
        raise UserError("Input not found: %s" % src)
    name = os.path.splitext(os.path.basename(src))[0]
    out = args.out or os.path.join(os.getcwd(), "3d-" + re.sub(r"[^a-zA-Z0-9_-]+", "-", name))
    os.makedirs(out, exist_ok=True)
    title = args.title or slug_title(src)
    alt = args.alt or ("3D view of " + title)
    warnings = []

    if src.lower().endswith(".glb"):
        shutil.copyfile(src, os.path.join(out, "model.glb"))
        yaw, pitch = VIEW_LIMITS["glb"]
        if not args.no_page:
            write_page(out, title, alt, args.preset, "glb", yaw, pitch, "", args.background, 1.0)
        report = {"tool": "3d-anything " + VERSION, "input": os.path.abspath(src), "mode": "glb",
                  "why": "input is already a 3D model", "files": sorted(os.listdir(out)),
                  "glb_bytes": os.path.getsize(os.path.join(out, "model.glb")),
                  "next": "python3 %s %s   # screenshots + poster" % (os.path.join(HERE, "shoot.py"), out)}
        with open(os.path.join(out, "report.json"), "w") as f:
            json.dump(report, f, indent=2)
        print(json.dumps(report, indent=2))
        return 0
    if src.lower().endswith(".gltf"):
        raise UserError("Pack the .gltf into a single .glb first, e.g.  npx @gltf-transform/cli copy in.gltf model.glb")

    rgb, alpha, cut_info, touches = prepare_subject(src, args.bg, args.bg_tol, args.max_size)
    if touches:
        warnings.append("The subject touches the photo's edge, so part of it may be cut off. "
                        "Use a photo with some space around the object.")

    a = analyse(rgb, alpha)
    if args.mode == "auto":
        mode, why = pick_mode(a)
    else:
        mode, why = args.mode, "chosen with --mode"
    if a["object_px"][1] < 160:
        warnings.append("The subject is small (%d px tall); expect a soft texture." % a["object_px"][1])

    graphic = a["graphic"] >= 0.82
    tex = bleed_colors(rgb, alpha > 0.9)
    m = alpha > 0.5
    rows = np.where(m.any(axis=1))[0]
    ybot = rows[-1] + 1.0
    obj_h_px = rows[-1] - rows[0] + 1
    height_cm = args.height_cm or 20.0
    if not args.height_cm:
        warnings.append("Real size unknown: assumed 20 cm tall. Pass --height-cm for true AR scale.")
    s = (height_cm / 100.0) / obj_h_px  # metres per pixel

    back_tex = prepare_back(args.back, alpha, 4096, args.bg_tol) if args.back else None
    back_style = args.back_style
    if back_style == "auto":
        back_style = "mirror"

    finish = AUTO_FINISH[mode] if args.finish == "auto" else args.finish
    if mode == "lathe":
        prims, atlas = build_lathe(tex, alpha, a, s, ybot, back_tex=back_tex)
        tex_img = atlas
    else:
        depth = args.depth if args.depth is not None else {"inflate": 0.42, "extrude": 0.10, "slab": 0.16}[mode]
        detail = args.detail or {"slab": 70, "extrude": 200, "inflate": 150}[mode]  # flat faces need few cells
        prims = build_heightfield(tex, alpha, mode, a, s, ybot, depth, args.bevel, args.relief,
                                  back=back_style, back_tex=back_tex, detail=detail)
        tex_img = tex

    glb = GLB("3d-anything %s (github.com/rifff-fin/3d-anything)" % VERSION)
    used = sorted({p["material"] for p in prims})
    slot = {}
    for mid in used:  # only write materials that a primitive uses
        if mid == 0:
            data, mime = encode_texture(tex_img, graphic, power_of_two=not args.no_pot)
            slot[0] = glb.material("photo", tex=glb.texture(data, mime), finish=finish)
        elif mid == 1:
            body = np.median(tex[m], axis=0) / 255.0
            slot[1] = glb.material("back", color=[float(c) ** 2.2 * 0.8 for c in body], finish=finish)
        elif mid == 2:
            data_b, mime_b = encode_texture(back_tex, graphic, power_of_two=not args.no_pot)
            slot[2] = glb.material("back-photo", tex=glb.texture(data_b, mime_b), finish=finish)
    for p in prims:
        p["material"] = slot[p["material"]]
    glb.mesh(title, prims)
    glb_path = os.path.join(out, "model.glb")
    nbytes = glb.write(glb_path)

    # cut-out, and a poster framed like the viewer until shoot.py renders a real one
    cut = np.dstack([np.clip(rgb, 0, 255), np.clip(alpha * 255, 0, 255)]).astype(np.uint8)
    cut_im = Image.fromarray(cut, "RGBA")
    cut_im.save(os.path.join(out, "cutout.png"))
    ow, oh = a["object_px"]
    aspect = float(np.clip(ow / float(oh) * 1.18, 0.62, 1.7))
    write_poster(cut_im, alpha, aspect, os.path.join(out, "poster.png"))

    yaw, pitch = VIEW_LIMITS[mode]
    if back_tex is not None:
        yaw = 180
    if not args.no_page:
        write_page(out, title, alt, args.preset, mode, yaw, pitch, "poster.png", args.background, aspect)

    tris = int(sum(len(p["tris"]) for p in prims))
    verts = int(sum(len(p) for p in {id(q["pos"]): q["pos"] for q in prims}.values()))
    obj_w_cm = a["object_px"][0] * s * 100
    if nbytes > 3_000_000:
        warnings.append("model.glb is %.1f MB; lower --detail or --max-size for faster pages." % (nbytes / 1e6))
    report = {
        "tool": "3d-anything " + VERSION,
        "input": os.path.abspath(src),
        "mode": mode,
        "why": why,
        "finish": finish,
        "cutout": cut_info,
        "analysis": a,
        "size_cm": {"height": round(height_cm, 1), "width": round(obj_w_cm, 1)},
        "viewer": {"yaw_limit": yaw, "pitch_limit": pitch, "preset": args.preset},
        "triangles": tris,
        "vertices": verts,
        "texture": {"size": ([int(tex_img.shape[1]), int(tex_img.shape[0])] if args.no_pot
                             else [pot(tex_img.shape[1]), pot(tex_img.shape[0])]),
                    "format": "image/png" if graphic else "image/jpeg"},
        "glb_bytes": nbytes,
        "files": sorted(os.listdir(out)),
        "warnings": warnings,
        "seconds": round(time.time() - t0, 2),
        "next": "python3 %s %s   # render it, check it, make the poster" % (os.path.join(HERE, "shoot.py"), out),
    }
    with open(os.path.join(out, "report.json"), "w") as f:
        json.dump(report, f, indent=2)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except UserError as e:
        log("3d-anything: " + str(e))
        sys.exit(1)
