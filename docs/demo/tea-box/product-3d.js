/*!
 * <product-3d>, the viewer from 3d-anything
 * https://github.com/rifff-fin/3d-anything  ·  MIT License  ·  (c) 2026 Abdullah Al Rifat
 *
 * One custom element that shows a GLB the way a product photographer would:
 * studio light, a soft contact shadow, gentle motion, drag to turn.
 *
 * Put three.js on the page once with an import map, then load this file:
 *
 *   <script type="importmap">
 *   { "imports": {
 *       "three": "https://cdn.jsdelivr.net/npm/three@0.187.0/build/three.module.js",
 *       "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.187.0/examples/jsm/" } }
 *   </script>
 *   <script type="module" src="product-3d.js"></script>
 *
 *   <product-3d src="model.glb" poster="poster.png" alt="Amber serum bottle"></product-3d>
 *
 * Attributes
 *   src           GLB/glTF url (required)
 *   poster        image shown instantly and kept if WebGL is unavailable
 *   alt           what the object is, for screen readers
 *   preset        studio | warm | night | mono            (default studio)
 *   yaw-limit     how far it turns left/right, degrees    (default 35; 180 = all the way)
 *   pitch-limit   how far it tilts, degrees               (default 12)
 *   interaction   drag | hover | none                     (default drag)
 *   autoplay      "off" stops the idle sway
 *   exposure      number, overrides the preset
 *   hint          text of the hint pill ("" hides it)
 *   eager         start at once instead of when scrolled near
 * CSS: --p3d-aspect (default 4 / 5), --p3d-hint-bg, --p3d-hint-color, --p3d-focus
 * JS:  el.ready (Promise<boolean>), el.setView(yawDeg, pitchDeg), el.freeze(bool), el.renderNow()
 * Events: "load", "error"
 */

const PRESETS = {
  studio: { exposure: 1.0, env: 0.95, key: 2.0, keyColor: 0xffffff, rim: 2.4, rimColor: 0xe6edff, shadow: 0.32 },
  warm: { exposure: 1.05, env: 0.85, key: 2.3, keyColor: 0xffe7cc, rim: 2.8, rimColor: 0xffc48a, shadow: 0.36 },
  night: { exposure: 0.95, env: 0.55, key: 1.5, keyColor: 0xd6e2ff, rim: 4.2, rimColor: 0x86aaff, shadow: 0.5 },
  mono: { exposure: 1.0, env: 1.05, key: 1.6, keyColor: 0xffffff, rim: 1.4, rimColor: 0xffffff, shadow: 0.26 },
};

const CSS = `
:host { display: block; position: relative; width: 100%; aspect-ratio: var(--p3d-aspect, 4 / 5);
  outline: none; touch-action: pan-y; -webkit-tap-highlight-color: transparent; }
:host(:focus-visible) { outline: 2px solid var(--p3d-focus, #4c8dff); outline-offset: 4px; border-radius: 12px; }
.stage { position: absolute; inset: 0; }
img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: contain;
  transition: opacity .6s ease; pointer-events: none; user-select: none; -webkit-user-drag: none; }
canvas { position: absolute; inset: 0; width: 100%; height: 100%; display: block; opacity: 0;
  transition: opacity .6s ease; cursor: grab; touch-action: pan-y; }
canvas.on { opacity: 1; }
:host([dragging]) canvas { cursor: grabbing; }
:host([interaction="none"]) canvas { cursor: default; }
.hint { position: absolute; left: 50%; bottom: 5%; transform: translateX(-50%);
  font: 500 12px/1 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif; letter-spacing: .02em;
  color: var(--p3d-hint-color, rgba(18, 18, 24, .74)); background: var(--p3d-hint-bg, rgba(255, 255, 255, .64));
  -webkit-backdrop-filter: blur(8px); backdrop-filter: blur(8px); padding: 7px 12px; border-radius: 999px;
  opacity: 0; transition: opacity .6s ease; pointer-events: none; white-space: nowrap; }
.hint.on { opacity: 1; }
@media (prefers-reduced-motion: reduce) { img, canvas, .hint { transition: none; } }
`;

const DEG = Math.PI / 180;

function softClamp(v, lim) {
  if (lim >= 180) return v;
  const a = Math.abs(v);
  if (a <= lim) return v;
  return Math.sign(v) * Math.min(lim * 1.15, lim + (a - lim) * 0.25);
}

class Product3D extends HTMLElement {
  static get observedAttributes() {
    return ['src', 'poster', 'alt', 'preset', 'exposure', 'hint'];
  }

  constructor() {
    super();
    const root = this.attachShadow({ mode: 'open' });
    root.innerHTML = `<style>${CSS}</style><div class="stage" part="stage">` +
      `<img part="poster" alt="" decoding="async"><canvas part="canvas"></canvas>` +
      `<div class="hint" part="hint" aria-hidden="true"></div></div>`;
    this._img = root.querySelector('img');
    this._canvas = root.querySelector('canvas');
    this._hintEl = root.querySelector('.hint');
    this._s = { yaw: 0, pitch: 0, tYaw: 0, tPitch: 0, bob: 0, lastInput: -1e9, dragging: false, hover: null, frozen: false };
    this._motion = !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;
    this._fine = !!window.matchMedia?.('(pointer: fine)').matches;
    this.ready = new Promise((resolve) => (this._resolveReady = resolve));
    this._tick = this._tick.bind(this);
  }

  connectedCallback() {
    if (!this.hasAttribute('role')) this.setAttribute('role', 'img');
    this.setAttribute('aria-roledescription', '3D model');
    if (!this.hasAttribute('tabindex') && this.getAttribute('interaction') !== 'none') this.tabIndex = 0;
    this._syncAlt();
    this._syncPoster();
    this._hintEl.textContent = this.getAttribute('hint') ?? 'Drag to rotate';
    this._onVis = () => this._loop();
    document.addEventListener('visibilitychange', this._onVis);
    if ('IntersectionObserver' in window && !this.hasAttribute('eager')) {
      this._io = new IntersectionObserver((entries) => {
        this._visible = entries.some((e) => e.isIntersecting);
        if (this._visible && !this._started) this._start();
        this._loop();
      }, { rootMargin: '300px' });
      this._io.observe(this);
    } else {
      this._visible = true;
      this._start();
    }
  }

  disconnectedCallback() {
    this._io?.disconnect();
    this._ro?.disconnect();
    document.removeEventListener('visibilitychange', this._onVis);
    this._teardown();
  }

  attributeChangedCallback(name, oldV, newV) {
    if (oldV === newV) return;
    if (name === 'alt') this._syncAlt();
    else if (name === 'poster') this._syncPoster();
    else if (name === 'hint') this._hintEl.textContent = newV ?? 'Drag to rotate';
    else if ((name === 'preset' || name === 'exposure') && this._scene) this._applyPreset();
    else if (name === 'src' && this._pivot && newV) this._loadModel(newV).catch((err) => this._fail('could not load ' + newV, err));
  }

  // ------------------------------------------------------------------ public API
  setView(yawDeg = 0, pitchDeg = 0) {
    Object.assign(this._s, { yaw: yawDeg, tYaw: yawDeg, pitch: pitchDeg, tPitch: pitchDeg, bob: 0 });
    this.renderNow();
  }

  freeze(on = true) {
    this._s.frozen = !!on;
    this._loop();
    this.renderNow();
  }

  renderNow() {
    if (!this._renderer) return;
    this._apply();
    this._renderer.render(this._scene, this._camera);
  }

  // ------------------------------------------------------------------ setup
  async _start() {
    this._started = true;
    const src = this.getAttribute('src');
    if (!src) return this._fail('no src attribute');
    let THREE, GLTFLoader, RoomEnvironment, MeshoptDecoder;
    try {
      THREE = await import('three');
      ({ GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js'));
      ({ RoomEnvironment } = await import('three/addons/environments/RoomEnvironment.js'));
      // lets gltf-transform's meshopt-compressed files load too (small, optional)
      ({ MeshoptDecoder } = await import('three/addons/libs/meshopt_decoder.module.js').catch(() => ({})));
    } catch (err) {
      return this._fail('three.js did not load. Add the import map from the docs to this page.', err);
    }
    this.T = THREE;

    let renderer;
    try {
      renderer = new THREE.WebGLRenderer({ canvas: this._canvas, antialias: true, alpha: true,
        powerPreference: 'high-performance' });
    } catch (err) {
      return this._fail('WebGL is not available; showing the poster instead.', err);
    }
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.NeutralToneMapping;
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setClearColor(0x000000, 0);
    this._renderer = renderer;
    this._canvas.addEventListener('webglcontextlost', (e) => {
      e.preventDefault();
      this._canvas.classList.remove('on');
      this._img.style.opacity = '1';
    });

    const scene = new THREE.Scene();
    const pmrem = new THREE.PMREMGenerator(renderer);
    const room = new RoomEnvironment();
    this._envRT = pmrem.fromScene(room, 0.04);
    scene.environment = this._envRT.texture;
    room.dispose?.();
    pmrem.dispose();
    this._scene = scene;
    this._camera = new THREE.PerspectiveCamera(26, 1, 0.01, 100);

    this._key = new THREE.DirectionalLight(0xffffff, 2);
    this._rim = new THREE.DirectionalLight(0xffffff, 2);
    scene.add(this._key, this._rim);
    this._loader = new GLTFLoader();
    if (MeshoptDecoder) this._loader.setMeshoptDecoder(MeshoptDecoder);
    this._pivot = new THREE.Group();
    scene.add(this._pivot);

    // soft contact shadow: a radial gradient on the floor
    const c = document.createElement('canvas');
    c.width = c.height = 128;
    const g = c.getContext('2d');
    const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
    grd.addColorStop(0, 'rgba(0,0,0,1)');
    grd.addColorStop(0.42, 'rgba(0,0,0,0.5)');
    grd.addColorStop(1, 'rgba(0,0,0,0)');
    g.fillStyle = grd;
    g.fillRect(0, 0, 128, 128);
    const shadowTex = new THREE.CanvasTexture(c);
    shadowTex.colorSpace = THREE.SRGBColorSpace;
    this._shadow = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({
      map: shadowTex, transparent: true, depthWrite: false, toneMapped: false, color: 0x000000 }));
    this._shadow.rotation.x = -Math.PI / 2;
    this._shadow.renderOrder = -1;
    scene.add(this._shadow);

    try {
      await this._loadModel(src);
    } catch (err) {
      return this._fail('could not load ' + src, err);
    }
    if (!this.isConnected) return;
    this._applyPreset();
    this._bind();
    this._ro = new ResizeObserver(() => this._resize());
    this._ro.observe(this);
    this._resize();
    this.renderNow();
    this._canvas.classList.add('on');
    this._img.style.opacity = '0';
    if (this._hintEl.textContent && this.getAttribute('interaction') !== 'none') {
      this._hintEl.classList.add('on');
      this._hintTimer = setTimeout(() => this._hintEl.classList.remove('on'), 3800);
    }
    this._loop();
    this._resolveReady(true);
    this.dispatchEvent(new Event('load'));
  }

  async _loadModel(src) {
    const THREE = this.T;
    const gltf = await this._loader.loadAsync(src);
    const model = gltf.scene;
    const box = new THREE.Box3().setFromObject(model);
    const size = box.getSize(new THREE.Vector3());
    model.position.sub(box.getCenter(new THREE.Vector3()));
    const maxAniso = this._renderer.capabilities.getMaxAnisotropy();
    model.traverse((o) => {
      if (!o.isMesh) return;
      for (const m of Array.isArray(o.material) ? o.material : [o.material]) if (m.map) m.map.anisotropy = maxAniso;
    });
    for (const old of [...this._pivot.children]) {
      this._pivot.remove(old);
      old.traverse((o) => {
        o.geometry?.dispose?.();
        for (const m of o.material ? (Array.isArray(o.material) ? o.material : [o.material]) : []) {
          for (const k in m) if (m[k] && m[k].isTexture) m[k].dispose();
          m.dispose?.();
        }
      });
    }
    this._pivot.add(model);
    this._size = size;
    this._shadowBase = new THREE.Vector2(size.x * 1.2, Math.max(size.z, size.x * 0.3) * 1.7);
    if (this._camera.aspect) this._fit();
    this.renderNow();
  }

  _applyPreset() {
    const p = PRESETS[this.getAttribute('preset')] || PRESETS.studio;
    const ex = parseFloat(this.getAttribute('exposure'));
    this._renderer.toneMappingExposure = Number.isFinite(ex) ? ex : p.exposure;
    this._scene.environmentIntensity = p.env;
    this._key.intensity = p.key;
    this._key.color.setHex(p.keyColor);
    this._rim.intensity = p.rim;
    this._rim.color.setHex(p.rimColor);
    if (this._shadow) this._shadow.material.opacity = p.shadow;
    this.renderNow();
  }

  _resize() {
    const r = this.getBoundingClientRect();
    const w = Math.max(1, Math.round(r.width));
    const h = Math.max(1, Math.round(r.height));
    this._renderer.setSize(w, h, false);
    this._camera.aspect = w / h;
    this._fit();
    this.renderNow();
  }

  _limits() {
    const yaw = parseFloat(this.getAttribute('yaw-limit'));
    const pitch = parseFloat(this.getAttribute('pitch-limit'));
    return { yaw: Number.isFinite(yaw) ? yaw : 35, pitch: Number.isFinite(pitch) ? pitch : 12 };
  }

  _fit() {
    // Find the closest camera distance that keeps every corner of the object in frame
    // for every angle the viewer can turn to (perspective included).
    const T = this.T;
    const s = this._size;
    const lim = this._limits();
    const cam = this._camera;
    const vt = Math.tan((cam.fov * DEG) / 2);
    const ht = vt * cam.aspect;
    const m = 1.1;
    const hx = s.x / 2, hy = (s.y / 2) * 1.03, hz = s.z / 2;
    const yaws = lim.yaw >= 90
      ? Array.from({ length: 12 }, (_, i) => i * 30)
      : [-lim.yaw, -lim.yaw / 2, 0, lim.yaw / 2, lim.yaw];
    const pitches = [-lim.pitch, 0, lim.pitch];
    const tilt = 5 * DEG, ct = Math.cos(tilt), st = Math.sin(tilt);
    const q = new T.Quaternion(), e = new T.Euler(), v = new T.Vector3();
    let d = 0;
    for (const yw of yaws) {
      for (const pt of pitches) {
        q.setFromEuler(e.set(pt * DEG, yw * DEG, 0, 'XYZ'));
        for (let c = 0; c < 8; c++) {
          v.set(c & 1 ? hx : -hx, c & 2 ? hy : -hy, c & 4 ? hz : -hz).applyQuaternion(q);
          const yv = v.y * ct - v.z * st;
          const zv = v.y * st + v.z * ct;
          d = Math.max(d, zv + (Math.abs(v.x) * m) / ht, zv + (Math.abs(yv) * m) / vt);
        }
      }
    }
    cam.position.set(0, st * d, ct * d);
    cam.lookAt(0, 0, 0);
    cam.near = d / 100;
    cam.far = d * 10;
    cam.updateProjectionMatrix();
    this._key.position.set(-1.6 * d, 1.8 * d, 1.4 * d);
    this._rim.position.set(1.4 * d, 0.9 * d, -1.6 * d);
    this._floorY = -s.y / 2;
  }

  _apply() {
    const s = this._s;
    if (!this._pivot) return;
    // yaw spins it on the turntable; pitch then tilts it toward the camera
    this._pivot.rotation.set(s.pitch * DEG, s.yaw * DEG, 0, 'XYZ');
    const lift = s.bob * this._size.y;
    this._pivot.position.y = lift;
    const k = 1 - Math.min(0.25, Math.max(0, lift / this._size.y) * 3);
    this._shadow.position.y = this._floorY + this._size.y * 0.001;
    this._shadow.scale.set(this._shadowBase.x * k, this._shadowBase.y * k, 1);
  }

  _tick(time) {
    const t = time / 1000;
    const dt = Math.min(0.05, Math.max(0, t - (this._lastT ?? t)));
    this._lastT = t;
    const s = this._s;
    const lim = this._limits();
    const idle = t - s.lastInput > 1.8;
    if (!s.dragging) {
      if (s.hover && this._fine && this.getAttribute('interaction') !== 'none') {
        s.tYaw = s.hover.x * Math.min(lim.yaw, 40) * 0.4;
        s.tPitch = s.hover.y * lim.pitch * 0.5;
      } else if (idle) {
        const sway = this._motion && this.getAttribute('autoplay') !== 'off';
        s.tYaw = sway ? Math.sin(t * 0.5) * Math.min(lim.yaw, 40) * 0.55 : 0;
        s.tPitch = sway ? Math.sin(t * 0.33) * lim.pitch * 0.3 : 0;
      }
    }
    const k = 1 - Math.exp(-dt * (s.dragging ? 16 : 3.5));
    s.yaw += (s.tYaw - s.yaw) * k;
    s.pitch += (s.tPitch - s.pitch) * k;
    s.bob = this._motion && this.getAttribute('autoplay') !== 'off' ? (Math.sin(t * 1.2) * 0.5 + 0.5) * 0.012 : 0;
    this.renderNow();
  }

  _loop() {
    if (!this._renderer) return;
    const run = this._visible && document.visibilityState === 'visible' && !this._s.frozen;
    this._renderer.setAnimationLoop(run ? this._tick : null);
    if (!run) this._lastT = undefined;
  }

  _ping() {
    this._s.lastInput = performance.now() / 1000;
    if (this._hintEl.classList.contains('on')) {
      clearTimeout(this._hintTimer);
      this._hintEl.classList.remove('on');
    }
  }

  _bind() {
    if (this._bound) return;
    this._bound = true;
    const el = this._canvas;
    const mode = () => this.getAttribute('interaction') || 'drag';
    el.addEventListener('pointerdown', (e) => {
      if (mode() !== 'drag' || (e.pointerType === 'mouse' && e.button !== 0)) return;
      this._drag = { x: e.clientX, y: e.clientY, yaw: this._s.yaw, pitch: this._s.pitch };
      el.setPointerCapture?.(e.pointerId);
      this._s.dragging = true;
      this._s.tYaw = this._s.yaw;
      this._s.tPitch = this._s.pitch;
      this.setAttribute('dragging', '');
      this._ping();
    });
    el.addEventListener('pointermove', (e) => {
      const r = el.getBoundingClientRect();
      if (!this._drag) {
        if (e.pointerType === 'mouse') {
          this._s.hover = { x: ((e.clientX - r.left) / r.width) * 2 - 1, y: ((e.clientY - r.top) / r.height) * 2 - 1 };
          this._s.lastInput = performance.now() / 1000;
        }
        return;
      }
      const lim = this._limits();
      const dx = (e.clientX - this._drag.x) / r.width;
      const dy = (e.clientY - this._drag.y) / r.height;
      this._s.tYaw = softClamp(this._drag.yaw + dx * 200, lim.yaw);
      this._s.tPitch = softClamp(this._drag.pitch + dy * 90, lim.pitch);
      this._ping();
    });
    const end = () => {
      if (!this._drag) return;
      this._drag = null;
      this._s.dragging = false;
      const lim = this._limits();
      this._s.tYaw = Math.max(-lim.yaw, Math.min(lim.yaw, this._s.tYaw));
      this._s.tPitch = Math.max(-lim.pitch, Math.min(lim.pitch, this._s.tPitch));
      this.removeAttribute('dragging');
      this._ping();
    };
    el.addEventListener('pointerup', end);
    el.addEventListener('pointercancel', end);
    el.addEventListener('pointerleave', (e) => {
      if (e.pointerType === 'mouse') this._s.hover = null;
    });
    this.addEventListener('keydown', (e) => {
      if (mode() === 'none') return;
      const lim = this._limits();
      const step = { ArrowLeft: [-12, 0], ArrowRight: [12, 0], ArrowUp: [0, -5], ArrowDown: [0, 5] }[e.key];
      if (step) {
        this._s.tYaw = softClamp(this._s.tYaw + step[0], lim.yaw);
        this._s.tPitch = softClamp(this._s.tPitch + step[1], lim.pitch);
      } else if (e.key === 'Home') {
        this._s.tYaw = 0;
        this._s.tPitch = 0;
      } else return;
      e.preventDefault();
      this._ping();
      if (this._s.frozen) this.setView(this._s.tYaw, this._s.tPitch);
    });
  }

  _syncAlt() {
    const alt = this.getAttribute('alt') || '3D model';
    const help = this.getAttribute('interaction') === 'none' ? '' : '. Drag or use the arrow keys to turn it.';
    this.setAttribute('aria-label', alt + help);
  }

  _syncPoster() {
    const p = this.getAttribute('poster');
    if (p) {
      this._img.src = p;
      this._img.style.display = '';
    } else {
      this._img.removeAttribute('src');
      this._img.style.display = 'none';
    }
  }

  _fail(msg, err) {
    console.warn('[product-3d] ' + msg, err || '');
    this._img.style.opacity = '1';
    this._canvas.classList.remove('on');
    this._resolveReady(false);
    this.dispatchEvent(new CustomEvent('error', { detail: { message: msg, error: err } }));
  }

  _teardown() {
    this._renderer?.setAnimationLoop(null);
    clearTimeout(this._hintTimer);
    if (this._scene) {
      this._scene.traverse((o) => {
        o.geometry?.dispose?.();
        const mats = o.material ? (Array.isArray(o.material) ? o.material : [o.material]) : [];
        for (const m of mats) {
          for (const k in m) if (m[k] && m[k].isTexture) m[k].dispose();
          m.dispose?.();
        }
      });
    }
    this._envRT?.dispose();
    this._renderer?.dispose();
    this._renderer = this._scene = this._pivot = this._envRT = null;
    this._started = false;
    this._canvas.classList.remove('on');
    this._img.style.opacity = '1';
    this.ready = new Promise((resolve) => (this._resolveReady = resolve));
  }
}

if (!customElements.get('product-3d')) customElements.define('product-3d', Product3D);
export { Product3D };
