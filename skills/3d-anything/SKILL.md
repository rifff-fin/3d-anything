---
name: 3d-anything
description: Turn a single photo into a real 3D model (GLB) and an interactive 3D viewer for the web, offline, with no 3D model, API key or GPU. Use it whenever someone wants a product, package, bottle, can, box, logo, sticker, illustration or other object from an image shown in 3D, such as "make this 3D", a 3D product view or product page, a rotating or tilting product hero, a GLB or glTF from a photo, a 3D logo, 3D media for Shopify or WooCommerce, an AR-ready model, or a turntable clip for social posts. Also use it to present an existing .glb with studio lighting on a website.
---

# 3d-anything

One photo in, `model.glb` plus a drop-in `<product-3d>` viewer out. The shape is rebuilt
from the photo's silhouette (turned, boxed, extruded or inflated) and the photo is projected
onto it, so the front looks exactly like the photo and the sides are inferred. It runs locally
in seconds with Python, Pillow and NumPy.

Read this file first, then open a reference only when the step below points to it.

## Fit check

Works well for:
- **Products shot from the front:** bottles, jars, cans, tubes, candles, cups, boxes,
  books, phones, cards and frames.
- **Flat artwork:** logos, icons, stickers and flat illustrations.
- **Organic things as soft "puffed" 3D:** shoes, food, toys, bags, plants and mascots.

It is not a 3D scanner. It cannot see what the photo hides (a mug handle at the back, the
inside of a bag), and it cannot pull apart overlapping objects. If the person needs a true
all-round model of an irregular object, say so plainly. Then offer one of two routes: a back
photo (lathe, slab and extrude modes use it for a full 360°), or a real 3D model from
photogrammetry or an image-to-3D tool, which this skill's viewer can then present
(`photo_to_3d.py model.glb`).

## Setup (once per machine)

```bash
python3 -m pip install pillow numpy                    # required
python3 -m pip install playwright && python3 -m playwright install chromium   # renders and checks
python3 -m pip install rembg                           # optional: photos with busy backgrounds
```

Scripts live in this skill's `scripts/` folder. Run them with the path to that folder.
Outputs go wherever `--out` points, normally inside the person's project.

## Workflow

### 1. Get a photo that will work

Good input is one object, seen straight from the front, whole in the frame, at least about
800 px tall. It should be either a **transparent PNG cut-out** or a photo on a **plain,
evenly lit background**. A cut-out is always the safer choice: phone "lift subject",
remove.bg, Canva, Photoshop and `rembg` all make one in seconds.

Ask only for what changes the result, and only when it is missing:
- the real height in cm, if it will be used for AR or on Shopify (true scale);
- a photo of the back, if they want to turn it all the way round;
- where it will live (product page, hero section, a site's stack), so you can embed it
  properly at the end.

### 2. Build it

```bash
python3 scripts/photo_to_3d.py product.jpg --out public/3d/serum --title "Saffron Glow Serum" --height-cm 12
```

The script prints `report.json`. Read `mode`, `why` and `warnings` before doing anything
else. Useful options:

| Option | Use it when |
|---|---|
| `--mode lathe/slab/extrude/inflate` | the auto pick is wrong (see step 4) |
| `--back back.jpg` | there is a back photo: unlocks 360° turning |
| `--height-cm N` | the real size is known (AR and Shopify show true scale) |
| `--depth 0.3` | thickness relative to the short side (box depth, puffiness) |
| `--bevel 0.05` | rounder edges in extrude mode |
| `--finish gloss/satin/matte/metal` | the material reads wrong (default depends on mode) |
| `--preset studio/warm/night/mono` | lighting and page mood |
| `--back-style solid` | the mirrored back looks odd (text, faces) |
| `--detail 100..260` | lower for smaller files, higher for fine outlines |
| `--bg-tol 30..80` | a shadow or halo of background survived the cut-out |

### 3. Check the cut-out

Open `cutout.png` and look at it. Everything downstream follows this outline.

- **Background or a floor shadow left on:** raise `--bg-tol`, or ask for a transparent PNG.
- **Bits of the product missing** (white label on a white backdrop, glass edges): lower
  `--bg-tol`, or ask for a transparent PNG.
- **Ragged or blocky edges:** the source is too small or heavily compressed. Ask for a
  bigger image.

### 4. Check the mode

| Mode | Shape it builds | Best for |
|---|---|---|
| `lathe` | turns the outline round a vertical axis | bottles, jars, cans, cups, vases, candles |
| `slab` | flat front and back joined by straight sides | boxes, books, phones, cards, frames |
| `extrude` | thick cut-out with rounded edges | logos, icons, stickers, badges, flat art |
| `inflate` | soft, cushion-like volume | shoes, food, toys, bags, plants, mascots |

The auto pick is usually right. When it is not, re-run with `--mode`. For example, a round
tin shot head-on can look like a box, and a photo-real product with few colours can look
like a logo. `references/modes.md` explains how each mode decides, its limits and the
settings that matter.

### 5. Look at it, really look

```bash
python3 scripts/shoot.py public/3d/serum --poster --mobile
```

This opens the page in headless Chrome. It fails on console errors or a model that won't
load, writes `shots/preview.png` (left, front and right views) and `shots/mobile.png`, and
replaces `poster.png` with a transparent render of the front view. **View the preview images
yourself** before telling anyone it is done. Check that:

- the front matches the photo, with readable text and no stretched or smeared patches;
- the side views look plausible at the viewer's turn limits (the default limits keep them
  honest);
- the outline is clean, with no background fringe, holes or spikes;
- it sits on its shadow, is framed with breathing room and the light isn't blown out;
- on the phone screenshot it fits and nothing overlaps.

If `shoot.py` can't run (no Playwright, no browser), say that the visual check was skipped
and run `python3 scripts/check_glb.py model.glb` at least.

### 6. Tune, then re-run

Change one setting at a time and look again. `references/art-direction.md` covers presets,
finishes, framing, motion, hero-section layouts and the turntable clip.

### 7. Ship it

The output folder is already a working page (`index.html`). To put the model on a real site,
copy `model.glb`, `poster.png` and `product-3d.js` and add:

```html
<script type="importmap">
{ "imports": {
    "three": "https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js",
    "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/" } }
</script>
<script type="module" src="/3d/product-3d.js"></script>

<product-3d src="/3d/serum/model.glb" poster="/3d/serum/poster.png"
            alt="Amber glass serum bottle with a cream label" yaw-limit="40"></product-3d>
```

Use the `yaw-limit` and `pitch-limit` from `report.json`. For React and Next.js, Vue,
Shopify, WooCommerce and WordPress, Webflow and Framer, AR with `<model-viewer>`,
self-hosting three.js and CSP, read `references/embedding.md`.

### 8. Hand it over

Tell the person what you made, where the files are and what they can do with it. Be honest
about one thing: the front is the photo, and the sides and back are inferred (unless a back
photo was used). Then offer one useful next step:
- a turntable clip for social posts (`shoot.py --turntable`);
- uploading the GLB to their Shopify product;
- doing the rest of the catalogue in the same style.

## Rules that keep the results good

- **Keep the turn limits** for photo-built models. The viewer stops where the inferred shape
  stops being convincing. Allow a full turn (`yaw-limit="180"`) only with a back photo or a
  real model.
- **Don't call it a scan** or claim it is the real product's exact shape. It is a faithful
  front plus a plausible volume. For product pages that is usually what customers need.
- **Keep the poster.** It shows instantly, so first paint isn't blocked, and it stays as the
  fallback when WebGL is missing or a phone runs out of GPU memory.
- **Stay within budget.** Aim for ≤ 1.5 MB per model, ≤ 150k triangles and textures ≤ 2048 px.
  `check_glb.py` warns past these limits. For production, gltf-transform can squeeze files
  further (see `references/embedding.md`), but don't send Draco-compressed files to
  Shopify.
- **Use one live viewer per screen.** For a catalogue grid, show posters in the grid and load
  the viewer on the product page, or on click.
- **Write real alt text** that describes the object (`alt="Amber glass serum bottle with a
  cream label"`), not "3D model". The viewer adds the keyboard hint itself and respects
  reduced-motion settings.
- **Only use photos the person has the right to use.** This is for their own products and
  artwork.

## Files

- `scripts/photo_to_3d.py`: photo → cut-out, mode, mesh, `model.glb`, `index.html`,
  `poster.png`, `report.json`. A `.glb` input is passed through with the same page.
- `scripts/shoot.py`: headless renders, error check, poster, phone screenshot, turntable
  GIF/MP4. `--three node_modules/three` makes it work offline.
- `scripts/check_glb.py`: checks structure, triangles, texture sizes, real-world size and
  readiness for Shopify and AR.
- `assets/product-3d.js`: the `<product-3d>` web component (studio light, contact shadow,
  drag/hover/keyboard, lazy start, poster fallback).
- `assets/page.html`: the page template `photo_to_3d.py` fills in.
- `references/modes.md`: how each mode works, its limits and its settings.
- `references/embedding.md`: recipes for each platform and framework, plus AR and
  performance.
- `references/art-direction.md`: lighting, finishes, layouts, motion, social clips.
- `references/troubleshooting.md`: symptoms and fixes.
