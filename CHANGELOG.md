# Changelog

## 1.0.0 (2026-12-14)

First release.

- `photo_to_3d.py`: one photo to `model.glb` + page, with four modes (lathe, slab, extrude,
  inflate), auto mode pick, plain-background removal, optional back photo for a full turn,
  real-world size, power-of-two textures, GLB passthrough.
- `<product-3d>` web component: studio presets, soft contact shadow, drag/hover/keyboard,
  framing that never clips, lazy start, poster fallback, reduced motion, meshopt support,
  model swapping.
- `shoot.py`: headless renders, error check, transparent poster, phone screenshot,
  turntable GIF/MP4.
- `check_glb.py`: structure, budget, Shopify and AR readiness checks.
- Every generated model passes the Khronos glTF-Validator with zero errors and warnings.
