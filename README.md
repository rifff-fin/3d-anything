<div align="center">

# 3d-anything

**One photo in. A real 3D model out.**

An agent skill that turns a product photo, a logo or an illustration into a real 3D model (GLB)
and a drop-in 3D viewer for your website. No 3D model, no API key, no GPU: it runs on your own
machine in about a second.

Works with Claude Code, Codex, Cursor, Gemini CLI, OpenCode and any agent that reads `SKILL.md`.

[![tests](https://github.com/rifff-fin/3d-anything/actions/workflows/ci.yml/badge.svg)](https://github.com/rifff-fin/3d-anything/actions/workflows/ci.yml)
![license MIT](https://img.shields.io/badge/license-MIT-111)
![glTF 2.0](https://img.shields.io/badge/glTF-2.0%20validated-3b7)
![offline](https://img.shields.io/badge/runs-offline-555)

[**Live demo**](https://rifff-fin.github.io/3d-anything/) · [Install](#install) · [Use it](#use-it) · [How it works](#how-it-works) · [Put it on your site](#put-it-on-your-site) · [Honest limits](#honest-limits)

<img src="docs/media/hero.gif" width="900" alt="Six 3D models, each made from a single photo: a serum bottle, a soda can, a tea box, a pop! wordmark, a donut and a rubber duck, all gently turning">

</div>

## Why I made this

I run [Fin Projukti](https://finprojukti.tech), a small studio in Bangladesh that builds e-commerce
sites and 3D websites for companies. Every client has product photos. Almost none has 3D
models, and paying a 3D artist for every product doesn't fit a small shop's budget.

So I taught my coding agent to do it. Give it one photo and you get back a 3D product that
looks right on the page. The agent checks its own work in a real browser and drops the result
into whatever stack the site uses.

## Install

**Any agent (skills CLI):**

```bash
npx skills add rifff-fin/3d-anything
```

**Claude Code plugin:**

```
/plugin marketplace add rifff-fin/3d-anything
/plugin install 3d-anything@3d-anything
```

**No Node:**

```bash
curl -fsSL https://raw.githubusercontent.com/rifff-fin/3d-anything/main/install.sh | bash
```

**Then, once:**

```bash
python3 -m pip install pillow numpy
# optional, lets the agent look at what it made (renders, poster, turntable clips):
python3 -m pip install playwright && python3 -m playwright install chromium
```

## Use it

Ask your agent in plain words:

> Make this product photo 3D for my Shopify store: `photos/serum.jpg`. It's 12 cm tall.

> Turn our logo into a 3D hero for the landing page.

> I have a front and a back photo of this perfume. Build a 360° viewer.

> Add a 3D view to every product page in `app/products`.

The agent then:
1. cuts the product out and picks how to build it;
2. makes the GLB;
3. opens it in a headless browser and looks at it from the sides;
4. fixes anything that looks off;
5. wires it into your site.

Or run the scripts yourself:

```bash
python3 skills/3d-anything/scripts/photo_to_3d.py bottle.jpg --out out/bottle --height-cm 12
python3 skills/3d-anything/scripts/shoot.py out/bottle --poster        # render, check, make the poster
cd out/bottle && python3 -m http.server                                  # open http://localhost:8000
```

## How it works

<img src="docs/media/photo-to-3d.png" width="760" alt="A photo of a serum bottle, a flat pop! logo and a rubber duck photo on the left; their 3D versions on the right">

1. **Cut out.** A transparent PNG is used as is. A photo on a plain backdrop gets its
   background removed. Busy backgrounds use `rembg` if you have it installed.
2. **Measure the outline.** The script checks mirror symmetry, how much of its box the subject
   fills, how many flat colours it has, and how it is shaded.
3. **Build a closed mesh in one of four modes:**

   | Mode | What it builds | Made for |
   |---|---|---|
   | `lathe` | turns the outline round an axis | bottles, jars, cans, cups, candles |
   | `slab` | flat faces with straight sides | boxes, books, phones, cards |
   | `extrude` | thick cut-out with rounded edges | logos, icons, stickers, flat art |
   | `inflate` | soft, cushion-like volume | shoes, food, toys, bags, mascots |

4. **Project the photo** onto the front, so the front looks exactly like your photo. The back
   comes from a second photo if you have one, or it is filled in seamlessly.
5. **Write a glTF 2.0 `.glb`** in real-world metres, plus a page, a poster and a report.
6. **Look at it.** `shoot.py` renders it in headless Chrome, fails on console errors and saves
   left, front and right views for the agent (or you) to check.

## What you get

| File | What it is |
|---|---|
| `model.glb` | a real glTF 2.0 model in true scale. Works in Shopify product media, `<model-viewer>`/AR, three.js, Blender. |
| `product-3d.js` | the `<product-3d>` web component: studio light, soft contact shadow, drag/hover/keyboard, framing that never clips, lazy start, poster fallback, reduced-motion support |
| `index.html` | a ready-to-share product page |
| `poster.png` | transparent first frame, for instant paint, SEO and devices without WebGL |
| `report.json` | the mode it picked and why, size, triangles, warnings |

## Numbers

From the demo models in this repo, on a laptop CPU:

| Demo | Mode | Build time | `model.glb` | after `gltf-transform optimize` |
|---|---|---|---|---|
| Serum bottle (front + back photo) | lathe | 0.95 s | 722 KB | 78 KB |
| Soda can (JPG on grey) | lathe | 0.63 s | 733 KB | 88 KB |
| Tea box | slab | 0.71 s | 591 KB | 28 KB |
| pop! wordmark | extrude | 0.71 s | 737 KB | 66 KB |
| Donut | inflate | 0.86 s | 1285 KB | 243 KB |
| Rubber duck (JPG) | inflate | 0.71 s | 692 KB | 98 KB |

Every model here passes the [Khronos glTF-Validator](https://github.com/KhronosGroup/glTF-Validator)
with zero errors and zero warnings. CI rebuilds, renders and validates them on every push.

## Put it on your site

```html
<script type="importmap">
{ "imports": {
    "three": "https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js",
    "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/" } }
</script>
<script type="module" src="/3d/product-3d.js"></script>

<product-3d src="/3d/serum/model.glb" poster="/3d/serum/poster.png"
            alt="Amber glass serum bottle with a cream label"></product-3d>
```

There are copy-paste recipes for Next.js, Vue, Svelte, Astro, Shopify (product media or a theme
section), WooCommerce, Webflow and Framer, React Three Fiber and AR with `<model-viewer>` in
[`references/embedding.md`](skills/3d-anything/references/embedding.md).

## Honest limits

- **It isn't a scanner.** The front is your photo, but the sides and back are rebuilt, not
  measured. The viewer only turns as far as the shape stays believable, unless you add a back
  photo.
- **It needs a clean shot:** one object per photo, seen from the front, on a plain background
  or as a transparent PNG.
- **It can't guess hidden parts,** such as a handle at the back or the inside of a bag. For a
  true 360° of an irregular object, use a real 3D model. The same viewer presents those too
  (`photo_to_3d.py model.glb`).

## Ideas for next

- Depth maps from any depth model, for more accurate organic shapes.
- Front plus side photos, for boxes with printed sides.
- USDZ export, for iOS AR without a converter.
- A batch mode for whole catalogues.

Pull requests are welcome, and so are photos that confuse the mode picker (please read
[CONTRIBUTING.md](CONTRIBUTING.md)).

## License

MIT © 2026 [Abdullah Al Rifat](https://abdullahalrifat.me). Built on [three.js](https://threejs.org)
and [glTF 2.0](https://www.khronos.org/gltf/).

If this saves you a 3D artist's invoice, a ⭐ helps other people find it.
