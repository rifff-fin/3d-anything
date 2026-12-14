# Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `The background is not plain` | busy or gradient backdrop | Use a transparent PNG (phone "lift subject", remove.bg, Canva, Photoshop), or `pip install rembg` and re-run. |
| `I could not find a subject` | subject is the same colour as the backdrop, or the photo is the subject (a full-bleed image) | Use a cut-out PNG. For a full-bleed artwork or poster, crop it and use `--mode slab`. |
| A grey blob under the product | floor shadow kept as part of the subject | Raise `--bg-tol` (try 40–70), or use a cut-out PNG. |
| White product loses its edges or label | backdrop is the same white as the product | Lower `--bg-tol` (12–16), or shoot on light grey or use a cut-out PNG. |
| Coloured fringe round the edge | soft cut-out edge mixed with the old background | A cleaner cut-out fixes it. The texture bleed already hides most of it. |
| Wrong mode (round thing became a box, photo became a logo) | auto pick is a heuristic | Re-run with `--mode lathe/slab/extrude/inflate`. See `modes.md`. |
| Back shows mirrored text or a mirrored face | default back is a mirror of the front | Use `--back-style solid`, or pass `--back back.jpg`. |
| Label text looks soft | source photo is small, or the product fills little of it | Use a larger photo. Raise `--max-size 2048`. Crop the photo closer before running. |
| Sides look smeared when turned | turned beyond what one photo can show | Keep the default `yaw-limit`, or add a back photo for lathe and slab. |
| Inflate looks like a pillow | default depth is generic | Lower `--depth` (0.25–0.35). Add `--relief 0.03` for surface detail. |
| Logo edges look blocky | low mesh detail for thin strokes | Raise `--detail 220`. Use a bigger source PNG. |
| File too big | high detail and large texture | Lower `--detail` or `--max-size`, or run gltf-transform `optimize` (see `embedding.md`). |
| Page shows only the poster | three.js didn't load (no import map, CSP, offline) or WebGL is unavailable | Open the console: `[product-3d] ...` names the cause. Add the import map, allow the CDN or self-host (see `embedding.md`). |
| `three.js did not load` in a bundled app | product-3d.js loaded without `three` installed | `npm i three` and import `product-3d.js` through the bundler. |
| Model loads but looks dark | site sets a dark `color-scheme` or the preset doesn't fit | Use `preset="studio"` or raise `exposure="1.15"`. |
| Viewer is 0 px tall | parent is `display:flex` without width, or the element is `inline` before upgrade | Give it a width (`width:100%` or a max-width). See the first-paint snippet in `embedding.md`. |
| Scrolling on phones is blocked | custom CSS overrode `touch-action` | Keep `touch-action: pan-y` (the default), so vertical swipes scroll the page. |
| `shoot.py` can't find a browser | Playwright browser not installed | Run `python3 -m playwright install chromium`, or `--chrome "/path/to/chrome"`. |
| `shoot.py` fails offline | renders load three.js from the CDN | Run `npm i three` and pass `--three node_modules/three`. |
| Shopify: "Failed to convert model to USDZ" | Draco-compressed GLB | Upload the uncompressed `model.glb` from `photo_to_3d.py`. |
| AR shows the product at the wrong size | real size wasn't given | Re-run with `--height-cm`. |
