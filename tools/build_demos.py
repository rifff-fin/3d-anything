#!/usr/bin/env python3
"""Rebuild the live demo gallery (docs/, served by GitHub Pages) and the README media.

    npm i three@0.187.0                       # once, for offline renders
    python3 tools/build_demos.py --three node_modules/three [--chrome /path/to/chrome] [--optimize]

--optimize runs gltf-transform (npx) on each demo model (meshopt + WebP), like a real site would.
"""
import argparse
import io
import json
import math
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKILL = os.path.join(ROOT, "skills", "3d-anything")
SCRIPTS = os.path.join(SKILL, "scripts")
SAMPLES = os.path.join(ROOT, "tests", "samples")
DOCS = os.path.join(ROOT, "docs")
sys.path.insert(0, SCRIPTS)
import shoot  # noqa: E402

DEMOS = [
    # folder, sample, extra args, title, caption
    ("serum-bottle", "serum-bottle.png", ["--back", "serum-bottle-back.png", "--height-cm", "12"],
     "Saffron Glow Serum", "lathe + back photo, turns all the way"),
    ("soda-can", "soda-can.jpg", ["--height-cm", "12.2"], "Fizz sparkling water", "lathe, from a JPG on a grey backdrop"),
    ("tea-box", "tea-box.jpg", ["--depth", "0.3", "--height-cm", "16"], "Darjeeling tea box", "slab"),
    ("pop-logo", "pop-logo.png", ["--preset", "night"], "pop! wordmark", "extrude"),
    ("donut", "donut.png", ["--preset", "warm", "--height-cm", "9"], "Strawberry donut", "inflate"),
    ("rubber-duck", "rubber-duck.jpg", ["--height-cm", "10"], "Rubber duck", "inflate, from a JPG"),
]


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit("failed: " + " ".join(cmd))
    return r.stdout


def font(size, bold=True):
    for p in ("/usr/share/fonts/opentype/inter/Inter-Bold.otf" if bold else "/usr/share/fonts/opentype/inter/Inter-Medium.otf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def build(args):
    if not os.path.exists(os.path.join(SAMPLES, "serum-bottle.png")):
        run([sys.executable, os.path.join(ROOT, "tests", "make_samples.py"), SAMPLES])
    demo_root = os.path.join(DOCS, "demo")
    os.makedirs(demo_root, exist_ok=True)
    reports = {}
    for name, sample, extra, title, caption in DEMOS:
        out = os.path.join(demo_root, name)
        shutil.rmtree(out, ignore_errors=True)
        extra = [os.path.join(SAMPLES, e) if e.endswith((".png", ".jpg")) else e for e in extra]
        rep = json.loads(run([sys.executable, os.path.join(SCRIPTS, "photo_to_3d.py"), os.path.join(SAMPLES, sample),
                              "--out", out, "--title", title] + extra))
        rep["raw_bytes"] = rep["glb_bytes"]
        if args.optimize:
            raw = os.path.join(out, "model.glb")
            run(["npx", "--yes", "@gltf-transform/cli", "optimize", raw, raw + ".opt.glb",
                 "--compress", "meshopt", "--texture-compress", "webp"])
            os.replace(raw + ".opt.glb", raw)
        sh = json.loads(run([sys.executable, os.path.join(SCRIPTS, "shoot.py"), out, "--poster",
                             "--three", args.three] + (["--chrome", args.chrome] if args.chrome else [])))
        if not sh["ok"]:
            raise SystemExit("%s: %s" % (name, sh["errors"]))
        shutil.rmtree(os.path.join(out, "shots"), ignore_errors=True)
        for junk in ("cutout.png",):
            os.remove(os.path.join(out, junk))
        rep["glb_bytes"] = os.path.getsize(os.path.join(out, "model.glb"))
        reports[name] = rep
        print("built", name, rep["mode"], round(rep["glb_bytes"] / 1024), "KB")
    return reports


def capture_frames(args, names, size=(360, 400), frames=48, bg="#efefeb", dsf=1, yaws=None):
    """Render every demo swaying in sync (or at fixed yaws), one frame list per demo."""
    from playwright.sync_api import sync_playwright
    out = {}
    three = os.path.abspath(args.three)
    with sync_playwright() as p:
        browser = shoot.launch(p, args.chrome, False)
        for name in names:
            folder = os.path.join(DOCS, "demo", name)
            srv = shoot.serve(folder)
            ctx = browser.new_context(viewport={"width": size[0], "height": size[1]}, device_scale_factor=dsf)

            def route(r):
                rel = r.request.url.split("/npm/three@", 1)[1].split("/", 1)[1]
                r.fulfill(path=os.path.join(three, rel.split("?")[0]),
                          headers={"content-type": "text/javascript", "access-control-allow-origin": "*"})
            ctx.route("**/npm/three@*/**", route)
            page = ctx.new_page()
            page.goto("http://127.0.0.1:%d/index.html" % srv.server_address[1])
            page.add_style_tag(content=("""
                html, body { background: __BG__ !important; }
                product-3d { position: fixed !important; inset: 0 !important; width: 100vw !important;
                             height: 100vh !important; max-width: none !important; aspect-ratio: auto !important; }
                .label, footer { display: none !important; }""").replace("__BG__", bg))
            ok = page.evaluate("""async () => { await customElements.whenDefined('product-3d');
                const el = document.querySelector('product-3d'); const r = await el.ready;
                for (const n of el.shadowRoot.querySelectorAll('img, canvas, .hint')) n.style.transition = 'none';
                el.shadowRoot.querySelector('img').style.opacity = '0';
                el.shadowRoot.querySelector('.hint').classList.remove('on');
                el.setAttribute('preset', 'studio'); el.freeze(true); return r; }""")
            if ok is not True:
                raise SystemExit("capture failed: " + name)
            page.wait_for_timeout(120)
            lim = float(page.evaluate("parseFloat(document.querySelector('product-3d').getAttribute('yaw-limit'))"))
            amp = min(lim, 45.0) * 0.85
            imgs = []
            views = [(y, 6) for y in yaws] if yaws else [
                (amp * math.sin(2 * math.pi * i / frames), 5 + 4 * math.sin(4 * math.pi * i / frames)) for i in range(frames)]
            for yv, pv in views:
                page.evaluate("([y, p]) => document.querySelector('product-3d').setView(y, p)", [yv, pv])
                imgs.append(Image.open(io.BytesIO(page.screenshot())).convert("RGB"))
            out[name] = imgs
            ctx.close()
            srv.shutdown()
        browser.close()
    return out


def hero_gif(frames, names, path, cols=3, fps=15):
    tile = frames[names[0]][0].size
    rows = int(math.ceil(len(names) / float(cols)))
    n = len(frames[names[0]])
    tmp = path + "_frames"
    os.makedirs(tmp, exist_ok=True)
    for i in range(n):
        sheet = Image.new("RGB", (tile[0] * cols, tile[1] * rows), (239, 239, 235))
        for k, name in enumerate(names):
            sheet.paste(frames[name][i], ((k % cols) * tile[0], (k // cols) * tile[1]))
        sheet.save(os.path.join(tmp, "f%03d.png" % i))
    if shutil.which("ffmpeg"):
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", os.path.join(tmp, "f%03d.png"),
                        "-vf", "split[a][b];[a]palettegen=max_colors=160:stats_mode=diff[p];"
                               "[b][p]paletteuse=dither=bayer:bayer_scale=5:diff_mode=rectangle",
                        "-loop", "0", path], check=True)
    else:
        ims = [Image.open(os.path.join(tmp, "f%03d.png" % i)).quantize(colors=160) for i in range(n)]
        ims[0].save(path, save_all=True, append_images=ims[1:], duration=int(1000 / fps), loop=0)
    shutil.rmtree(tmp, ignore_errors=True)


def before_after(stills, names, path, reports):
    """Photo on the left, 3D render on the right, one row per example."""
    pad, th = 28, 300
    rows = []
    for name in names:
        rep = reports[name]
        src = Image.open(rep["input"]).convert("RGBA")
        bg = Image.new("RGBA", src.size, (255, 255, 255, 255))
        bg.alpha_composite(src)
        src = bg.convert("RGB")
        src.thumbnail((th * 1.4, th), Image.LANCZOS)
        render = stills[name][0]
        render = render.resize((int(th * render.width / render.height), th), Image.LANCZOS)
        rows.append((name, src, render, rep))
    W = 1200
    H = pad + len(rows) * (th + pad) + 70
    img = Image.new("RGB", (W, H), (248, 248, 246))
    d = ImageDraw.Draw(img)
    d.text((pad, 22), "one photo in", font=font(26), fill=(30, 30, 36))
    d.text((W // 2 + 60, 22), "real 3D out", font=font(26), fill=(30, 30, 36))
    y = 70
    for name, src, render, rep in rows:
        d.rounded_rectangle([pad, y, W // 2 - 40, y + th], 18, fill=(255, 255, 255), outline=(225, 225, 220))
        img.paste(src, (pad + (W // 2 - 40 - pad - src.width) // 2, y + (th - src.height) // 2))
        d.rounded_rectangle([W // 2 + 40, y, W - pad, y + th], 18, fill=(240, 240, 236))
        mask = Image.new("L", (W // 2 - 40 - pad, th), 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, mask.width - 1, th - 1], 18, fill=255)
        panel = Image.new("RGB", mask.size, (240, 240, 236))
        panel.paste(render, ((panel.width - render.width) // 2, 0))
        img.paste(panel, (W // 2 + 40, y), mask)
        cx, cy = W // 2, y + th // 2
        d.polygon([(cx - 22, cy - 14), (cx + 8, cy - 14), (cx + 8, cy - 26), (cx + 30, cy), (cx + 8, cy + 26), (cx + 8, cy + 14), (cx - 22, cy + 14)], fill=(255, 90, 78))
        d.text((W // 2 + 56, y + th - 34), "%s mode · %d KB" % (rep["mode"], round(rep["glb_bytes"] / 1024)),
               font=font(17, False), fill=(90, 90, 96))
        y += th + pad
    img.save(path)


GALLERY = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>3d-anything · one photo in, real 3D out</title>
<meta name="description" content="An agent skill that turns one photo into a real 3D model (GLB) and a drop-in web viewer. No 3D model, no API key, no GPU.">
<script type="importmap">
{ "imports": {
    "three": "https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js",
    "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/" } }
</script>
<script type="module" src="demo/serum-bottle/product-3d.js"></script>
<style>
  :root { --ink:#16161b; --muted:#6c6c75; }
  * { box-sizing: border-box; }
  body { margin:0; color:var(--ink); background: radial-gradient(120% 80% at 50% 0%, #fff 0%, #efefeb 60%, #e6e6e0 100%) fixed;
         font: 16px/1.5 ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; }
  header { max-width: 1100px; margin: 0 auto; padding: 56px 24px 8px; display:grid; grid-template-columns: 1.1fr 1fr; gap: 32px; align-items:center; }
  h1 { font-size: clamp(34px, 5vw, 58px); line-height: 1.02; letter-spacing: -0.03em; margin: 0 0 16px; }
  .lead { font-size: 18px; color: #3d3d45; max-width: 34em; }
  .cta { display:inline-block; margin-top: 18px; background: var(--ink); color:#fff; text-decoration:none; padding: 12px 18px; border-radius: 999px; font-weight: 600; }
  code { background: rgba(0,0,0,.06); padding: 2px 6px; border-radius: 6px; font-size: 14px; }
  .grid { max-width: 1100px; margin: 24px auto 0; padding: 0 24px; display:grid; grid-template-columns: repeat(3, 1fr); gap: 18px; }
  .card { background: rgba(255,255,255,.7); border: 1px solid rgba(0,0,0,.06); border-radius: 20px; padding: 14px; text-decoration:none; color: inherit; display:block; transition: transform .2s ease; }
  .card:hover { transform: translateY(-3px); }
  .card img { width:100%; aspect-ratio: 1 / 1; object-fit: contain; display:block; }
  .card b { display:block; margin-top: 6px; }
  .card span { color: var(--muted); font-size: 14px; }
  footer { text-align:center; color: var(--muted); font-size: 14px; padding: 40px 0 48px; }
  footer a { color: inherit; }
  @media (max-width: 760px) { header { grid-template-columns: 1fr; padding-top: 32px; } .grid { grid-template-columns: repeat(2, 1fr); } }
</style>
</head>
<body>
<header>
  <div>
    <h1>One photo in.<br>Real 3D out.</h1>
    <p class="lead"><b>3d-anything</b> is an agent skill for Claude Code, Codex, Cursor and Gemini CLI. It turns a single
      product photo, logo or illustration into a real 3D model (GLB) and a drop-in web viewer.
      No 3D model, no API key, no GPU. Drag the bottle.</p>
    <a class="cta" href="https://github.com/rifff-fin/3d-anything">Get it on GitHub</a>
    <p style="margin-top:14px"><code>npx skills add rifff-fin/3d-anything</code></p>
  </div>
  <product-3d src="demo/serum-bottle/model.glb" poster="demo/serum-bottle/poster.png" alt="Amber serum bottle with a cream label, made from two photos" yaw-limit="180" pitch-limit="12" eager style="--p3d-aspect: 4 / 5"></product-3d>
</header>
<section class="grid">
__CARDS__
</section>
<footer>Every model on this page was made from one photo (the serum from two) by the skill's own scripts. Built by <a href="https://abdullahalrifat.me">Abdullah Al Rifat</a> · <a href="https://github.com/rifff-fin/3d-anything">source</a></footer>
</body>
</html>
"""


def gallery(reports):
    cards = []
    for name, sample, extra, title, caption in DEMOS:
        rep = reports[name]
        cards.append('  <a class="card" href="demo/%s/"><img src="demo/%s/poster.png" alt="%s" loading="lazy">'
                     '<b>%s</b><span>%s · %d KB</span></a>' % (name, name, title, title, caption,
                                                                round(rep["glb_bytes"] / 1024)))
    with open(os.path.join(DOCS, "index.html"), "w") as f:
        f.write(GALLERY.replace("__CARDS__", "\n".join(cards)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--three", required=True, help="local three.js folder (node_modules/three)")
    ap.add_argument("--chrome", default=None)
    ap.add_argument("--optimize", action="store_true")
    ap.add_argument("--no-media", action="store_true")
    args = ap.parse_args()
    reports = build(args)
    gallery(reports)
    with open(os.path.join(DOCS, "demo", "summary.json"), "w") as f:
        json.dump({k: {"mode": v["mode"], "seconds": v["seconds"], "raw_kb": round(v["raw_bytes"] / 1024),
                       "web_kb": round(v["glb_bytes"] / 1024), "triangles": v["triangles"],
                       "size_cm": v["size_cm"]} for k, v in reports.items()}, f, indent=2)
    with open(os.path.join(DOCS, ".nojekyll"), "w") as f:
        f.write("")
    if args.no_media:
        return
    media = os.path.join(DOCS, "media")
    os.makedirs(media, exist_ok=True)
    names = [d[0] for d in DEMOS]
    frames = capture_frames(args, names, size=(300, 330), frames=40)
    hero_gif(frames, names, os.path.join(media, "hero.gif"))
    picks = ["serum-bottle", "pop-logo", "rubber-duck"]
    stills = capture_frames(args, picks, size=(526, 300), dsf=2, bg="#f0f0ec", yaws=[24])
    before_after(stills, picks, os.path.join(media, "photo-to-3d.png"), reports)
    print("media written to", media)


if __name__ == "__main__":
    main()
