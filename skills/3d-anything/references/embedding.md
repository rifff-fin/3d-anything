# Putting it on a real site

`photo_to_3d.py` writes a folder that works as is (`index.html`). This file covers putting
the model into an existing site or store. Pick the section for the person's stack. Every
recipe uses the same three files: `model.glb`, `poster.png` and `product-3d.js`.

Contents: plain HTML · first paint and SEO · React / Next.js · Vue / Nuxt · Svelte ·
Astro · Shopify · WooCommerce / WordPress · Webflow, Framer, Wix, Squarespace ·
hosting files free · AR with model-viewer · React Three Fiber · self-hosting three.js and
CSP · smaller files for production · performance checklist

## Plain HTML

```html
<script type="importmap">
{ "imports": {
    "three": "https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js",
    "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/" } }
</script>
<script type="module" src="/3d/product-3d.js"></script>

<product-3d src="/3d/serum/model.glb" poster="/3d/serum/poster.png"
            alt="Amber glass serum bottle with a cream label"
            yaw-limit="40" pitch-limit="12" style="max-width:520px"></product-3d>
```

- A page needs only one import map, so put it before any module script.
- If the page already maps `three`, reuse that mapping. Any three.js from r163 up works.
- The element sizes itself from its width and `--p3d-aspect`, which defaults to `4 / 5`.
  For a landscape logo use `style="--p3d-aspect: 16 / 9"`.

## First paint and SEO: give it a light-DOM image

Before the script loads, a custom element is an empty inline box. To show the product
straight away, help the Largest Contentful Paint (LCP) and let search engines see an image
with alt text, put an `<img>` inside the element:

```html
<style>
  product-3d { display: block; aspect-ratio: 4 / 5; }
  product-3d > img { width: 100%; height: 100%; object-fit: contain; }
</style>
<product-3d src="/3d/serum/model.glb" poster="/3d/serum/poster.png" alt="Amber serum bottle">
  <img src="/3d/serum/poster.png" alt="Amber serum bottle" width="800" height="1000">
</product-3d>
```

Once the element upgrades, its shadow DOM takes over, and the same poster stays until the
first 3D frame is ready. If WebGL is missing, the poster simply stays.

## React / Next.js

In a bundled app, install three and let the bundler resolve it, so no import map is needed.
three's `package.json` maps `three/addons/*`, so the component's imports resolve as written.

```bash
npm i three
cp product-3d.js src/components/product-3d.js
```

```tsx
// src/components/Product3D.tsx
'use client';
import { useEffect } from 'react';

export default function Product3D(props: { src: string; poster: string; alt: string; yawLimit?: number }) {
  useEffect(() => { import('./product-3d.js'); }, []); // client only: registers <product-3d>
  return (
    <product-3d src={props.src} poster={props.poster} alt={props.alt}
                yaw-limit={props.yawLimit ?? 35} style={{ display: 'block', maxWidth: 520 }}>
      <img src={props.poster} alt={props.alt} style={{ width: '100%', height: 'auto' }} />
    </product-3d>
  );
}
```

For TypeScript, add a declaration once (React 19 shown):

```ts
// src/types/product-3d.d.ts
import type { DetailedHTMLProps, HTMLAttributes } from 'react';
declare module 'react' {
  namespace JSX {
    interface IntrinsicElements {
      'product-3d': DetailedHTMLProps<HTMLAttributes<HTMLElement>, HTMLElement> & {
        src?: string; poster?: string; alt?: string; preset?: 'studio' | 'warm' | 'night' | 'mono';
        'yaw-limit'?: number | string; 'pitch-limit'?: number | string;
        interaction?: 'drag' | 'hover' | 'none'; autoplay?: 'off'; hint?: string; eager?: boolean;
      };
    }
  }
}
```

Put the model and poster in `public/3d/...`. The element renders on the server as a plain
tag with the `<img>` inside, then upgrades on the client.

## Vue / Nuxt

Tell the compiler that `product-3d` is a custom element. In Vite:
`vue({ template: { compilerOptions: { isCustomElement: (t) => t === 'product-3d' } } })`.
In Nuxt `nuxt.config.ts`:
`vue: { compilerOptions: { isCustomElement: (t) => t === 'product-3d' } }`.

```vue
<script setup>
import { onMounted } from 'vue';
onMounted(() => import('@/components/product-3d.js'));
</script>
<template>
  <product-3d src="/3d/serum/model.glb" poster="/3d/serum/poster.png" alt="Amber serum bottle" yaw-limit="40" />
</template>
```

## Svelte / SvelteKit

```svelte
<script>
  import { onMount } from 'svelte';
  onMount(() => import('$lib/product-3d.js'));
</script>
<product-3d src="/3d/serum/model.glb" poster="/3d/serum/poster.png" alt="Amber serum bottle" yaw-limit="40"></product-3d>
```

## Astro

```astro
<product-3d src="/3d/serum/model.glb" poster="/3d/serum/poster.png" alt="Amber serum bottle" yaw-limit="40"></product-3d>
<script>import '../components/product-3d.js';</script>
```

Astro bundles the script and resolves `three` from `node_modules`.

## Shopify

**The simplest route is product media.** In the admin, open the product and go to
**Media → Add file**, then upload `model.glb`.

- Shopify accepts GLB and USDZ up to 500 MB and leaves files under 15 MB untouched.
- It creates the USDZ copy that iPhone AR needs, so most themes show a 3D viewer and a
  "View in your space" button automatically.
- Pass `--height-cm` so AR shows true size.
- Upload the uncompressed GLB this skill writes, not a Draco-compressed one: Shopify's USDZ
  conversion often fails on Draco.

**For the studio look in a theme section**, upload `product-3d.js` under
**Online Store → Themes → Edit code → Assets**. Then add this inside `<head>` in
`layout/theme.liquid`:

```liquid
<script type="importmap">
{ "imports": {
    "three": "https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js",
    "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/" } }
</script>
<script type="module" src="{{ 'product-3d.js' | asset_url }}"></script>
```

Then, in a product section or snippet, use the 3D media already on the product:

```liquid
{%- for media in product.media -%}
  {%- if media.media_type == 'model' -%}
    {%- assign glb = media.sources | where: 'format', 'glb' | first -%}
    <product-3d src="{{ glb.url }}" poster="{{ media.preview_image | image_url: width: 1200 }}"
                alt="{{ media.alt | default: product.title | escape }}" yaw-limit="40"></product-3d>
    {%- break -%}
  {%- endif -%}
{%- endfor -%}
```

## WooCommerce / WordPress

By default WordPress refuses `.glb` uploads. In a child theme's `functions.php`:

```php
add_filter('upload_mimes', function ($types) {
    $types['glb'] = 'model/gltf-binary';
    return $types;
});

add_action('wp_head', function () { ?>
<script type="importmap">
{ "imports": {
    "three": "https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js",
    "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/" } }
</script>
<script type="module" src="<?php echo esc_url( get_stylesheet_directory_uri() . '/product-3d.js' ); ?>"></script>
<?php });
```

Put `product-3d.js` in the child theme folder. Then add the element to the product
description, using the Text tab or a Custom HTML block. Some hosts still reject the file
type. In that case, upload the GLB with the host's file manager or SFTP into
`wp-content/uploads/3d/`.

## Webflow, Framer, Wix, Squarespace

1. In the site's custom code for `<head>`, paste the import map and the module script.
2. Add an Embed or Code block containing the `<product-3d>` tag.
3. If the builder won't host `.glb` or `.js` files, use the free hosting below.

## Hosting the files for free

Commit the output folder to any public GitHub repo. jsDelivr then serves its files with CORS
and the right MIME types:

```
https://cdn.jsdelivr.net/gh/<user>/<repo>@main/3d/serum/model.glb
https://cdn.jsdelivr.net/gh/<user>/<repo>@main/3d/product-3d.js
```

GitHub Pages also works: turn it on for the repo and each output folder becomes a live demo
page.

## AR on phones with model-viewer

`<product-3d>` is built for a studio look on the page. For a "View in your room" AR button,
use Google's `<model-viewer>` with the same GLB. On iOS it builds the USDZ for Quick Look by
itself when you don't pass `ios-src`.

```html
<script type="module" src="https://cdn.jsdelivr.net/npm/@google/model-viewer@4.4.0/dist/model-viewer.min.js"></script>
<model-viewer src="/3d/serum/model.glb" poster="/3d/serum/poster.png" alt="Amber serum bottle"
              ar ar-modes="webxr scene-viewer quick-look" camera-controls touch-action="pan-y"
              shadow-intensity="1" environment-image="neutral"
              min-camera-orbit="-40deg 70deg auto" max-camera-orbit="40deg 100deg auto"
              style="width:100%;aspect-ratio:4/5"></model-viewer>
```

Keep the orbit limits close to the `yaw-limit` in `report.json` for photo-built models. Drop
them when there is a back photo or a real model. AR shows true size only if the model was
built with `--height-cm`.

## React Three Fiber

If the site already uses R3F, load the GLB there instead (`@react-three/fiber` 9,
`@react-three/drei` 10):

```jsx
import { Canvas } from '@react-three/fiber';
import { useGLTF, PresentationControls, ContactShadows, Environment, Bounds } from '@react-three/drei';

function Model() {
  const { scene } = useGLTF('/3d/serum/model.glb'); // bottom sits on y = 0, real-world metres
  return <primitive object={scene} />;
}

export default function ProductHero() {
  return (
    <Canvas dpr={[1, 2]} camera={{ fov: 26, position: [0, 0.1, 1] }}>
      <Environment preset="studio" />
      <PresentationControls global snap polar={[-0.2, 0.2]} azimuth={[-0.7, 0.7]}>
        <Bounds fit clip observe margin={1.2}><Model /></Bounds>
      </PresentationControls>
      <ContactShadows position={[0, 0, 0]} opacity={0.35} blur={2.5} scale={0.6} far={0.4} />
    </Canvas>
  );
}
```

`azimuth={[-0.7, 0.7]}` (±40°) keeps photo-built models within their honest range.

## Self-hosting three.js and CSP

```bash
npm i three@0.187.0
mkdir -p public/vendor/three && cp -r node_modules/three/build node_modules/three/examples/jsm public/vendor/three/
```

```html
<script type="importmap">
{ "imports": { "three": "/vendor/three/build/three.module.js", "three/addons/": "/vendor/three/jsm/" } }
</script>
```

With a Content-Security-Policy, the viewer needs:
- `script-src` to allow your origin or `cdn.jsdelivr.net`;
- `connect-src` to allow the GLB's origin plus `blob:`;
- `img-src` to allow `blob:` and `data:` (embedded textures are decoded from blobs).

## Smaller files for production

```bash
npx @gltf-transform/cli optimize model.glb model.web.glb --compress meshopt --texture-compress webp
```

This typically cuts the file about 10× (a 700 KB bottle becomes about 70 KB) with no visible
change. `<product-3d>` loads meshopt files out of the box. Keep the uncompressed `model.glb`
for Shopify uploads and AR.

## Performance checklist

- One live viewer per screen. In grids, show `poster.png` and load the viewer on the product
  page, or on click or hover by setting `src` later.
- The element starts only when it is within 300 px of the viewport. It pauses off screen and
  in background tabs, and caps pixel ratio at 2.
- Reserve space with `aspect-ratio`, which the element sets itself, so nothing shifts.
- Preload the poster if it is the LCP image: `<link rel="preload" as="image" href="poster.png">`.
- Run `check_glb.py` and keep models ≤ 1.5 MB (≤ 200 KB after optimize).
