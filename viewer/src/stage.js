// Renderer, camera, touch and taps. Draws only when something has changed.
import {
  Color, DirectionalLight, NeutralToneMapping, PerspectiveCamera, PMREMGenerator, Raycaster, Scene,
  Vector2, Vector3, WebGLRenderer,
} from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

const VIEW = new Vector3(0.9, 0.7, 0.95).normalize();
const FILL = 0.88; // share of the view the parts take up, leaving room for motion
const TAP_SLOP = 8; // CSS pixels a finger may wander and still count as a tap

export class Stage {
  constructor(canvas) {
    this.canvas = canvas;
    this.renderer = new WebGLRenderer({ canvas, antialias: true });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.renderer.toneMapping = NeutralToneMapping;
    this.scene = new Scene();
    this.scene.background = new Color('#0b0d11');
    this.scene.environmentIntensity = 0.6;
    this.key = new DirectionalLight('#ffffff', 1.3);
    this.scene.add(this.key);
    this.#light();

    this.camera = new PerspectiveCamera(35, 1, 0.01, 20);
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enableDamping = true;
    this.controls.addEventListener('change', () => this.draw());
    // Safari zooms the page on pinch unless its own gesture events are cancelled.
    for (const type of ['gesturestart', 'gesturechange']) canvas.addEventListener(type, (e) => e.preventDefault());

    this.queued = false;
    this.beforeDraw = () => false; // returns true to keep drawing
    this.covered = () => ({ top: 0, bottom: 0 }); // CSS pixels of the view that a title or controls lie over
    this.onLost = () => {};
    canvas.addEventListener('webglcontextlost', () => this.onLost(true));
    canvas.addEventListener('webglcontextrestored', () => {
      this.#light();
      this.onLost(false);
      this.draw();
    });
  }

  #light() {
    const maker = new PMREMGenerator(this.renderer);
    this.scene.environment = maker.fromScene(new RoomEnvironment(), 0.04).texture;
    maker.dispose();
  }

  show(model) {
    this.model = model;
    this.scene.add(model.root);
    this.size = model.radius();
    this.controls.minDistance = this.size * 0.03;
    this.controls.maxDistance = this.size * 12;
    new ResizeObserver(() => this.#resize()).observe(this.canvas.parentElement);
    this.#resize();
  }

  draw() {
    if (this.queued) return;
    this.queued = true;
    requestAnimationFrame((now) => {
      this.queued = false;
      const more = this.beforeDraw(now);
      if (this.controls.update() || more) this.draw();
      const away = this.camera.position.distanceTo(this.controls.target);
      this.camera.near = away * 0.02;
      this.camera.far = away + this.size * 6;
      this.camera.updateProjectionMatrix();
      this.key.position.copy(this.camera.position).add(new Vector3(0.3, 0.6, 0.2));
      this.renderer.render(this.scene, this.camera);
    });
  }

  /** Where to look from, at a given angle, so the parts just fill the view. */
  #frame(away, scope) {
    const back = away.clone().normalize();
    const right = new Vector3().crossVectors(this.camera.up, back).normalize();
    const up = new Vector3().crossVectors(back, right);
    const points = this.model.corners(scope);
    const half = Math.tan((this.camera.fov * Math.PI) / 360);
    const { top, bottom } = this.covered();
    const share = (pixels) => (2 * pixels) / this.canvas.clientHeight;
    const above = half * Math.min(FILL, 1 - share(top));
    const below = half * (FILL - share(bottom));
    const side = (axis, plus, minus) => {
      const reach = (sign, slope) => points.reduce((most, p) => Math.max(most, sign * p.dot(axis) + slope * p.dot(back)), -Infinity);
      const [high, low] = [reach(1, plus), reach(-1, minus)];
      return { needs: (high + low) / (plus + minus), middle: (distance) => (high - low + (minus - plus) * distance) / 2 };
    };
    const wide = half * FILL * this.camera.aspect;
    const [x, y] = [side(right, wide, wide), side(up, above, below)];
    const distance = Math.max(x.needs, y.needs);
    // The target sits at the parts' own depth, so turning the view pivots around them.
    const depth = points.reduce((sum, p) => sum + p.dot(back), 0) / points.length;
    const target = new Vector3().addScaledVector(right, x.middle(distance)).addScaledVector(up, y.middle(distance)).addScaledVector(back, depth);
    return { target, distance: distance - depth };
  }

  #away() {
    return this.camera.position.clone().sub(this.controls.target);
  }

  /** Aims at once rather than on the next frame, so a tap in between hits what it should. */
  #aim(target, away) {
    this.controls.target.copy(target);
    this.camera.position.copy(target).add(away);
    this.camera.lookAt(target);
    this.camera.updateMatrixWorld();
    this.draw();
  }

  /** Center what is visible, or just the set on show, from the current angle unless told otherwise. */
  fit({ away = this.#away(), scope = 'visible' } = {}) {
    const { target, distance } = this.#frame(away, scope);
    this.#aim(target, away.clone().setLength(distance));
  }

  /** Make a change that resizes the picture, then restore the user's own framing around it. */
  follow(change) {
    const away = this.#away();
    const before = this.#frame(away, 'all');
    change();
    const after = this.#frame(away, 'all');
    const scale = after.distance / before.distance;
    const drift = this.controls.target.clone().sub(before.target).multiplyScalar(scale);
    this.#aim(after.target.clone().add(drift), away.multiplyScalar(scale));
  }

  #resize() {
    const { clientWidth: w, clientHeight: h } = this.canvas.parentElement;
    if (!w || !h) return;
    this.renderer.setSize(w, h, false);
    const reshape = () => {
      this.camera.aspect = w / h;
      this.camera.updateProjectionMatrix();
    };
    if (this.framed) return this.follow(reshape);
    reshape();
    this.fit({ away: VIEW });
    this.framed = true;
  }

  /** The part drawn at a point in the window, or null. */
  partAt(x, y) {
    const box = this.canvas.getBoundingClientRect();
    const at = new Vector2(((x - box.left) / box.width) * 2 - 1, 1 - ((y - box.top) / box.height) * 2);
    const ray = new Raycaster();
    ray.setFromCamera(at, this.camera);
    return this.model.pick(ray);
  }

  /** Calls back with the part under a tap, or null. Drags and pinches never count. */
  onTap(callback) {
    const down = new Set();
    let press = null;
    this.canvas.addEventListener('pointerdown', (e) => {
      press = down.size === 0 && e.button === 0 ? { id: e.pointerId, x: e.clientX, y: e.clientY } : null;
      down.add(e.pointerId);
    });
    addEventListener('pointermove', (e) => {
      if (press?.id === e.pointerId && Math.hypot(e.clientX - press.x, e.clientY - press.y) > TAP_SLOP) press = null;
    });
    addEventListener('pointercancel', (e) => {
      down.delete(e.pointerId);
      press = null;
    });
    addEventListener('pointerup', (e) => {
      down.delete(e.pointerId);
      if (press?.id !== e.pointerId) return;
      press = null;
      callback(this.partAt(e.clientX, e.clientY));
    });
  }
}
