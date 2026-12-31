// Renderer, camera, touch and taps. Draws only when something has changed.
import {
  Color, DirectionalLight, NeutralToneMapping, PerspectiveCamera, PMREMGenerator, Raycaster, Scene,
  Vector2, Vector3, WebGLRenderer,
} from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

const VIEW = new Vector3(0.75, 0.25, 1).normalize();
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
  #frame(away, visibleOnly) {
    const back = away.clone().normalize();
    const right = new Vector3().crossVectors(this.camera.up, back).normalize();
    const up = new Vector3().crossVectors(back, right);
    const points = this.model.corners(visibleOnly);
    const tall = Math.tan((this.camera.fov * Math.PI) / 360) * FILL;
    const side = (axis, slope) => {
      const reach = (sign) => Math.max(...points.map((p) => sign * p.dot(axis) + slope * p.dot(back)));
      const [high, low] = [reach(1), reach(-1)];
      return { middle: (high - low) / 2, distance: (high + low) / (2 * slope) };
    };
    const [x, y] = [side(right, tall * this.camera.aspect), side(up, tall)];
    // The target sits at the parts' own depth, so turning the view pivots around them.
    const depth = points.reduce((sum, p) => sum + p.dot(back), 0) / points.length;
    const target = new Vector3().addScaledVector(right, x.middle).addScaledVector(up, y.middle).addScaledVector(back, depth);
    return { target, distance: Math.max(x.distance, y.distance) - depth };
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

  /** Center what is visible, from the current angle unless told otherwise. */
  fit(away = this.#away()) {
    const { target, distance } = this.#frame(away, true);
    this.#aim(target, away.clone().setLength(distance));
  }

  /** Make a change that resizes the picture, then restore the user's own framing around it. */
  follow(change) {
    const away = this.#away();
    const before = this.#frame(away, false);
    change();
    const after = this.#frame(away, false);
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
    this.fit(VIEW);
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
