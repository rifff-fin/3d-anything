# Modes

`photo_to_3d.py` turns the photo's outline into a closed 3D surface, then projects the photo
onto the front. The four modes differ only in how they make the volume. This file explains
how the auto pick decides, what each mode is good and bad at, and the settings that matter.

## How the auto pick decides

It measures the cut-out (all numbers land in `report.json → analysis`):

| Measure | Meaning |
|---|---|
| `fill` | share of the bounding box covered by the subject (a box front ≈ 1.0) |
| `symmetry` | how well the outline matches its own mirror image (0–1) |
| `single_span` | share of rows that cross the subject once (no gaps or holes) |
| `graphic` | share of pixels in the 12 most common colours (flat artwork ≈ 1.0) |
| `edge_ratio` | brightness at the left/right edges ÷ the middle (cylinders darken toward edges) |
| `corner_round` | top/bottom width ÷ widest width (cans and jars have rounded ends) |

Order of rules:
1. `fill ≥ 0.93`: box-like. If it is also symmetric and shaded like a cylinder
   (`edge_ratio < 0.86` or `corner_round < 0.93`), use **lathe**; otherwise **slab**.
2. `graphic ≥ 0.82`: flat artwork, so **extrude**.
3. `symmetry ≥ 0.92` and `single_span ≥ 0.95`: **lathe**.
4. Everything else: **inflate**.

When the pick is wrong, re-run with `--mode`. Common cases:
- A matte cylinder lit flat (a paper tube, a candle in soft light) may come out as **slab**.
  Force `lathe`.
- A product photo with very few colours (a white box with black text) may come out as
  **extrude**. Force `slab`.
- A symmetric organic object (a pear, a vase with handles) may come out as **lathe**.
  Lathe is right if it really is round. Handles, spouts and asymmetric bits need `inflate`.

## lathe: turned objects

Builds a surface of revolution. Each row's half-width becomes the radius at that height
(smoothed with a 5-row median and a 3-row average). The front half is projected straight
from the photo, so it matches the photo pixel for pixel. The back half shows a seamless
wrap: each row fades from its edge colour into its body colour. Flat caps close the top and
bottom.

- **Best for:** bottles, jars, cans, tubes, cups, vases, candles, lipsticks, lamps, chess
  pieces.
- **Turn limit:** ±40° by default. With `--back back.jpg`, the back hemisphere is projected
  from the second photo and the viewer allows a full turn (`yaw-limit` 180).
- **Weak spots:** anything that is not round in plan view (an oval perfume bottle looks
  round), and parts off the axis (pump nozzles, handles). Labels wrap correctly, but text near
  the silhouette edge gets compressed, just as on a real cylinder.
- **Tips:**
  - Shoot straight on, at the product's mid-height. A high camera shows the top ellipse,
    which makes the shoulders read slightly taller.
  - Use `--finish gloss` (the default) for glass and plastic, and `metal` for aluminium cans.

## slab: flat-fronted objects with straight sides

Flat front and back faces, joined by straight walls that follow the outline. The walls take
the colour of the outline pixels, stretched over the depth.

- **Best for:** boxes, books, phones, tablets, cards, frames, tiles, flat packs.
- **Depth:** `--depth` is the thickness as a fraction of the shorter side. The default is
  0.16. A cereal box is about 0.3, a book about 0.12–0.2, a phone about 0.1, a card about
  0.02.
- **Turn limit:** ±32°. With `--back` it can turn all the way.
- **Weak spots:** the side walls are plain colour, not the real side panel. If the side panel
  matters, show it in a second viewer, or keep the default limits so the side only peeks in.

## extrude: logos, icons, stickers, flat art

A thick cut-out whose edge rounds over like a coin or a candy letter. The front and back
plateaus are flat. Within `--bevel` of the outline the surface rolls down to the rim, so
highlights run along every edge.

- **Best for:** logos, wordmarks, icons, emoji, stickers, badges, game assets, flat
  illustrations.
- **Settings:**
  - `--depth`: thickness relative to the short side. The default is 0.10; use 0.06 for a
    sticker or 0.2 for a chunky letter.
  - `--bevel`: edge roundness. The default is 0.035; use 0.05–0.08 for a softer, toy-like
    look.
- **Turn limit:** ±38°.
- **Textures:** flat-colour art is stored as PNG, so edges stay crisp.
- **Weak spots:** thin strokes thinner than two bevel widths become round tubes, which
  usually looks good. Gradients and photos inside a logo are fine: they're just texture.
- **Several parts:** a wordmark with separate letters, or letters with holes ("o", "p"),
  works as is. Every part becomes its own closed piece.

## inflate: everything organic

Puffs the outline up like a cushion. The height at each point follows the distance to the
nearest edge on a round profile, so wide areas bulge and thin parts stay slim. The back is a
slightly flatter mirror of the front.

- **Best for:** shoes, sneakers, bags, food, plush toys, fruit, plants, mascots,
  characters, cars seen from the side, furniture seen from the front.
- **Depth:** `--depth` is the total thickness relative to the short side. The default is
  0.42; use 0.25 for flatter or 0.6 for rounder.
- **`--relief 0.02`–`0.05`:** pushes photo detail (folds, seams, stitching) into the surface a
  little. Use it with care: printed text gets embossed too.
- **`--back-style solid`:** paints the back a plain body colour instead of the mirrored front.
  Use it when the mirror shows reversed text or a face.
- **Turn limit:** ±28°. Inflate is the most "inferred" mode, so it stays the most
  conservative.
- **Weak spots:**
  - The shape is plausible, not measured: a shoe gets a soft rounded body, not its real sole
    profile.
  - Holes in the outline (a bag handle, the gap in a mug handle) stay open, which is correct.
    Holes hidden behind the object can't be known.

## A real 3D model instead

If the person has a GLB already (from a 3D artist, a phone scan, Shopify's iPhone scanner, or
an image-to-3D tool), pass it straight in:

```bash
python3 scripts/photo_to_3d.py chair.glb --out public/3d/chair --title "Oak chair"
python3 scripts/shoot.py public/3d/chair --poster
```

It is copied as is and gets the same page and viewer, with a full 360° turn. Pack a `.gltf`
with separate files into one `.glb` first: `npx @gltf-transform/cli copy in.gltf model.glb`.

## Resolution and file size

| Setting | Default | Effect |
|---|---|---|
| `--max-size` | 1536 | long side of the subject's texture, before rounding to a power of two (≤ 2048) |
| `--detail` | inflate 150, extrude 200, slab 70 | grid cells across the long side (flat faces need few) |
| `--no-pot` | off | keep the texture's own size instead of a power of two |

Typical results are 0.4–1.3 MB and 15–60k triangles. For production, gltf-transform with
meshopt and WebP usually brings that down to 60–200 KB (see `embedding.md`).
