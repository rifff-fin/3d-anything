# Art direction

The difference between "a 3D model on a page" and "that looks expensive" is mostly light,
restraint and framing. Defaults are tuned for clean e-commerce. This file covers when to
change them.

## Presets (`--preset` or `preset="..."`)

| Preset | Light | Page background | Use for |
|---|---|---|---|
| `studio` | neutral key, cool rim, soft shadow | warm-grey radial | most products, catalogues, white-label shops |
| `warm` | golden key and rim | cream to peach | food, cosmetics, candles, handmade, gifts |
| `night` | dim key, strong blue rim | deep navy | tech, drinks, fragrance, launch pages |
| `mono` | flat, even | pure white | marketplaces that require white backgrounds, documentation |

Change exposure without changing the preset with `exposure="1.1"` on the element.

## Finishes (`--finish`)

| Finish | Roughness / metal / clearcoat | Looks like |
|---|---|---|
| `gloss` | 0.32 / 0 / 0.55 | glass, glossy plastic, lacquer, candy letters |
| `satin` | 0.55 / 0 / 0 | coated paper boxes, soft plastics, fabric with sheen |
| `matte` | 0.85 / 0 / 0 | kraft paper, unglazed ceramic, cotton, food |
| `metal` | 0.30 / 0.55 / 0.3 | cans, foil, chrome caps, jewellery |

The photo already contains its own highlights. Live highlights on top of it are what make
the object read as 3D when it moves, so don't remove them. If a product looks plasticky, step
down one level (gloss to satin to matte).

## Framing and size

- The viewer frames the object so it never clips at any angle it can reach, with about
  10% breathing room.
- The page uses an aspect ratio matched to the object (`--p3d-aspect`). On product pages,
  match the image gallery's aspect so the 3D view and the photos line up.
- Product heroes look best when the object takes 55–70% of the viewport height on desktop
  and the full width on phones.

## Motion

The defaults are a slow idle sway (about ±20°), a 1–2% float and hover parallax on desktop.
Dragging takes over, and idle motion comes back after 2 seconds.

- **Calm layouts, catalogues, many items:** use `autoplay="off"`, so it moves only when
  touched.
- **Hero sections:** keep autoplay on. Motion draws the eye to the product.
- **Ambient decoration:** use `interaction="hover"` (follows the cursor, no drag) or
  `interaction="none"`.
- **Turn limits:** keep `yaw-limit` small (25–30) for inflate models, and only use
  `yaw-limit="180"` with a back photo.
- **Reduced motion:** when the visitor has it set, idle motion and float switch off. Never
  override that.

## Layout recipes

**Split hero (text left, product right):**

```html
<section style="display:grid;grid-template-columns:1.1fr 1fr;align-items:center;gap:4vw;min-height:80vh;padding:0 6vw">
  <div><h1>Saffron Glow Serum</h1><p>Brightening face oil, 30 ml.</p><a href="/buy">Buy now</a></div>
  <product-3d src="/3d/serum/model.glb" poster="/3d/serum/poster.png" alt="Amber serum bottle" preset="warm"></product-3d>
</section>
```

On phones, stack the columns and put the product first.

**Product gallery:** show the poster as the gallery's first image. Make the second
thumbnail a "3D" chip that swaps in the viewer, so the page loads light and 3D is one tap
away.

**Colourways:** build one model per colour photo and switch `src` on a swatch click. The
element reloads the model and keeps its framing and lighting:

```js
swatch.addEventListener('click', () => viewer.setAttribute('src', `/3d/serum-${swatch.dataset.color}/model.glb`));
```

**Logo hero:** use extrude mode with `preset="night"`, `--p3d-aspect: 16/9` and a wide
section. Candy-letter wordmarks read well large.

## Turntable clips for social posts and READMEs

```bash
python3 scripts/shoot.py public/3d/serum --turntable --frames 96 --size 1080x1350
```

This writes `shots/turntable.mp4` (H.264, needs ffmpeg) and `shots/turntable.gif` (half
size). The 1080×1350 size is the 4:5 portrait that Instagram and LinkedIn show largest. Use
`--size 1080x1080` for square or `1080x1920` for Reels and Shorts. The clip sways within the
model's own turn limits, so it stays honest. Light it with the same preset as the page.

## Photos that make better 3D

- **Light it evenly.** Use soft, even light from the front. Hard reflections bake into the
  texture and stay put while live highlights move.
- **Shoot straight on, at mid-height.** Lathe and slab assume a front view.
- **Fill the frame.** The subject should be 60–80% of the frame, with a little space on
  every side.
- **Use a plain backdrop or a transparent PNG.** White or light grey works best.
- **Shoot the back too,** for anything people will want to turn all the way round.
