#!/usr/bin/env python3
"""shoot.py, part of 3d-anything (https://github.com/rifff-fin/3d-anything)

Open the generated page in a real (headless) browser, then:
  * fail loudly on console errors or a model that will not load,
  * save left / front / right renders and a contact sheet (shots/preview.png),
  * optionally render a transparent poster.png (--poster), a phone-size screenshot
    (--mobile) and a turntable clip for posts and READMEs (--turntable: GIF + MP4).

    python3 shoot.py out/bottle --poster --mobile
    python3 shoot.py out/bottle --turntable

Needs Playwright:  pip install playwright && python3 -m playwright install chromium
(or point --chrome at an installed Chrome/Edge). Uses the CDN three.js unless
--three points at a local copy (node_modules/three), which also makes it work offline.
"""

import argparse
import functools
import http.server
import io
import json
import os
import shutil
import socketserver
import subprocess
import sys
import threading
import time

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    sys.stderr.write("shoot.py needs Pillow: pip install pillow\n")
    sys.exit(2)

CHROME_CANDIDATES = [
    os.environ.get("CHROME_PATH", ""),
    "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def serve(folder):
    handler = functools.partial(Quiet, directory=folder)
    srv = socketserver.ThreadingTCPServer(("127.0.0.1", 0), handler)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def find_three(arg):
    for c in [arg, os.environ.get("THREE_DIR"), os.path.join(os.getcwd(), "node_modules", "three")]:
        if c and os.path.exists(os.path.join(c, "build", "three.module.js")):
            return os.path.abspath(c)
    return None


def launch(p, chrome, gpu):
    args = ["--ignore-gpu-blocklist", "--enable-unsafe-swiftshader", "--disable-background-networking",
            "--no-first-run", "--disable-sync", "--hide-scrollbars"]
    if not gpu:
        args.append("--use-angle=swiftshader")
    tried = []
    if chrome:
        return p.chromium.launch(executable_path=chrome, args=args)
    try:
        return p.chromium.launch(args=args)
    except Exception as e:  # bundled browser missing: try installed ones
        tried.append(str(e).splitlines()[0])
    for c in CHROME_CANDIDATES:
        if c and os.path.exists(c):
            return p.chromium.launch(executable_path=c, args=args)
    raise SystemExit("No browser found. Run  python3 -m playwright install chromium  or pass --chrome PATH.\n"
                     + "\n".join(tried))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Render and check a 3d-anything page.")
    ap.add_argument("folder", help="output folder from photo_to_3d.py (has index.html + model.glb)")
    ap.add_argument("--angles", default=None, help="comma list of yaw degrees (default: -limit*0.8,0,+limit*0.8)")
    ap.add_argument("--pitch", type=float, default=4.0)
    ap.add_argument("--size", default="720x900", help="viewport WxH for the renders")
    ap.add_argument("--poster", action="store_true", help="replace poster.png with a transparent front render")
    ap.add_argument("--mobile", action="store_true", help="also save a phone-size page screenshot")
    ap.add_argument("--turntable", action="store_true", help="save shots/turntable.gif (+ .mp4 if ffmpeg exists)")
    ap.add_argument("--frames", type=int, default=72)
    ap.add_argument("--three", default=None, help="local three.js folder (node_modules/three) for offline use")
    ap.add_argument("--chrome", default=None, help="path to Chrome/Chromium/Edge")
    ap.add_argument("--gpu", action="store_true", help="use the GPU instead of SwiftShader")
    ap.add_argument("--timeout", type=float, default=60.0)
    args = ap.parse_args(argv)

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        sys.stderr.write("shoot.py needs Playwright:\n    pip install playwright\n"
                         "    python3 -m playwright install chromium\n")
        return 3

    folder = os.path.abspath(args.folder)
    if not os.path.exists(os.path.join(folder, "index.html")):
        sys.stderr.write("No index.html in %s (run photo_to_3d.py first)\n" % folder)
        return 2
    shots = os.path.join(folder, "shots")
    os.makedirs(shots, exist_ok=True)
    W, H = [int(v) for v in args.size.lower().split("x")]
    three = find_three(args.three)
    srv = serve(folder)
    url = "http://127.0.0.1:%d/index.html" % srv.server_address[1]
    errors, result = [], {"folder": folder, "url": url, "three": three or "cdn"}

    with sync_playwright() as p:
        browser = launch(p, args.chrome, args.gpu)
        ctx = browser.new_context(viewport={"width": W, "height": H}, device_scale_factor=1,
                                  reduced_motion="no-preference")
        if three:
            def route(r):
                rel = r.request.url.split("/npm/three@", 1)[1].split("/", 1)[1]
                path = os.path.join(three, rel.split("?")[0])
                if os.path.exists(path):
                    r.fulfill(path=path, headers={"content-type": "text/javascript",
                                                  "access-control-allow-origin": "*"})
                else:
                    r.abort()
            ctx.route("**/npm/three@*/**", route)
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" and "favicon" not in m.text else None)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("requestfailed", lambda r: errors.append("request failed: " + r.url) if "favicon" not in r.url else None)
        t0 = time.time()
        page.goto(url, wait_until="load")
        ok = page.evaluate("""async (ms) => {
            await customElements.whenDefined('product-3d');
            const el = document.querySelector('product-3d');
            const t = new Promise(r => setTimeout(() => r('timeout'), ms));
            return await Promise.race([el.ready, t]);
        }""", int(args.timeout * 1000))
        result["load_ms"] = int((time.time() - t0) * 1000)
        if ok is not True:
            result["ok"] = False
            result["errors"] = errors + ["model did not load (%s)" % ok]
            print(json.dumps(result, indent=2))
            browser.close()
            srv.shutdown()
            return 1

        el = page.locator("product-3d")
        page.evaluate("""() => { const el = document.querySelector('product-3d');
            el.setAttribute('hint', ''); el.shadowRoot.querySelector('.hint').classList.remove('on');
            for (const n of el.shadowRoot.querySelectorAll('img, canvas, .hint')) n.style.transition = 'none';
            el.shadowRoot.querySelector('img').style.opacity = '0';
            el.freeze(true); }""")
        lim = float(page.evaluate("parseFloat(document.querySelector('product-3d').getAttribute('yaw-limit')) || 35"))
        if args.angles:
            angles = [float(a) for a in args.angles.split(",")]
        else:
            a = min(lim, 60.0) * 0.8
            angles = [-a, 0.0, a]
        frames = []
        for i, yaw in enumerate(angles):
            page.evaluate("([y, p]) => document.querySelector('product-3d').setView(y, p)", [yaw, args.pitch])
            png = el.screenshot()
            name = os.path.join(shots, "yaw%+d.png" % round(yaw))
            with open(name, "wb") as f:
                f.write(png)
            frames.append(Image.open(io.BytesIO(png)).convert("RGB"))
        bg = frames[0].getpixel((2, 2))
        gap = 12
        sheet = Image.new("RGB", (sum(f.width for f in frames) + gap * (len(frames) - 1), max(f.height for f in frames)), bg)
        x = 0
        for f in frames:
            sheet.paste(f, (x, 0))
            x += f.width + gap
        sheet.save(os.path.join(shots, "preview.png"))
        result["shots"] = sorted(os.path.join("shots", n) for n in os.listdir(shots))
        result["canvas"] = page.evaluate("""() => { const c = document.querySelector('product-3d').shadowRoot.querySelector('canvas');
            return [c.width, c.height]; }""")

        if args.turntable:
            # fill the viewport so the clip comes out at exactly --size (page background kept)
            page.add_style_tag(content="""
                product-3d { position: fixed !important; inset: 0 !important; width: 100vw !important;
                             height: 100vh !important; max-width: none !important; aspect-ratio: auto !important; }
                .label, footer { display: none !important; }""")
            page.wait_for_timeout(150)
            page.evaluate("() => document.querySelector('product-3d').renderNow()")
            tmp = os.path.join(shots, "_frames")
            os.makedirs(tmp, exist_ok=True)
            amp = min(lim, 60.0) * 0.9
            imgs = []
            for i in range(args.frames):
                ph = i / float(args.frames) * 2 * 3.141592653589793
                import math
                page.evaluate("([y, p]) => document.querySelector('product-3d').setView(y, p)",
                              [amp * math.sin(ph), args.pitch + 3 * math.sin(ph * 2)])
                png = page.screenshot()
                with open(os.path.join(tmp, "f%04d.png" % i), "wb") as f:
                    f.write(png)
                imgs.append(Image.open(io.BytesIO(png)).convert("RGB"))
            small = [im.resize((im.width // 2, im.height // 2), Image.LANCZOS) for im in imgs]
            small[0].save(os.path.join(shots, "turntable.gif"), save_all=True, append_images=small[1:],
                          duration=1000 // 24, loop=0, optimize=False)
            if shutil.which("ffmpeg"):
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "24", "-i",
                                os.path.join(tmp, "f%04d.png"), "-vf", "pad=ceil(iw/2)*2:ceil(ih/2)*2",
                                "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                                os.path.join(shots, "turntable.mp4")], check=False)
            shutil.rmtree(tmp, ignore_errors=True)
            result["turntable"] = [n for n in ("shots/turntable.gif", "shots/turntable.mp4")
                                   if os.path.exists(os.path.join(folder, n))]

        if args.poster:
            if args.turntable:
                page.reload(wait_until="load")
                page.evaluate("""async () => { await customElements.whenDefined('product-3d');
                    const el = document.querySelector('product-3d'); await el.ready;
                    for (const n of el.shadowRoot.querySelectorAll('img, canvas, .hint')) n.style.transition = 'none';
                    el.shadowRoot.querySelector('img').style.opacity = '0';
                    el.shadowRoot.querySelector('.hint').classList.remove('on'); el.freeze(true); }""")
            page.evaluate("""() => { for (const n of [document.documentElement, document.body]) n.style.background = 'transparent';
                const l = document.querySelector('.label'); if (l) l.style.visibility = 'hidden';
                document.querySelector('product-3d').setView(0, 2); }""")
            png = el.screenshot(omit_background=True)
            with open(os.path.join(folder, "poster.png"), "wb") as f:
                f.write(png)
            result["poster"] = "poster.png"

        if args.mobile:
            m = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                    is_mobile=True, has_touch=True)
            if three:
                m.route("**/npm/three@*/**", route)
            mp = m.new_page()
            mp.on("pageerror", lambda e: errors.append("mobile: " + str(e)))
            mp.goto(url, wait_until="load")
            mp.evaluate("""async () => { await customElements.whenDefined('product-3d');
                const el = document.querySelector('product-3d'); await el.ready;
                for (const n of el.shadowRoot.querySelectorAll('img, canvas, .hint')) n.style.transition = 'none';
                el.shadowRoot.querySelector('img').style.opacity = '0';
                el.freeze(true); el.setView(0, 3); }""")
            mp.screenshot(path=os.path.join(shots, "mobile.png"))
            result["mobile"] = "shots/mobile.png"
            m.close()
        browser.close()
    srv.shutdown()
    result["errors"] = errors
    result["ok"] = not errors
    print(json.dumps(result, indent=2))
    return 0 if not errors else 1


if __name__ == "__main__":
    sys.exit(main())
