// Renderer, camera, touch and taps. Draws only when something has changed.
import {
  Color, DirectionalLight, MathUtils, NeutralToneMapping, PerspectiveCamera, PMREMGenerator, Quaternion, Raycaster, Scene,
  Spherical, Vector2, Vector3, WebGLRenderer,
} from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/examples/jsm/environments/RoomEnvironment.js';

const VIEW = new Vector3(0.9, 0.7, 0.95).normalize();
const UP = new Vector3(0, 1, 0);
const NEAR = [0, 5, 10, 15]; // CSS pixels a tap can miss a thin part by, when only a few parts are asked about
const LENS = 35; // degrees from the top of the view to the bottom
const FILL = 0.88; // share of the view the parts take up, leaving room for motion
const BETTER = 0.9; // how much nearer another way to lay out the names must bring the parts to be worth it
const TAP_SLOP = 8; // CSS pixels a finger may wander and still count as a tap
const FLIGHT = 700; // milliseconds the camera takes to a new view
const FADE = 350; // milliseconds one picture takes to fade into the next
const STILL = matchMedia('(prefers-reduced-motion: reduce)');
/** Half the height a lens takes in at a distance of one. */
const spread = (lens) => Math.tan((lens * Math.PI) / 360);

export class Stage {
  constructor(canvas) {
    this.canvas = canvas;
    this.renderer = new WebGLRenderer({ canvas, antialias: true });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.renderer.toneMapping = NeutralToneMapping;
    this.renderer.localClippingEnabled = true; // for a part shown as a slice
    this.scene = new Scene();
    this.scene.background = new Color('#0b0d11');
    this.scene.environmentIntensity = 0.6;
    this.key = new DirectionalLight('#ffffff', 1.3);
    this.scene.add(this.key);
    this.#light();

    this.camera = new PerspectiveCamera(LENS, 1, 0.01, 20);
    this.controls = new OrbitControls(this.camera, canvas);
    this.controls.enableDamping = true;
    this.controls.addEventListener('change', () => this.draw());
    // Safari zooms the page on pinch unless its own gesture events are cancelled.
    for (const type of ['gesturestart', 'gesturechange']) canvas.addEventListener(type, (e) => e.preventDefault());

    // The view the stage was asked to keep, until something else moves the camera for good.
    this.held = null; // { view, pose }
    this.panes = null; // set ids, while each has a share of the view to itself
    this.flight = null; // { from, to, began } while the camera is on its way there
    this.controls.addEventListener('start', () => (this.flight = null)); // a hand on the view stops it
    this.stance = new Quaternion(); // how the model stands. A view can tip it to put some other side up.
    this.tipping = null; // { from, began } while it is on its way there, which nothing stops

    this.queued = false;
    this.beforeDraw = () => false; // returns true to keep drawing
    this.afterDraw = () => {}; // for anything that follows the picture
    // CSS pixels of the view that a title, controls or names lie over. Can be a list of ways to lay them out,
    // the usual one first. `room` is then the one that leaves the parts biggest.
    this.covered = () => ({ top: 0, bottom: 0, sides: 0 });
    this.room = null;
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
    new ResizeObserver(() => this.resize()).observe(this.canvas.parentElement);
    this.resize();
  }

  draw() {
    if (this.queued) return;
    this.queued = true;
    requestAnimationFrame((now) => {
      this.queued = false;
      const more = this.beforeDraw(now);
      const tipping = this.#tip(now);
      const flying = this.#fly(now);
      if (this.controls.update() || more || tipping || flying) this.draw();
      const away = this.camera.position.distanceTo(this.controls.target);
      this.camera.near = away * 0.02;
      this.camera.far = away + this.size * 6;
      this.camera.updateProjectionMatrix();
      this.key.position.copy(this.camera.position).add(new Vector3(0.3, 0.6, 0.2));
      this.#render();
      this.afterDraw();
    });
  }

  /** One picture, or one for each pane. Every pane has the same camera and light. Only the set changes. */
  #render() {
    const { renderer, scene, camera, panes, wide, high } = this;
    if (!panes) return renderer.render(scene, camera);
    renderer.setScissorTest(true);
    panes.forEach((set, i) => {
      const area = [(i * wide) / panes.length, 0, wide / panes.length, high];
      renderer.setViewport(...area);
      renderer.setScissor(...area);
      this.model.alone(set, panes[0], () => renderer.render(scene, camera));
    });
    renderer.setScissorTest(false);
    renderer.setViewport(0, 0, wide, high);
  }

  /**
   * Show some sets side by side, each turned to stand the way the first one does, or null for one
   * picture of everything. Returns whether that is a change. A view has to be chosen afterwards.
   */
  split(sets) {
    const same = String(sets) === String(this.panes);
    this.panes = sets;
    if (this.wide) this.#reshape(this.#shape);
    return !same;
  }

  /** Width over height of the picture, or of one pane. */
  get #shape() {
    return this.wide / (this.panes?.length ?? 1) / this.high;
  }

  /** Where to look from, at a given angle, so the parts just fill the view. */
  #frame(away, scope, lens = this.camera.fov, room = null) {
    const back = away.clone().normalize();
    const right = new Vector3().crossVectors(this.camera.up, back).normalize();
    const up = new Vector3().crossVectors(back, right);
    const { model, panes } = this;
    const { quaternion } = model.root;
    const now = quaternion.clone();
    quaternion.copy(this.stance); // where it will be, if it is still tipping
    const points = panes ? model.alone(panes[0], panes[0], () => model.corners(scope, room)) : model.corners(scope, room);
    quaternion.copy(now);
    const half = spread(lens);
    const share = (pixels) => (2 * pixels) / this.canvas.clientHeight;
    const side = (axis, plus, minus) => {
      const reach = (sign, slope) => points.reduce((most, p) => Math.max(most, sign * p.dot(axis) + slope * p.dot(back)), -Infinity);
      const [high, low] = [reach(1, plus), reach(-1, minus)];
      return { needs: (high + low) / (plus + minus), middle: (distance) => (high - low + (minus - plus) * distance) / 2 };
    };
    const ways = [this.covered()].flat().map((covered) => {
      const { top, bottom, sides } = covered;
      const above = half * Math.min(FILL, 1 - share(top));
      const below = half * (FILL - share(bottom));
      const wide = half * Math.min(FILL, 1 - (2 * sides) / this.canvas.clientWidth) * this.camera.aspect;
      const [x, y] = [side(right, wide, wide), side(up, above, below)];
      return { covered, x, y, distance: Math.max(x.needs, y.needs) };
    });
    const { covered, x, y, distance } = ways.reduce((best, way) => (way.distance < best.distance * BETTER ? way : best));
    this.room = covered;
    // The target sits at the parts' own depth, so turning the view pivots around them.
    const depth = points.reduce((sum, p) => sum + p.dot(back), 0) / points.length;
    const target = new Vector3().addScaledVector(right, x.middle(distance)).addScaledVector(up, y.middle(distance)).addScaledVector(back, depth);
    return { target, distance: distance - depth };
  }

  #away() {
    return this.camera.position.clone().sub(this.controls.target);
  }

  #place(target, away, lens = this.camera.fov) {
    this.camera.fov = lens;
    this.camera.updateProjectionMatrix();
    this.controls.target.copy(target);
    this.camera.position.copy(target).add(away);
    this.camera.lookAt(target);
    this.camera.updateMatrixWorld();
  }

  /**
   * Drop what is left of the last drag. The controls coast to a stop, but keep the final fraction of
   * a turn too small to show, and would add it to wherever the camera is put next.
   */
  #halt() {
    const { controls } = this;
    const coasts = controls.enableDamping;
    controls.enableDamping = false; // makes the next update use everything up
    controls.update();
    controls.enableDamping = coasts;
  }

  /** Aims at once rather than on the next frame, so a tap in between hits what it should. */
  #aim(target, away, lens = this.camera.fov) {
    this.#halt();
    this.#place(target, away, lens);
    this.draw();
  }

  /** Center what is visible, or just the set on show, from the current angle unless told otherwise. */
  fit({ away = this.#away(), scope = 'visible' } = {}) {
    this.held = this.flight = null;
    const { target, distance } = this.#frame(away, scope, LENS);
    this.#aim(target, away.clone().setLength(distance), LENS);
  }

  // --------------------------------------------------------------- set views

  /**
   * Look `from` a direction at some parts, named in `frame`, and keep doing so if the window changes.
   * A narrow `lens` looks from further off, so near and far parts are drawn closer to one size.
   * `room` lists positions to leave room for, instead of just framing the parts where they are now.
   * `up` is the direction within the model that should point up, if not its own.
   */
  view(view, { fly = !STILL.matches } = {}) {
    const { from, frame, lens = LENS, room, up } = view;
    const away = new Vector3(...from);
    this.#stand(up, fly);
    const { target, distance } = this.#frame(away, frame, lens, room);
    this.held = { view, pose: { target, away: away.setLength(distance), lens } };
    this.#go(this.held.pose, fly);
  }

  /** Stop keeping a view. What it framed stays framed, the usual way up and through the usual lens. */
  release() {
    const { held, astray } = this;
    if (held && !astray) this.view({ ...held.view, lens: LENS, up: null });
    this.held = null;
    if (!astray) return;
    const pose = this.#pose();
    const distance = (pose.away.length() * spread(pose.lens)) / spread(LENS);
    const target = pose.target.applyQuaternion(this.stance.clone().invert()); // the same spot on the model
    this.#stand(null);
    this.#go({ target, away: pose.away.clone().setLength(distance), lens: LENS });
  }

  /** Stand the model with some direction of its own pointing up, or the usual way for null. */
  #stand(up, fly = !STILL.matches) {
    const { quaternion } = this.model.root;
    if (up) this.stance.setFromUnitVectors(new Vector3(...up).normalize(), UP);
    else this.stance.identity();
    const there = quaternion.angleTo(this.stance) < 1e-6;
    this.tipping = fly && !there ? { from: quaternion.clone(), began: null } : null;
    if (!this.tipping) quaternion.copy(this.stance);
    this.model.root.updateMatrix();
  }

  /** One frame of the way there, in step with the camera. */
  #tip(now) {
    if (!this.tipping) return false;
    const { from } = this.tipping;
    this.tipping.began ??= now;
    const share = Math.min((now - this.tipping.began) / FLIGHT, 1);
    this.model.root.quaternion.slerpQuaternions(from, this.stance, MathUtils.smootherstep(share, 0, 1));
    this.model.root.updateMatrix();
    if (share === 1) this.tipping = null;
    return share < 1;
  }

  #pose() {
    return { target: this.controls.target.clone(), away: this.#away(), lens: this.camera.fov };
  }

  #go(to, fly = !STILL.matches) {
    const from = this.#pose();
    this.#aim(fly ? from.target : to.target, fly ? from.away : to.away, fly ? from.lens : to.lens);
    this.flight = fly ? { from, to, began: null } : null;
  }

  /** Whether the user has turned away from the view the stage was asked to keep. */
  get astray() {
    if (!this.held || this.flight) return false;
    const { target, away } = this.held.pose;
    const near = away.length() * 0.01;
    return this.controls.target.distanceTo(target) > near || this.#away().distanceTo(away) > near;
  }

  /** One frame of the way to a view, around the parts and never over the top or through them. */
  #fly(now) {
    if (!this.flight) return false;
    const { from, to } = this.flight;
    this.flight.began ??= now;
    const share = Math.min((now - this.flight.began) / FLIGHT, 1);
    if (share === 1) {
      this.flight = null;
      this.#place(to.target, to.away, to.lens);
      return false;
    }
    const t = MathUtils.smootherstep(share, 0, 1);
    const [a, b] = [from, to].map(({ away }) => new Spherical().setFromVector3(away));
    const around = MathUtils.euclideanModulo(b.theta - a.theta + Math.PI, 2 * Math.PI) - Math.PI; // the short way
    // The height taken in changes smoothly. The distance follows from it and the lens.
    const [high, higher] = [a.radius * spread(from.lens), b.radius * spread(to.lens)];
    const lens = MathUtils.lerp(from.lens, to.lens, t);
    const radius = (high * (higher / high) ** t) / spread(lens);
    const away = new Vector3().setFromSphericalCoords(radius, MathUtils.lerp(a.phi, b.phi, t), a.theta + around * t);
    this.#place(from.target.clone().lerp(to.target, t), away, lens);
    return true;
  }

  /** Make a change while the picture from before it fades away on top. */
  dissolve(change) {
    this.#render(); // it can only be copied straight after drawing
    const before = this.canvas.cloneNode();
    for (const name of ['id', 'role', 'aria-label']) before.removeAttribute(name);
    before.className = 'before';
    before.style.cssText = `width: ${this.canvas.clientWidth}px; height: ${this.canvas.clientHeight}px`;
    before.getContext('2d').drawImage(this.canvas, 0, 0);
    for (const old of this.canvas.parentElement.querySelectorAll('.before')) old.remove();
    this.canvas.after(before);
    change();
    before.animate([{ opacity: 1 }, { opacity: 0 }], { duration: FADE, easing: 'ease-out' }).finished.then(() => before.remove(), () => {});
  }

  capture() {
    return { ...(this.flight?.to ?? this.#pose()), aspect: this.camera.aspect };
  }

  /** Put the camera back. If the view has another shape by now, the parts keep their place in it. */
  restore({ target, away, lens, aspect }) {
    this.held = this.flight = null;
    this.#stand(null, false);
    this.split(null);
    this.resize();
    if (this.camera.aspect === aspect) return this.#aim(target, away, lens);
    const now = this.camera.aspect;
    this.#reshape(aspect);
    this.#place(target, away, lens);
    this.follow(() => this.#reshape(now));
  }

  #reshape(aspect) {
    this.camera.aspect = aspect;
    this.camera.updateProjectionMatrix();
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

  /** Match the space there is. Runs by itself, or at once for whoever just changed the layout. */
  resize() {
    const { clientWidth: w, clientHeight: h } = this.canvas.parentElement;
    if (!w || !h || (w === this.wide && h === this.high)) return;
    [this.wide, this.high] = [w, h];
    this.renderer.setSize(w, h, false);
    if (this.held && !this.astray) {
      const { flight } = this;
      this.#reshape(this.#shape);
      this.view(this.held.view, { fly: false });
      if (flight) this.flight = { ...flight, to: this.held.pose };
    } else if (this.framed) {
      this.follow(() => this.#reshape(this.#shape));
    } else {
      this.#reshape(this.#shape);
      this.fit({ away: VIEW });
      this.framed = true;
    }
  }

  /** The part drawn at a point in the window, or null. */
  partAt(x, y) {
    const { model, panes } = this;
    const box = this.canvas.getBoundingClientRect();
    const across = ((x - box.left) / box.width) * (panes?.length ?? 1);
    const pane = Math.min(Math.max(Math.floor(across), 0), (panes?.length ?? 1) - 1);
    const at = new Vector2((across - pane) * 2 - 1, 1 - ((y - box.top) / box.height) * 2);
    const ray = new Raycaster();
    ray.setFromCamera(at, this.camera);
    return panes ? model.alone(panes[pane], panes[0], () => model.pick(ray)) : model.pick(ray);
  }

  /** The id of the closest of some parts to a point in the window, if one is within a near miss of it. */
  nearest(x, y, ids) {
    for (const far of NEAR) {
      for (let turn = 0; turn < (far ? 8 : 1); turn += 1) {
        const id = this.partAt(x + far * Math.cos((turn * Math.PI) / 4), y + far * Math.sin((turn * Math.PI) / 4))?.id;
        if (ids.includes(id)) return id;
      }
    }
    return null;
  }

  /** Calls back with the part under a tap, or null, and where the tap was. Drags and pinches never count. */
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
      callback(this.partAt(e.clientX, e.clientY), e.clientX, e.clientY);
    });
  }
}
