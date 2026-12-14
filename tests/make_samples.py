#!/usr/bin/env python3
"""Draw the sample "product photos" used by the tests and the README demos.

Everything is drawn in code (no stock photos), so the repo has no image licences
to worry about. Run:  python3 tests/make_samples.py [out_dir]
"""
import math
import os
import random
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "samples")
FONT_DIR = "/usr/share/fonts/opentype/inter"


def font(names, size):
    for n in names:
        for d in (FONT_DIR, "/usr/share/fonts/truetype/dejavu"):
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    return ImageFont.load_default(size)


BLACK = lambda s: font(["Inter-Black.otf", "Inter-ExtraBold.otf", "DejaVuSans-Bold.ttf"], s)
BOLD = lambda s: font(["InterDisplay-Bold.otf", "Inter-Bold.otf", "DejaVuSans-Bold.ttf"], s)
MED = lambda s: font(["Inter-Medium.otf", "InterDisplay-Medium.otf", "DejaVuSans.ttf"], s)


def lathe_render(W, H, cx, profile, shade_fn, bg=None, ss=2):
    """Render a turned object. profile(y) -> radius (px, 0 = empty).
    shade_fn(y, u, theta) -> (rgb array) for rows; returns RGBA image."""
    W2, H2 = W * ss, H * ss
    ys = (np.arange(H2) + 0.5) / ss
    xs = (np.arange(W2) + 0.5) / ss
    out = np.zeros((H2, W2, 4), np.float32)
    for j, y in enumerate(ys):
        r = profile(y)
        if r <= 0:
            continue
        u = (xs - cx) / r
        inside = np.abs(u) < 1.0
        if not inside.any():
            continue
        uu = u[inside]
        rgb = shade_fn(y, uu, np.arcsin(np.clip(uu, -1, 1)))
        out[j, inside, :3] = rgb
        out[j, inside, 3] = 255
    im = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8), "RGBA").resize((W, H), Image.LANCZOS)
    if bg is not None:
        base = Image.new("RGBA", (W, H), bg + (255,))
        base.alpha_composite(im)
        return base.convert("RGB")
    return im


def stripes(u, spots):
    v = np.zeros_like(u)
    for c, w, a in spots:
        v += a * np.exp(-((u - c) / w) ** 2)
    return v


def sample_label(label, theta, y, y0, y1, arc):
    """Sample a flat label image wrapped around a cylinder (theta in radians)."""
    lw, lh = label.shape[1], label.shape[0]
    lx = (theta / arc * 0.5 + 0.5) * (lw - 1)
    ly = (y - y0) / (y1 - y0) * (lh - 1)
    ok = (np.abs(theta) < arc) & (ly >= 0) & (ly <= lh - 1)
    xi = np.clip(lx.astype(int), 0, lw - 1)
    yi = int(np.clip(ly, 0, lh - 1))
    return label[yi, xi].astype(np.float32), ok


# --------------------------------------------------------------------------- serum bottle
def serum_bottle():
    W, H, cx = 900, 1400, 450.0

    def prof(y):
        if 110 <= y < 330:  # rubber bulb with a round top
            t = y - 110
            return 62 * math.sqrt(max(0.0, 1 - ((62 - min(t, 62)) / 62) ** 2)) if t < 62 else 60
        if 330 <= y < 425:
            return 80  # ribbed collar
        if 425 <= y < 470:
            return 54  # glass neck
        if 470 <= y < 575:  # shoulder
            t = (y - 470) / 105.0
            return 54 + (212 - 54) * (1 - (1 - t) ** 2.2)
        if 575 <= y < 1240:
            return 212
        if 1240 <= y < 1272:  # rounded base
            t = (y - 1240) / 32.0
            return 212 - 26 * t ** 2.5
        return 0

    # flat label
    lab = Image.new("RGB", (1100, 470), (244, 236, 220))
    d = ImageDraw.Draw(lab)
    d.rectangle([0, 0, 1099, 10], fill=(196, 150, 86))
    d.rectangle([0, 459, 1099, 469], fill=(196, 150, 86))
    d.text((550, 120), "AURA", font=BLACK(150), fill=(38, 30, 26), anchor="mm")
    d.text((550, 238), "SAFFRON GLOW SERUM", font=BOLD(46), fill=(150, 98, 40), anchor="mm")
    d.line([(400, 300), (700, 300)], fill=(196, 150, 86), width=3)
    d.text((550, 350), "brightening face oil", font=MED(38), fill=(70, 60, 52), anchor="mm")
    d.text((550, 412), "30 ml  ·  1.0 fl oz", font=MED(32), fill=(110, 98, 88), anchor="mm")
    label = np.asarray(lab, np.float32)

    L = np.array([-0.45, 0.35, 0.82])
    L /= np.linalg.norm(L)

    def shade(y, u, th):
        nz = np.sqrt(np.clip(1 - u ** 2, 0, 1))
        diff = np.clip(u * L[0] + nz * L[2], 0, 1)
        spec = stripes(u, [(-0.6, 0.07, 1.0), (0.74, 0.035, 0.6), (-0.15, 0.25, 0.08)])
        if y < 330:  # matte black rubber
            base = np.array([34, 33, 35.0])
            c = base[None] * (0.55 + 0.8 * diff[:, None]) + 255 * 0.12 * stripes(u, [(-0.5, 0.25, 1)])[:, None]
            return c
        if y < 425:  # glossy ribbed collar
            rib = 0.5 + 0.5 * np.sin(th * 46)
            base = np.array([22, 22, 24.0])
            c = base[None] * (0.6 + 0.6 * diff[:, None]) + 255 * (0.75 * spec * (0.7 + 0.3 * rib))[:, None]
            return c
        # amber glass
        glass = np.array([168, 88, 26.0])
        core = 0.5 + 0.5 * nz
        c = glass[None] * (0.42 + 0.55 * core[:, None] + 0.25 * diff[:, None])
        if 690 <= y <= 1130:
            lc, ok = sample_label(label, th, y, 690, 1130, math.radians(78))
            paper = lc * (0.62 + 0.42 * diff[:, None]) + 255 * 0.16 * spec[:, None]
            c = np.where(ok[:, None], paper, c)
        c += 255 * spec[:, None] * (0.85 if not (690 <= y <= 1130) else 0.25)
        return c

    return lathe_render(W, H, cx, prof, shade)


# --------------------------------------------------------------------------- soda can
def soda_can():
    W, H, cx = 900, 1500, 450.0

    def prof(y):
        if 130 <= y < 158:
            return 205  # lid rim
        if 158 <= y < 245:  # neck taper
            t = (y - 158) / 87.0
            return 205 + (262 - 205) * (1 - (1 - t) ** 2)
        if 245 <= y < 1255:
            return 262
        if 1255 <= y < 1345:
            t = (y - 1255) / 90.0
            return 262 - 46 * t ** 1.8
        return 0

    lab = Image.new("RGB", (1400, 1010), (12, 128, 122))
    d = ImageDraw.Draw(lab)
    for i in range(0, 1400, 70):  # diagonal stripes
        d.polygon([(i, 0), (i + 28, 0), (i - 172, 1010), (i - 200, 1010)], fill=(16, 140, 133))
    d.ellipse([430, 120, 970, 660], fill=(255, 214, 64))
    d.ellipse([470, 160, 930, 620], fill=(255, 238, 140))
    for k in range(10):
        a = k * math.pi / 5
        d.line([(700, 390), (700 + 220 * math.cos(a), 390 + 220 * math.sin(a))], fill=(255, 214, 64), width=10)
    d.ellipse([665, 355, 735, 425], fill=(255, 214, 64))
    d.text((700, 760), "FIZZ", font=BLACK(210), fill=(255, 255, 255), anchor="mm")
    d.text((700, 905), "YUZU SPARKLING WATER", font=BOLD(46), fill=(220, 255, 246), anchor="mm")
    label = np.asarray(lab, np.float32)

    L = np.array([-0.5, 0.3, 0.8])
    L /= np.linalg.norm(L)

    def shade(y, u, th):
        nz = np.sqrt(np.clip(1 - u ** 2, 0, 1))
        diff = np.clip(u * L[0] + nz * L[2], 0, 1)
        spec = stripes(u, [(-0.58, 0.06, 1.0), (0.7, 0.04, 0.7), (0.1, 0.3, 0.1)])
        if y < 245 or y >= 1255:  # brushed aluminium
            ridge = 0.85 + 0.15 * np.sin(y * 0.9)
            base = np.array([176, 180, 186.0]) * ridge
            return base[None] * (0.35 + 0.75 * diff[:, None]) + 255 * 0.9 * spec[:, None]
        lc, ok = sample_label(label, th, y, 245, 1255, math.radians(100))
        c = lc * (0.45 + 0.6 * diff[:, None]) + 255 * 0.55 * spec[:, None]
        return c

    return lathe_render(W, H, cx, prof, shade, bg=(236, 235, 232))


# --------------------------------------------------------------------------- tea box
def tea_box():
    W, H = 1000, 1200
    im = Image.new("RGB", (W, H), (250, 250, 248))
    box = Image.new("RGB", (760, 1000), (28, 74, 56))
    d = ImageDraw.Draw(box)
    d.rectangle([28, 28, 731, 971], outline=(212, 176, 106), width=5)
    d.rectangle([44, 44, 715, 955], outline=(212, 176, 106), width=2)
    # leaf emblem
    cx, cy = 380, 330
    d.ellipse([cx - 95, cy - 160, cx + 95, cy + 160], fill=(212, 176, 106))
    d.ellipse([cx - 70, cy - 130, cx + 70, cy + 130], fill=(28, 74, 56))
    d.line([(cx, cy - 150), (cx, cy + 190)], fill=(212, 176, 106), width=8)
    for k in range(-3, 4):
        yk = cy + k * 38
        d.line([(cx, yk), (cx - 55, yk - 40)], fill=(212, 176, 106), width=5)
        d.line([(cx, yk), (cx + 55, yk - 40)], fill=(212, 176, 106), width=5)
    d.text((380, 610), "DARJEELING", font=BLACK(92), fill=(236, 214, 160), anchor="mm")
    d.text((380, 700), "First Flush · Loose Leaf Tea", font=MED(38), fill=(220, 230, 222), anchor="mm")
    d.line([(240, 760), (520, 760)], fill=(212, 176, 106), width=3)
    d.text((380, 850), "100 g", font=BOLD(40), fill=(236, 214, 160), anchor="mm")
    arr = np.asarray(box, np.float32)
    gy, gx = np.mgrid[0:1000, 0:760]
    light = 1.06 - 0.12 * (gx / 760) - 0.1 * (gy / 1000)
    arr = np.clip(arr * light[..., None], 0, 255).astype(np.uint8)
    im.paste(Image.fromarray(arr), (120, 100))
    return im


# --------------------------------------------------------------------------- logo
def pop_logo():
    W, H, ss = 1500, 720, 3
    im = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    f = BLACK(560 * ss)
    colors = [(255, 90, 78), (255, 179, 26), (47, 191, 113), (61, 123, 253)]
    x = 70 * ss
    for ch, col in zip("pop!", colors):
        d.text((x, 330 * ss), ch, font=f, fill=col + (255,), anchor="lm")
        x += d.textlength(ch, font=f) - 10 * ss
    return im.resize((W, H), Image.LANCZOS)


# --------------------------------------------------------------------------- donut
def donut():
    W = H = 1000
    rnd = random.Random(7)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    x, y = xx - 500, yy - 500
    r = np.hypot(x, y)
    th = np.arctan2(y, x)
    R0, R1 = 150.0, 440.0
    dough = (r > R0) & (r < R1)
    t = (r - R0) / (R1 - R0)
    tube = np.sin(np.clip(t, 0, 1) * math.pi)
    shade = 0.55 + 0.5 * tube - 0.18 * (y / 500)
    rgb = np.zeros((H, W, 3), np.float32)
    rgb[...] = np.array([214, 160, 92.0]) * shade[..., None]
    outer = 362 + 22 * np.sin(9 * th) + 12 * np.sin(4 * th + 1.3)
    inner = 182 + 9 * np.sin(7 * th + 0.4)
    icing = (r > inner) & (r < outer)
    it = np.clip((r - inner) / (outer - inner), 0, 1)
    ishade = 0.78 + 0.3 * np.sin(it * math.pi) - 0.12 * (y / 500)
    pink = np.array([245, 112, 160.0])[None, None] * ishade[..., None]
    gloss = np.exp(-(((x + 140) / 90) ** 2 + ((y + 160) / 60) ** 2)) * 140
    pink = pink + gloss[..., None]
    rgb = np.where(icing[..., None], pink, rgb)
    alpha = dough.astype(np.float32) * 255
    im = Image.fromarray(np.dstack([np.clip(rgb, 0, 255), alpha]).astype(np.uint8), "RGBA")
    d = ImageDraw.Draw(im)
    cols = [(255, 255, 255), (255, 214, 64), (90, 200, 250), (120, 220, 120), (150, 90, 230)]
    for _ in range(70):
        while True:
            a = rnd.uniform(0, 2 * math.pi)
            rr = rnd.uniform(205, 340)
            if rr < 362 + 22 * math.sin(9 * a) - 20:
                break
        px, py = 500 + rr * math.cos(a), 500 + rr * math.sin(a)
        ang = rnd.uniform(0, math.pi)
        dx, dy = 15 * math.cos(ang), 15 * math.sin(ang)
        d.line([(px - dx, py - dy), (px + dx, py + dy)], fill=rnd.choice(cols) + (255,), width=9)
    return im.filter(ImageFilter.SMOOTH)


# --------------------------------------------------------------------------- rubber duck
def rubber_duck():
    W, H, ss = 1200, 1000, 2
    yy, xx = np.mgrid[0:H * ss, 0:W * ss].astype(np.float32) / ss
    rgb = np.zeros(xx.shape + (3,), np.float32)
    rgb[...] = (232, 236, 240)  # plain studio backdrop

    def blob(cx, cy, rx, ry):
        nx, ny = (xx - cx) / rx, (yy - cy) / ry
        rr = nx ** 2 + ny ** 2
        nz = np.sqrt(np.clip(1 - rr, 0, 1))
        return rr < 1, nx, ny, nz

    L = np.array([-0.45, -0.55, 0.7])
    L /= np.linalg.norm(L)
    yellow = np.array([255, 204, 36.0])

    def paint(mask, nx, ny, nz, base, gloss=0.45):
        diff = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1)
        spec = np.clip(nx * L[0] + ny * L[1] + nz * L[2], 0, 1) ** 28 * 255 * gloss
        col = base[None, None] * (0.5 + 0.62 * diff[..., None]) + spec[..., None]
        rgb[mask] = col[mask]

    # body (flattened bottom) + tail
    m, nx, ny, nz = blob(560, 650, 400, 250)
    m &= yy < 800
    tail, tx, ty, tz = blob(205, 520, 120, 95)
    paint(tail & ~m, tx, ty, tz, yellow)
    paint(m, nx, ny, nz, yellow)
    # wing
    wm, wx, wy, wz = blob(520, 650, 190, 105)
    paint(wm & m, wx * 0.6, wy * 0.6, np.maximum(wz, 0.6), yellow * 0.9)
    # head
    hm, hx, hy, hz = blob(790, 380, 205, 200)
    paint(hm, hx, hy, hz, yellow)
    # beak
    bm, bx, by, bz = blob(1000, 420, 115, 58)
    bm &= ~(hm & (xx < 960))
    paint(bm, bx, by, bz, np.array([255, 128, 30.0]), gloss=0.6)
    # eye
    em, _, _, _ = blob(850, 330, 30, 34)
    rgb[em] = (25, 25, 30)
    gm, _, _, _ = blob(860, 318, 9, 9)
    rgb[gm] = (255, 255, 255)
    im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8), "RGB")
    return im.resize((W, H), Image.LANCZOS)


def serum_bottle_back():
    """The same bottle seen from behind: an ingredients panel instead of the front label."""
    im = serum_bottle()
    arr = np.asarray(im).copy()
    lab = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lab)
    d.rectangle([300, 700, 600, 1120], fill=(236, 232, 224, 255))
    lines = ["INGREDIENTS", "Squalane, saffron", "extract, vitamin E,", "rosehip oil.", "", "Made in Dhaka"]
    for i, t in enumerate(lines):
        d.text((450, 760 + i * 52), t, font=BOLD(30) if i == 0 else MED(28), fill=(60, 50, 44, 255), anchor="mm")
    la = np.asarray(lab)
    m = (la[..., 3] > 0) & (arr[..., 3] > 0)
    arr[m] = la[m]
    return Image.fromarray(arr, "RGBA")


def main():
    os.makedirs(OUT, exist_ok=True)
    serum_bottle().save(os.path.join(OUT, "serum-bottle.png"))
    serum_bottle_back().save(os.path.join(OUT, "serum-bottle-back.png"))
    soda_can().save(os.path.join(OUT, "soda-can.jpg"), quality=92)
    tea_box().save(os.path.join(OUT, "tea-box.jpg"), quality=92)
    pop_logo().save(os.path.join(OUT, "pop-logo.png"))
    donut().save(os.path.join(OUT, "donut.png"))
    rubber_duck().save(os.path.join(OUT, "rubber-duck.jpg"), quality=92)
    print("samples in", OUT)


if __name__ == "__main__":
    main()
