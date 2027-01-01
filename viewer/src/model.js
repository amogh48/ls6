// Loads an exported assembly, moves it, and tracks what is shown and how it is colored.
// Knows nothing about what the assembly is: names, ranges and offsets all come from the file.
//
// A file can hold several sets of the same parts, each running a fixed distance behind the last.
// A part is then one entry in the list with one copy per set. Parts outside every set have one copy.
//
// Parts marked `outer` surround the rest. They can be drawn solid, drawn clear, or switched off
// together. An outer part marked 'solid' stays solid while the others go clear.
//
// A part can glow at one point for some of its own cycle: brightest at the start, gone by the end.
//
// Everything that decides the picture can be captured as one plain object and put back later.
import {
  AnimationMixer, Box3, BufferGeometry, CanvasTexture, Color, DoubleSide, EdgesGeometry, Float32BufferAttribute, Group,
  LatheGeometry, LineBasicMaterial, LineSegments, Matrix4, Mesh, MeshBasicMaterial, Plane, Raycaster, Shape, ShapeGeometry, ShapeUtils, Sprite, SpriteMaterial,
  SRGBColorSpace, Vector2, Vector3,
} from 'three';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

const MIDDLE = new Color('#8a8f98');
const CLEAR = 0.2; // how much of a clear part shows
const CLEAR_LIT = 0.5; // the same while it is selected
const BEHIND_SELECTED = 0.3; // how bright everything else is while a part is selected
const BEHIND_LIT = 0.4; // the same while some parts are picked out
/** What `capture` keeps, besides position and explosion. */
const PICTURE = ['shownSets', 'focus', 'hidden', 'only', 'selected', 'byConfidence', 'style', 'opened', 'lit', 'litSets', 'marks', 'column', 'slice', 'quiet'];
// Drawn before the clear parts, so only the surface nearest the eye shows and not the ones behind it.
const NEAREST = new MeshBasicMaterial({ colorWrite: false, transparent: true });

const CHALK = new MeshBasicMaterial({ side: DoubleSide, toneMapped: false });
const PIECES = 16; // along a chalk mark, so it can follow the surface
const NARROWER = [1, 0.9, 0.8, 0.7, 0.6, 0.5, 0.4, 0.3, 0.2]; // shares of its width to try where the surface is narrow

const COLUMN = 0.32; // how much of an illustrated column shows
const UP = new Vector3(0, 1, 0);

const SPARE = 1.02; // a slice is this much thicker than asked, so its cuts miss the faces of what it shows
const CUT = 0.55; // how bright a cut face is beside the surface around it

/** A round glow, white in the middle, then its own color, and gone at the edge. */
function glowPicture(color) {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 128;
  const draw = canvas.getContext('2d');
  const fade = draw.createRadialGradient(64, 64, 0, 64, 64, 64);
  const own = new Color(color).getStyle().slice(4, -1);
  for (const [at, ink, strength] of [[0, '255,255,255', 1], [0.12, '255,255,255', 1], [0.3, own, 0.95], [0.55, own, 0.45], [1, own, 0]]) fade.addColorStop(at, `rgba(${ink},${strength})`);
  draw.fillStyle = fade;
  draw.fillRect(0, 0, 128, 128);
  const picture = new CanvasTexture(canvas);
  picture.colorSpace = SRGBColorSpace;
  return picture;
}

/** The single-file build carries its models inside the page. The site fetches them. */
function source(folder) {
  const embedded = document.getElementById('embedded-models');
  if (embedded) {
    const { index, files } = JSON.parse(embedded.textContent);
    return {
      index: async () => index,
      file: async (name) => Uint8Array.from(atob(files[name]), (c) => c.charCodeAt(0)).buffer,
    };
  }
  const get = async (name) => {
    const response = await fetch(folder + name);
    if (!response.ok) throw new Error(`${name} returned ${response.status}`);
    return response;
  };
  return { index: async () => (await get('index.json')).json(), file: async (name) => (await get(name)).arrayBuffer() };
}

export async function loadModel(folder) {
  const from = source(folder);
  const index = await from.index();
  const wanted = new URLSearchParams(location.search).get('model') ?? index.default;
  const entry = index.models.find((m) => m.id === wanted) ?? index.models[0];
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  const model = new Model(await loader.parseAsync(await from.file(entry.file), ''));
  // Lessons and notes share a file, fetched once, and only when someone asks. Most visits never do.
  let loading = null;
  if (entry.lessons) {
    model.loadLessons = () => (loading ??= from.file(entry.lessons).then((bytes) => JSON.parse(new TextDecoder().decode(bytes))).catch((error) => {
      loading = null; // so it can be tried again
      throw error;
    }));
    model.noted = new Set(entry.notes); // the parts that have a note
  }
  return model;
}

/** Every direction from the middle of a cube to a grid of points on its surface, 98 in all. */
const WAYS = [-2, -1, 0, 1, 2].flatMap((x) => [-2, -1, 0, 1, 2].flatMap((y) => [-2, -1, 0, 1, 2].map((z) => new Vector3(x, y, z))))
  .filter((v) => Math.max(Math.abs(v.x), Math.abs(v.y), Math.abs(v.z)) === 2);
const outlines = new WeakMap();

/** A shape's furthest points each way. They hug it better than the corners of its box. */
function furthest(geometry) {
  if (!outlines.has(geometry)) {
    const at = geometry.attributes.position;
    const [best, most, p] = [new Int32Array(WAYS.length), new Float64Array(WAYS.length).fill(-Infinity), new Vector3()];
    for (let i = 0; i < at.count; i++) {
      p.fromBufferAttribute(at, i);
      WAYS.forEach((way, k) => {
        const reach = p.dot(way);
        if (reach > most[k]) [most[k], best[k]] = [reach, i];
      });
    }
    outlines.set(geometry, [...new Set(best)].map((i) => new Vector3().fromBufferAttribute(at, i)));
  }
  return outlines.get(geometry);
}

/**
 * A chalk mark on one copy of a part. `face` is the way the marked surface looks and `along` the way
 * the mark runs, both in the part's own frame. `from`, `to` and `wide` are shares of the part's reach
 * from its middle, so a mark stays put if the part is made larger. Like real chalk it lies on whatever
 * surface is there, narrows where that does, and skips any gap.
 */
function chalk({ node, meshes }, { face, along, from, to, wide }) {
  node.updateWorldMatrix(true, true);
  const inside = node.matrixWorld.clone().invert();
  const points = meshes.flatMap((mesh) => furthest(mesh.geometry).map((p) => p.clone().applyMatrix4(mesh.matrixWorld).applyMatrix4(inside)));
  const out = new Vector3(...face).normalize();
  const up = new Vector3(...along).projectOnPlane(out).normalize();
  const across = new Vector3().crossVectors(up, out);
  const reach = Math.max(...points.map((p) => p.clone().projectOnPlane(out).length()));
  const above = Math.max(...points.map((p) => p.dot(out))) + reach;
  const ray = new Raycaster();
  const down = out.clone().negate().transformDirection(node.matrixWorld);
  /** The surface under a place on the mark, so far along it and so far to one side. */
  const under = (length, side) => {
    const over = out.clone().multiplyScalar(above).addScaledVector(up, reach * length).addScaledVector(across, reach * side);
    ray.set(over.applyMatrix4(node.matrixWorld), down);
    return ray.intersectObjects(meshes, false)[0]?.point.applyMatrix4(inside).addScaledVector(out, reach * 0.01);
  };
  const corners = [], faces = [];
  let last = null; // where the piece before ended, unless that was a gap
  for (let i = 0; i <= PIECES; i++) {
    const length = from + ((to - from) * i) / PIECES;
    let edges = null;
    for (const share of NARROWER) {
      const both = [-0.5, 0.5].map((side) => under(length, side * share * wide));
      if (both.every(Boolean)) {
        edges = both;
        break;
      }
    }
    const next = edges && corners.length / 3;
    if (edges) corners.push(...edges.flatMap((p) => p.toArray()));
    if (edges && last != null) faces.push(last, last + 1, next, last + 1, next + 1, next);
    last = next;
  }
  const shape = new BufferGeometry().setAttribute('position', new Float32BufferAttribute(corners, 3)).setIndex(faces);
  const mark = new Mesh(shape, CHALK);
  node.add(mark);
  return mark;
}

/** How far each corner of a mesh is above a plane in world space. */
function heights({ geometry: { attributes: { position } }, matrixWorld }, plane) {
  const p = new Vector3();
  return Array.from({ length: position.count }, (_, i) => plane.distanceToPoint(p.fromBufferAttribute(position, i).applyMatrix4(matrixWorld)));
}

/** A mesh's shape without the triangles that lie wholly beyond one of some planes in world space. */
function trimmed(mesh, planes) {
  const { index, attributes } = mesh.geometry;
  const above = planes.map((plane) => heights(mesh, plane));
  const kept = [];
  for (let i = 0; i < index.count; i += 3) {
    const all = [0, 1, 2].map((k) => index.getX(i + k));
    if (!above.some((by) => all.every((corner) => by[corner] < 0))) kept.push(...all);
  }
  const shape = new BufferGeometry().setIndex(kept);
  for (const [name, values] of Object.entries(attributes)) shape.setAttribute(name, values);
  return shape;
}

/** The flat face left where a plane in world space cuts through a closed mesh, attached to `node`. Null if it misses. */
function section(mesh, node, plane) {
  const { index, attributes: { position } } = mesh.geometry;
  const above = heights(mesh, plane);
  const corners = new Map(); // by where they are, since pieces of one surface repeat the corners they share
  const corner = (i) => {
    const p = new Vector3().fromBufferAttribute(position, i);
    const key = p.toArray().join();
    if (!corners.has(key)) corners.set(key, { id: corners.size, p: p.applyMatrix4(mesh.matrixWorld), above: above[i] });
    return corners.get(key);
  };
  // Each triangle the plane crosses adds a line, from the side where it goes down through the plane to the side where
  // it comes back up. Its neighbor goes through that side the other way, so the lines join up into loops.
  const lines = new Map();
  for (let i = 0; i < index.count; i += 3) {
    const ids = [0, 1, 2].map((k) => index.getX(i + k));
    if (ids.every((id) => above[id] >= 0 === above[ids[0]] >= 0)) continue;
    const all = ids.map(corner);
    const crossed = all.map((a, k) => [a, all[(k + 1) % 3]]).filter(([a, b]) => a.above >= 0 !== b.above >= 0);
    const [down, up] = crossed[0][0].above >= 0 ? crossed : crossed.reverse();
    const name = (side) => side.map((c) => c.id).sort((a, b) => a - b).join();
    lines.set(name(down), { to: name(up), at: down[0].p.clone().lerp(down[1].p, down[0].above / (down[0].above - down[1].above)) });
  }
  if (!lines.size) return null;
  const across = new Vector3(...(Math.abs(plane.normal.x) < 0.9 ? [1, 0, 0] : [0, 1, 0])).cross(plane.normal).normalize();
  const upward = plane.normal.clone().cross(across);
  const loops = [];
  while (lines.size) {
    const loop = [];
    for (let name = lines.keys().next().value; lines.has(name);) {
      const { to, at } = lines.get(name);
      lines.delete(name);
      loop.push(Object.assign(new Vector2(at.dot(across), at.dot(upward)), { at }));
      name = to;
    }
    loops.push({ loop, area: ShapeUtils.area(loop) });
  }
  // The edge of the metal runs one way round its outside and the other way round a hole.
  const outside = Math.sign(loops.reduce((a, b) => (Math.abs(b.area) > Math.abs(a.area) ? b : a)).area);
  const within = ({ x, y }, loop) => loop.reduce((is, a, i) => {
    const b = loop[(i + 1) % loop.length];
    return a.y > y !== b.y > y && x < a.x + ((y - a.y) / (b.y - a.y)) * (b.x - a.x) ? !is : is;
  }, false);
  const points = loops.filter((l) => Math.sign(l.area) === outside).flatMap(({ loop }) => {
    const holes = loops.filter((l) => Math.sign(l.area) === -outside && within(l.loop[0], loop)).map((l) => l.loop);
    const all = [loop, ...holes].flat();
    return ShapeUtils.triangulateShape(loop, holes).flat().map((i) => all[i].at);
  });
  const face = new Mesh(new BufferGeometry().setFromPoints(points.map((p) => node.worldToLocal(p.clone()))), new MeshBasicMaterial({ side: DoubleSide }));
  node.add(face);
  return face;
}

export class Model {
  #marks = { asked: null, drawn: [] };
  #column = { asked: null };
  #slice = { asked: null };

  constructor(gltf) {
    this.info = gltf.asset.extras.explorer;
    this.root = new Group().add(gltf.scene);
    this.period = this.info.cycle.period;
    this.position = 0;
    this.sets = this.info.sets?.items ?? [];
    this.focus = this.sets[0]?.id ?? null; // the set that readouts and charts describe
    this.shownSets = null; // the ids of the sets on show. Null shows every set.
    this.hidden = new Set(); // part ids
    this.only = null; // { id, set } while one part is shown alone. A null set means every copy.
    this.selected = null; // the same
    this.byConfidence = false;
    this.style = 'solid'; // or 'clear'. How the outer parts are drawn when they are on.
    this.opened = false; // true if they went clear only to show something the user asked for
    this.lit = null; // part ids to pick out by dimming the rest. Null treats every part alike.
    this.litSets = null; // the same for set ids. A copy has to be in both to stay bright.
    this.marks = null; // chalk marks to draw on parts. See `chalk`.
    this.column = null; // an illustration to draw over one part, or between two. See `#raise` and `#spread`.
    this.slice = null; // which slice of a part to show instead of all of it. See `#carve`.
    this.quiet = false; // true keeps every glow dark
    this.exploded = 0;

    const byId = new Map(this.info.parts.map((p) => [p.id, { ...p, copies: [] }]));
    gltf.scene.traverse((node) => {
      const { part, set = null } = node.userData;
      if (part) byId.get(part).copies.push({ set, node, offsetNode: node.parent, meshes: [] });
    });
    this.parts = [...byId.values()];
    for (const p of this.parts) {
      const picture = p.lights && glowPicture(p.lights.color);
      for (const copy of p.copies) {
        copy.node.traverse((o) => {
          if (!o.isMesh) return;
          o.frustumCulled = false; // morphs and motion leave the stored bounds behind
          o.userData.owner = { id: p.id, set: copy.set };
          copy.meshes.push(o);
        });
        // The loader hands every copy the same materials. Each needs its own to light up alone.
        const own = new Map(copy.meshes.map((mesh) => [mesh.material, mesh.material.clone()]));
        copy.materials = [...own.values()];
        for (const material of copy.materials) material.userData.own = material.color.clone();
        for (const mesh of copy.meshes) mesh.material = own.get(mesh.material);
        [copy.material] = copy.materials;
        copy.nearest = p.outer !== 'clear' ? [] : copy.meshes.map((mesh) => {
          const first = new Mesh(mesh.geometry, NEAREST);
          first.renderOrder = 1;
          first.frustumCulled = false;
          mesh.add(first);
          return first;
        });
        if (p.lights) {
          // Drawn after what is solid and before what is clear, which it shows through.
          copy.glow = new Sprite(new SpriteMaterial({ map: picture, depthWrite: false, toneMapped: false }));
          // Packed shapes are stored small and scaled up by their node, which must not scale this.
          const { scale } = copy.node;
          copy.glow.position.fromArray(p.lights.at).divide(scale);
          copy.glow.scale.setScalar(p.lights.size).divide(scale);
          copy.node.add(copy.glow);
        }
      }
      this.#score(p);
    }

    this.mixer = new AnimationMixer(gltf.scene);
    this.clip = gltf.animations[0];
    this.mixer.clipAction(this.clip).play();
    this.setPosition(0);
    this.refresh();
  }

  /** Counts a part's dimensions by confidence level, and the share that are sourced. */
  #score(p) {
    const levels = this.info.confidence;
    const keys = [...p.dims, ...(p.shape ?? [])];
    p.count = Object.fromEntries(Object.keys(levels).map((id) => [id, 0]));
    for (const key of keys) p.count[this.info.dims[key].confidence]++;
    p.total = keys.length;
    p.sourced = keys.filter((key) => levels[this.info.dims[key].confidence].sourced).length;
    const share = p.total ? p.sourced / p.total : 0;
    p.scoreColor = this.shareColor(share);
  }

  /** Unsourced color at 0, gray at one half, sourced color at 1. */
  shareColor(share) {
    const levels = Object.values(this.info.confidence);
    const end = new Color(levels.find((l) => l.sourced === (share > 0.5))?.color ?? MIDDLE);
    return end.lerp(MIDDLE, 1 - Math.abs(share - 0.5) * 2);
  }

  /** The same place in the cycle, from 0 up to but not including one period. */
  wrap(value) {
    return ((value % this.period) + this.period) % this.period;
  }

  /** Cycle position in the assembly's own units. Whole cycles wrap; the end stays the end. */
  setPosition(value) {
    this.position = value > this.period || value < 0 ? this.wrap(value) : value;
    // Stop just short of the end, where the mixer would loop back to the start.
    const share = Math.min(this.position / this.period, 1 - 1e-7);
    this.mixer.setTime(share * this.clip.duration);
    for (const { lights, copies } of this.parts) {
      if (!lights) continue;
      for (const { glow, set } of copies) {
        const gone = (this.local(set) - lights.from) / (lights.to - lights.from);
        glow.visible = !this.quiet && gone >= 0 && gone < 1;
        glow.material.opacity = 1 - gone;
      }
    }
    this.#level();
  }

  /** 0 is assembled, 1 is fully apart. Moves only the outer nodes, so motion carries on. */
  setExplode(amount) {
    this.exploded = amount;
    for (const p of this.parts) {
      const [x, y, z] = p.explode;
      for (const { offsetNode } of p.copies) offsetNode.position.set(x * amount, y * amount, z * amount);
    }
  }

  /** Which way a copy is about to move, and how far it gets in the next unit of the cycle. */
  heading({ node }) {
    const place = () => {
      node.updateWorldMatrix(true, false);
      return new Vector3().setFromMatrixPosition(node.matrixWorld);
    };
    const [at, here] = [this.position, place()];
    this.setPosition((at + 1) % this.period);
    const next = place();
    this.setPosition(at);
    place();
    return next.sub(here);
  }

  // ------------------------------------------------------------ what is shown

  capture() {
    const kept = Object.fromEntries(PICTURE.map((key) => [key, this[key]]));
    return { ...kept, hidden: new Set(this.hidden), position: this.position, exploded: this.exploded };
  }

  restore({ position, exploded, ...kept }) {
    Object.assign(this, kept, { hidden: new Set(kept.hidden) });
    this.setExplode(exploded);
    this.setPosition(position);
    this.refresh();
  }

  /** The one set on show, or null for several or all of them. */
  get shownSet() {
    return this.shownSets?.length === 1 ? this.shownSets[0] : null;
  }

  part(id) {
    return this.parts.find((p) => p.id === id);
  }

  setName(set) {
    return `${this.info.sets.label} ${set}`;
  }

  /** 'solid', 'clear' or 'off'. Off is simply every outer part hidden, so showing one brings them back. */
  get outer() {
    return this.parts.every((p) => !p.outer || this.hidden.has(p.id)) ? 'off' : this.style;
  }

  setOuter(how) {
    const ids = this.parts.filter((p) => p.outer).map((p) => p.id);
    const was = this.outer;
    this.only = null;
    this.opened = false;
    if (how !== 'off') this.style = how;
    if (how === 'off' || was === 'off') for (const id of ids) this.hidden[how === 'off' ? 'add' : 'delete'](id);
    this.refresh();
  }

  /** Let the user see something they picked inside. `#close` puts it back. */
  #open() {
    if (this.outer !== 'solid' || !this.parts.some((p) => p.outer)) return;
    this.style = 'clear';
    this.opened = true;
  }

  #close() {
    if (this.opened) this.style = 'solid';
    this.opened = false;
  }

  /** Whether a part is drawn clear right now. On its own it is always solid. */
  isClear(p) {
    return p.outer === 'clear' && this.style === 'clear' && this.only?.id !== p.id;
  }

  /** Whether a kind of part is switched on, in whichever sets are shown. */
  isVisible(p) {
    return this.only ? p.id === this.only.id : !this.hidden.has(p.id);
  }

  /** The copies of a part in the sets being shown. */
  shownCopies(p) {
    const sets = this.only?.id === p.id && this.only.set ? [this.only.set] : this.shownSets;
    return p.copies.filter((copy) => !sets || !copy.set || sets.includes(copy.set));
  }

  /** Showing or hiding a part by hand ends isolation and keeps what was on screen. */
  setVisible(ids, visible) {
    if (this.only) {
      this.hidden = new Set(this.parts.map((p) => p.id).filter((id) => id !== this.only.id));
      this.only = null;
    }
    for (const id of ids) this.hidden[visible ? 'delete' : 'add'](id);
    this.refresh();
  }

  /** Show one part alone, or one copy of it. Null goes back to whatever was visible before. */
  isolate(target) {
    this.only = target;
    if (target) this.hidden.delete(target.id);
    this.refresh();
  }

  showAll() {
    this.only = null;
    this.hidden.clear();
    this.#close();
    this.refresh();
  }

  /** Show one set with the parts that serve them all, or every set for null. */
  showSet(set) {
    this.shownSets = set && [set];
    if (this.only) this.only = { ...this.only, set: null };
    if (!set) this.#close();
    if (set) {
      this.#open();
      this.focus = set;
      const part = this.selected && this.part(this.selected.id);
      if (part?.copies.length > 1) this.selected = { id: part.id, set };
    }
    this.refresh();
  }

  /** `inside` is for a part chosen by name, which may be out of sight. */
  select(target, inside = false) {
    this.selected = target;
    if (target?.set) this.focus = target.set;
    if (target && inside && !this.part(target.id).outer) this.#open();
    this.refresh();
  }

  setByConfidence(on) {
    this.byConfidence = on;
    this.refresh();
  }

  /** Draw the marks asked for, if they are not there already. */
  #mark() {
    if (this.#marks.asked === this.marks) return;
    for (const mark of this.#marks.drawn) {
      mark.removeFromParent();
      mark.geometry.dispose();
    }
    const drawn = (this.marks ?? []).flatMap((mark) => this.part(mark.part).copies.map((copy) => chalk(copy, mark)));
    this.#marks = { asked: this.marks, drawn };
  }

  /**
   * Draw the column asked for, if it is not there already. It stands on one part and fills the space
   * the part leaves as it moves away, and is an illustration: nothing in the file has this shape.
   * `along` is the way it stands, and `reads` a channel that says how far the part has come that way.
   * `most` is as far as it gets, and `rest` the height of the column then. `unit` is one of the
   * channel's units, in the file's.
   */
  #raise() {
    if (this.#column.asked === this.column) return;
    const { mesh: old } = this.#column;
    if (old) {
      old.removeFromParent();
      for (const o of [old, ...old.children]) {
        o.geometry.dispose();
        o.material.dispose();
      }
    }
    this.#column = { asked: this.column };
    if (!this.column) return;
    if (this.column.around) return this.#spread();
    const { part, set, along, wide, unit, reads } = this.column;
    const { node, offsetNode, meshes } = this.part(part).copies.find((c) => c.set === set || !c.set);
    const way = new Vector3(...along).normalize();
    offsetNode.updateWorldMatrix(true, true);
    const inside = offsetNode.matrixWorld.clone().invert();
    const top = Math.max(...meshes.flatMap((mesh) => furthest(mesh.geometry).map((p) => p.clone().applyMatrix4(mesh.matrixWorld).applyMatrix4(inside).sub(node.position).dot(way))));
    const radius = (wide * unit) / 2;
    const outline = [[0, 0], [radius, 0], [radius, 1], [0, 1]].map(([x, y]) => new Vector2(x, y));
    const shape = new LatheGeometry(outline, 64);
    const mesh = new Mesh(shape, new MeshBasicMaterial({ transparent: true, opacity: COLUMN, depthWrite: false }));
    mesh.add(new LineSegments(new EdgesGeometry(shape, 30), new LineBasicMaterial({ transparent: true, opacity: 0.9 })));
    mesh.quaternion.setFromUnitVectors(UP, way);
    mesh.renderOrder = 3; // over everything solid, and what is inside it shows through
    mesh.frustumCulled = false;
    offsetNode.add(mesh);
    this.#column = { asked: this.column, mesh, node, way, top, channel: this.info.channels.find((c) => c.id === reads) };
    this.#level();
  }

  /**
   * The other kind of illustration: a flat band in two colors that shows through the spaces between one
   * part and another it turns `around`. It lies square to `along`, halfway through the part, and is split down
   * the line through both their centers. The first color is on the side facing `toward`. `reach` gives the
   * radius of its hole and of its rim, as shares of how far the part in the middle and the one outside reach from their own centers.
   * `off` says where to name each color, in shares of the outside part's reach from its center.
   */
  #spread() {
    const { part, around, set, along, toward, reach, colors, off: spots } = this.column;
    const [outside, within] = [part, around].map((id) => this.part(id).copies.find((c) => c.set === set || !c.set));
    const way = new Vector3(...along).normalize();
    const { offsetNode } = outside;
    offsetNode.updateWorldMatrix(true, true);
    const from = offsetNode.matrixWorld.clone().invert();
    /** A copy's center, how far it reaches from there, and where it starts and ends along `way`. */
    const size = ({ node, offsetNode: own, meshes }) => {
      own.updateWorldMatrix(true, true);
      const points = meshes.flatMap((mesh) => furthest(mesh.geometry).map((p) => p.clone().applyMatrix4(mesh.matrixWorld).applyMatrix4(from)));
      const center = new Vector3().setFromMatrixPosition(node.matrixWorld).applyMatrix4(from);
      const ends = points.map((p) => p.dot(way));
      return { center, far: Math.max(...points.map((p) => p.clone().sub(center).projectOnPlane(way).length())), middle: (Math.min(...ends) + Math.max(...ends)) / 2 };
    };
    const [big, small] = [outside, within].map(size);
    const apart = small.center.clone().sub(big.center).projectOnPlane(way);
    const side = new Vector3(...toward).projectOnPlane(way).projectOnPlane(apart).normalize();
    const line = side.clone().cross(way);
    const [hole, rim, off] = [small.far * reach[0], big.far * reach[1], apart.dot(line)];
    const halves = colors.map((color, i) => {
      const shape = new Shape().absarc(0, 0, rim, i * Math.PI, (i + 1) * Math.PI).absarc(off, 0, hole, (i + 1) * Math.PI, i * Math.PI, true);
      const half = new Mesh(new ShapeGeometry(shape, 48), new MeshBasicMaterial({ color, side: DoubleSide, toneMapped: false }));
      half.frustumCulled = false;
      return half;
    });
    const [mesh, other] = halves;
    mesh.add(other);
    mesh.quaternion.setFromRotationMatrix(new Matrix4().makeBasis(line, side, line.clone().cross(side)));
    mesh.position.copy(big.center).addScaledVector(way, big.middle - big.center.dot(way));
    offsetNode.add(mesh);
    const named = spots.map((spot) => new Vector3(...spot).multiplyScalar(big.far).add(mesh.position));
    this.#column = { asked: this.column, mesh, named };
  }

  /** Fit the column to where its part is now, in the color of the phase it is in. */
  #level() {
    const { asked, mesh, node, way, top, channel } = this.#column;
    if (!channel) return;
    const { set, most, rest, unit } = asked;
    mesh.scale.y = (rest + most - this.read(channel, this.position, set)) * unit;
    mesh.position.copy(node.position).addScaledVector(way, top);
    for (const { material } of [mesh, ...mesh.children]) material.color.set(this.#phase(set)?.color ?? '#ffffff');
  }

  /** The mesh of the illustration on show, if there is one. */
  get columnMesh() {
    return this.#column.mesh ?? null;
  }

  /**
   * Show the slice asked for, if it is not cut already: one part between two flat cuts that face
   * `along`, as thick as `wide` and centered on where the part `around` it stands. `unit` is as for a column.
   * The part may turn about `along` as it moves, and nothing else, or the cut faces would no longer fit it.
   */
  #carve() {
    const old = this.#slice;
    if (old.asked === this.slice) return;
    if (old.copy) {
      for (const material of old.copy.materials) material.clippingPlanes = null;
      old.copy.meshes.forEach((mesh, i) => {
        delete mesh.onBeforeRender;
        mesh.geometry.dispose();
        mesh.geometry = old.whole[i];
      });
      for (const face of old.faces) {
        face.removeFromParent();
        face.geometry.dispose();
        face.material.dispose();
      }
    }
    this.#slice = { asked: this.slice };
    if (!this.slice) return;
    const { part, set, around, along, wide, unit } = this.slice;
    const own = (id) => this.part(id).copies.find((c) => c.set === set || !c.set);
    const [copy, { node: center }] = [own(part), own(around)];
    const { node, offsetNode, meshes, materials } = copy;
    center.updateWorldMatrix(true, false);
    offsetNode.updateWorldMatrix(true, true);
    const way = new Vector3(...along).normalize();
    const at = new Vector3().setFromMatrixPosition(center.matrixWorld).applyMatrix4(offsetNode.matrixWorld.clone().invert()).dot(way);
    const middle = node.position.clone().addScaledVector(way, at - node.position.dot(way));
    const cuts = [1, -1].map((end) => new Plane(way.clone().multiplyScalar(-end), end * at + (wide * unit * SPARE) / 2));
    const planes = cuts.map((cut) => cut.clone()); // the same in world space, wherever the model stands
    const follow = () => planes.forEach((plane, i) => plane.copy(cuts[i]).applyMatrix4(offsetNode.matrixWorld));
    follow();
    for (const material of materials) material.clippingPlanes = planes;
    const faces = planes.flatMap((plane) => meshes.map((mesh) => section(mesh, node, plane))).filter(Boolean);
    const whole = meshes.map((mesh) => mesh.geometry);
    for (const mesh of meshes) Object.assign(mesh, { geometry: trimmed(mesh, planes), onBeforeRender: follow });
    for (const face of faces) face.userData = meshes[0].userData; // a click on one finds the part
    this.#slice = { asked: this.slice, copy, faces, whole, planes, follow, middle };
  }

  /**
   * The middle of a copy in world space, or of the slice of it on show. Null means the illustration, or one `half` of it.
   * `off` moves that far from the middle, in shares of the copy's reach, for a part that has a hole there.
   */
  middle(copy, { half = 0, off } = {}) {
    const { copy: cut, middle } = this.#slice;
    if (cut && copy === cut) return middle.clone().applyMatrix4(copy.offsetNode.matrixWorld);
    const { mesh: drawn, named } = this.#column;
    if (!copy && named) return named[half].clone().applyMatrix4(drawn.parent.matrixWorld);
    const mesh = copy ? copy.meshes[0] : this.columnMesh;
    if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
    const box = mesh.geometry.boundingBox;
    const at = box.getCenter(new Vector3()).applyMatrix4(mesh.matrixWorld);
    if (!off) return at;
    const { x, y, z } = box.getSize(new Vector3()).multiply(mesh.getWorldScale(new Vector3()));
    return at.addScaledVector(new Vector3(...off), Math.max(x, y, z) / 2);
  }

  refresh() {
    const { selected, lit: parts, litSets } = this;
    this.#mark();
    this.#raise();
    this.#carve();
    for (const p of this.parts) {
      const shown = new Set(this.isVisible(p) ? this.shownCopies(p) : []);
      for (const copy of p.copies) {
        copy.offsetNode.visible = shown.has(copy);
        const lit = p.id === selected?.id && (!selected.set || selected.set === copy.set);
        const picked = (!parts || parts.includes(p.id)) && (!litSets || litSets.includes(copy.set));
        const dim = selected ? !lit && BEHIND_SELECTED : !picked && BEHIND_LIT;
        const clear = this.isClear(p);
        for (const mesh of copy.nearest) mesh.visible = clear;
        for (const mesh of copy.meshes) mesh.renderOrder = clear ? 2 : 0; // over NEAREST
        for (const material of copy.materials) {
          material.color.copy(this.byConfidence ? p.scoreColor : material.userData.own);
          if (this.byConfidence) material.color.multiplyScalar(p.shade ?? 1);
          // Selection changes brightness only, so a color always means the same thing.
          material.emissive.copy(material.color);
          material.emissiveIntensity = lit ? 0.35 : 0;
          if (dim) material.color.multiplyScalar(dim);
          material.opacity = clear ? (lit ? CLEAR_LIT : CLEAR) : 1;
          material.depthWrite = !clear;
          if (material.transparent !== clear) {
            material.transparent = clear;
            material.needsUpdate = true;
          }
        }
      }
    }
    const { copy: cut, faces = [] } = this.#slice;
    for (const face of faces) face.material.color.copy(cut.meshes[0].material.color).multiplyScalar(CUT);
  }

  /** Where everything that belongs to one set is attached, in world space. */
  #stand(set) {
    const { parent } = this.parts.flatMap((p) => p.copies).find((copy) => copy.set === set).offsetNode;
    parent.updateWorldMatrix(true, false);
    return parent.matrixWorld.clone();
  }

  /** Do something while one set is on show by itself, standing exactly where another set stands. */
  alone(set, place, act) {
    const { root, shownSets } = this;
    root.updateMatrix();
    const before = root.matrix.clone();
    const others = this.parts.flatMap((p) => p.copies).filter((copy) => copy.offsetNode.visible && copy.set !== set);
    if (set !== place) root.applyMatrix4(this.#stand(place).multiply(this.#stand(set).invert()));
    for (const { offsetNode } of others) offsetNode.visible = false;
    this.shownSets = [set];
    root.updateMatrixWorld(true);
    try {
      return act();
    } finally {
      for (const { offsetNode } of others) offsetNode.visible = true;
      this.shownSets = shownSets;
      before.decompose(root.position, root.quaternion, root.scale);
      root.updateMatrixWorld(true);
    }
  }

  /**
   * The meshes in a scope: 'visible' is what is on screen. 'set' leaves out parts that serve every
   * set. 'all' takes the shown sets whole, whether or not each part is switched on. A list of part
   * ids takes just those.
   */
  #meshes(scope, keep = () => true) {
    return this.parts.filter((p) => keep(p) && (Array.isArray(scope) ? scope.includes(p.id) : scope === 'all' || this.isVisible(p)))
      .flatMap((p) => this.shownCopies(p))
      .filter((copy) => (scope !== 'set' || !this.shownSets || copy.set) && (scope !== 'visible' || copy.offsetNode.visible))
      .flatMap((copy) => copy.meshes);
  }

  /** The nearest part under a ray, as { id, set }. Clear parts let it through to what they show. */
  pick(raycaster) {
    this.root.updateMatrixWorld(true);
    const { copy, faces, planes, follow } = this.#slice;
    follow?.();
    const meshes = this.#meshes('visible', (p) => !this.isClear(p));
    const cutAway = ({ object, point }) => copy?.meshes.includes(object) && planes.some((plane) => plane.distanceToPoint(point) < 0);
    const hits = raycaster.intersectObjects(copy?.offsetNode.visible ? [...meshes, ...faces] : meshes, false);
    return hits.find((hit) => !cutAway(hit))?.object.userData.owner ?? null;
  }

  /** The points that reach furthest out of each part, in world space: now, or at each of some positions. */
  corners(scope = 'all', positions = null) {
    const choices = [this.#meshes(scope), this.#meshes('visible'), this.#meshes('all')];
    const found = choices.find((meshes) => meshes.length);
    const { copy, planes, follow } = this.#slice;
    const points = () => {
      this.root.updateMatrixWorld(true);
      follow?.();
      return found.flatMap((mesh) => {
        const all = furthest(mesh.geometry).map((p) => p.clone().applyMatrix4(mesh.matrixWorld));
        // Whatever is cut away is brought in to the cut, so a slice is framed as what is left.
        if (copy?.meshes.includes(mesh)) for (const p of all) for (const plane of planes) p.addScaledVector(plane.normal, -Math.min(plane.distanceToPoint(p), 0));
        return all;
      });
    };
    if (!positions) return points();
    const here = this.position;
    const all = positions.flatMap((at) => {
      this.setPosition(at);
      return points();
    });
    this.setPosition(here);
    this.root.updateMatrixWorld(true);
    return all;
  }

  radius() {
    return new Box3().setFromPoints(this.corners()).getSize(new Vector3()).length() / 2;
  }

  // ------------------------------------------------------------------ values

  /** Where a set is in its own cycle. Shifts run from 0 up to, not including, one period. */
  local(set, at = this.position) {
    const own = at - (this.sets.find((s) => s.id === set)?.shift ?? 0);
    return own < 0 ? own + this.period : own;
  }

  /** Set ids in the order they begin their cycles. */
  get order() {
    return [...this.sets].sort((a, b) => a.shift - b.shift).map((s) => s.id);
  }

  /** The first set to begin its cycle after a position, and how far off that is. */
  nextStart(at = this.position) {
    const [next] = this.sets.map((s) => ({ set: s.id, distance: this.wrap(s.shift - at) || this.period })).sort((a, b) => a.distance - b.distance);
    return next;
  }

  #phase(set, at = this.position) {
    const phases = this.info.cycle.phases ?? [];
    const own = this.local(set, at);
    return phases.find((p) => own >= p.from && own < p.to) ?? phases.at(-1);
  }

  phase(set = this.focus, at = this.position) {
    return this.#phase(set, at)?.label ?? '';
  }

  /** A set's phases in shared cycle positions. One that runs past the end comes back as two pieces. */
  phaseSpans(set = this.focus) {
    const shift = this.period - this.local(set, 0);
    return (this.info.cycle.phases ?? []).flatMap((phase) => {
      const from = (phase.from + shift) % this.period;
      const to = from + phase.to - phase.from;
      if (to <= this.period) return [{ phase, from, to }];
      return [{ phase, from, to: this.period }, { phase, from: 0, to: to - this.period }];
    });
  }

  /** A channel's value for one set. Channels marked `shared` are the same for every set. */
  read(channel, at = this.position, set = this.focus) {
    const own = channel.shared ? at : this.local(set, at);
    const i = Math.min(Math.floor(own), channel.values.length - 2);
    const f = own - i;
    return channel.values[i] * (1 - f) + channel.values[i + 1] * f;
  }
}
