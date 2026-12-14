#!/usr/bin/env python3
"""End-to-end tests for 3d-anything.

    python3 tests/run_tests.py                                  # build + check every sample
    python3 tests/run_tests.py --three node_modules/three       # also render each one in Chrome
    python3 tests/run_tests.py --three node_modules/three --validator   # + Khronos glTF-Validator (node)
"""
import argparse
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "skills", "3d-anything", "scripts")
SAMPLES = os.path.join(ROOT, "tests", "samples")
OUT = os.path.join(ROOT, "tests", "_out")

CASES = [
    # name, input, extra args, expected mode
    ("serum-bottle", "serum-bottle.png", ["--height-cm", "12"], "lathe"),
    ("soda-can", "soda-can.jpg", [], "lathe"),
    ("tea-box", "tea-box.jpg", ["--depth", "0.3"], "slab"),
    ("pop-logo", "pop-logo.png", [], "extrude"),
    ("donut", "donut.png", [], "inflate"),
    ("rubber-duck", "rubber-duck.jpg", [], "inflate"),
    ("serum-360", "serum-bottle.png", ["--back", "serum-bottle-back.png"], "lathe"),
    ("duck-solid-back", "rubber-duck.jpg", ["--back-style", "solid"], "inflate"),
    ("forced-extrude", "rubber-duck.jpg", ["--mode", "extrude"], "extrude"),
]

failures = []


def check(cond, msg):
    print(("  ok    " if cond else "  FAIL  ") + msg)
    if not cond:
        failures.append(msg)


def run(args, expect_ok=True):
    r = subprocess.run([sys.executable] + args, capture_output=True, text=True)
    if expect_ok and r.returncode != 0:
        print(r.stdout[-2000:], r.stderr[-2000:])
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--three", default=None, help="node_modules/three, to run browser renders")
    ap.add_argument("--chrome", default=None)
    ap.add_argument("--validator", action="store_true", help="also run the Khronos glTF-Validator via node")
    a = ap.parse_args()

    if not os.path.exists(os.path.join(SAMPLES, "serum-bottle.png")):
        run([os.path.join(ROOT, "tests", "make_samples.py"), SAMPLES])
    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)

    glbs = []
    for name, src, extra, mode in CASES:
        print(name)
        out = os.path.join(OUT, name)
        extra = [os.path.join(SAMPLES, e) if e.endswith((".png", ".jpg")) else e for e in extra]
        r = run([os.path.join(SCRIPTS, "photo_to_3d.py"), os.path.join(SAMPLES, src), "--out", out] + extra)
        check(r.returncode == 0, "photo_to_3d exits 0")
        if r.returncode:
            continue
        rep = json.loads(r.stdout)
        check(rep["mode"] == mode, "mode is %s (got %s)" % (mode, rep["mode"]))
        for f in ("model.glb", "index.html", "product-3d.js", "poster.png", "cutout.png", "report.json"):
            check(os.path.exists(os.path.join(out, f)), "wrote " + f)
        c = run([os.path.join(SCRIPTS, "check_glb.py"), "--json", os.path.join(out, "model.glb")])
        res = json.loads(c.stdout)
        check(c.returncode == 0 and res["ok"], "check_glb passes")
        check(res["triangles"] > 1000, "has geometry (%d triangles)" % res["triangles"])
        check(res["bytes"] < 3_000_000, "under 3 MB (%d KB)" % (res["bytes"] // 1024))
        if "--height-cm" in extra:
            h = float(extra[extra.index("--height-cm") + 1])
            check(abs(res["size_cm"]["y"] - h) < 0.3, "true height %.1f cm (got %s)" % (h, res["size_cm"]["y"]))
        glbs.append(os.path.join(out, "model.glb"))
        if a.three and name in ("serum-bottle", "tea-box", "pop-logo", "rubber-duck", "serum-360"):
            s = run([os.path.join(SCRIPTS, "shoot.py"), out, "--three", a.three, "--poster"]
                    + (["--chrome", a.chrome] if a.chrome else []))
            try:
                sr = json.loads(s.stdout)
            except ValueError:
                sr = {"ok": False, "errors": [s.stderr[-500:]]}
            check(s.returncode == 0 and sr["ok"], "renders in Chrome without errors %s" % sr.get("errors", ""))
            check(os.path.exists(os.path.join(out, "shots", "preview.png")), "wrote shots/preview.png")

    print("errors and passthrough")
    busy = os.path.join(OUT, "busy.jpg")
    try:
        import numpy as np
        from PIL import Image
        Image.fromarray((np.random.default_rng(1).random((400, 400, 3)) * 255).astype("uint8")).save(busy)
        r = run([os.path.join(SCRIPTS, "photo_to_3d.py"), busy, "--out", os.path.join(OUT, "busy")], expect_ok=False)
        try:
            import rembg  # noqa: F401
            has_rembg = True
        except ImportError:
            has_rembg = False
        if not has_rembg:
            check(r.returncode == 1 and "background is not plain" in r.stderr, "busy background gives a clear error")
    except ImportError:
        pass
    r = run([os.path.join(SCRIPTS, "photo_to_3d.py"), os.path.join(OUT, "serum-bottle", "model.glb"),
             "--out", os.path.join(OUT, "glb-pass")])
    check(r.returncode == 0 and json.loads(r.stdout)["mode"] == "glb", "a .glb input is presented as is")

    if a.validator:
        node = shutil.which("node")
        v = subprocess.run([node, os.path.join(ROOT, "tests", "validate.mjs")] + glbs, capture_output=True, text=True,
                           cwd=ROOT)
        print(v.stdout)
        check(v.returncode == 0, "Khronos glTF-Validator: no errors or warnings")

    print("\n%d failure(s)" % len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
