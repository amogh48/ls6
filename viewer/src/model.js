// Loads an exported assembly, moves it, and tracks what is shown and how it is colored.
// Knows nothing about what the assembly is: names, ranges and offsets all come from the file.
import { AnimationMixer, Box3, Color, Group, Vector3 } from 'three';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';

const MIDDLE = new Color('#8a8f98');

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
  return new Model(await new GLTFLoader().parseAsync(await from.file(entry.file), ''));
}

export class Model {
  constructor(gltf) {
    this.info = gltf.asset.extras.explorer;
    this.root = new Group().add(gltf.scene);
    this.period = this.info.cycle.period;
    this.position = 0;
    this.hidden = new Set();
    this.only = null;
    this.selected = null;
    this.byConfidence = false;

    const byId = new Map(this.info.parts.map((p) => [p.id, { ...p, meshes: [] }]));
    gltf.scene.traverse((node) => {
      const { part, offset } = node.userData;
      if (part) byId.get(part).node = node;
      if (offset) byId.get(offset).offsetNode = node;
    });
    this.parts = [...byId.values()];
    for (const p of this.parts) {
      p.node.traverse((o) => {
        if (!o.isMesh) return;
        o.frustumCulled = false; // morphs and motion leave the stored bounds behind
        o.userData.owner = p;
        p.meshes.push(o);
        if (p.reference) o.material.depthWrite = false;
      });
      p.ownColor = p.meshes[0].material.color.clone();
      this.#score(p);
    }

    this.mixer = new AnimationMixer(gltf.scene);
    this.clip = gltf.animations[0];
    this.mixer.clipAction(this.clip).play();
    this.setPosition(0);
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

  /** Cycle position in the assembly's own units. Whole cycles wrap; the end stays the end. */
  setPosition(value) {
    this.position = value > this.period || value < 0 ? ((value % this.period) + this.period) % this.period : value;
    // Stop just short of the end, where the mixer would loop back to the start.
    const share = Math.min(this.position / this.period, 1 - 1e-7);
    this.mixer.setTime(share * this.clip.duration);
  }

  /** 0 is assembled, 1 is fully apart. Moves only the outer nodes, so motion carries on. */
  setExplode(amount) {
    for (const p of this.parts) {
      const [x, y, z] = p.explode;
      p.offsetNode.position.set(x * amount, y * amount, z * amount);
    }
  }

  isVisible(p) {
    return this.only ? p.id === this.only : !this.hidden.has(p.id);
  }

  /** Showing or hiding a part by hand ends isolation and keeps what was on screen. */
  setVisible(ids, visible) {
    if (this.only) {
      this.hidden = new Set(this.parts.map((p) => p.id).filter((id) => id !== this.only));
      this.only = null;
    }
    for (const id of ids) this.hidden[visible ? 'delete' : 'add'](id);
    this.refresh();
  }

  /** Show one part alone. Null goes back to whatever was visible before. */
  isolate(id) {
    this.only = id;
    if (id) this.hidden.delete(id);
    this.refresh();
  }

  showAll() {
    this.only = null;
    this.hidden.clear();
    this.refresh();
  }

  select(id) {
    this.selected = id;
    this.refresh();
  }

  setByConfidence(on) {
    this.byConfidence = on;
    this.refresh();
  }

  refresh() {
    for (const p of this.parts) {
      p.offsetNode.visible = this.isVisible(p);
      const material = p.meshes[0].material;
      material.color.copy(this.byConfidence && !p.reference ? p.scoreColor : p.ownColor);
      // Selection changes brightness only, so a color always means the same thing.
      const lit = p.id === this.selected && !p.reference;
      material.emissive.copy(material.color);
      material.emissiveIntensity = lit ? 0.35 : 0;
      if (this.selected && !lit && !p.reference) material.color.multiplyScalar(0.3);
    }
  }

  /** The nearest visible part under a ray. Reference surfaces never count. */
  pick(raycaster) {
    this.root.updateMatrixWorld(true);
    const meshes = this.parts.filter((p) => !p.reference && this.isVisible(p)).flatMap((p) => p.meshes);
    return raycaster.intersectObjects(meshes, false)[0]?.object.userData.owner.id ?? null;
  }

  phase() {
    const phases = this.info.cycle.phases ?? [];
    return (phases.find((p) => this.position >= p.from && this.position < p.to) ?? phases.at(-1))?.label ?? '';
  }

  read(channel, at = this.position) {
    const i = Math.min(Math.floor(at), channel.values.length - 2);
    const f = at - i;
    return channel.values[i] * (1 - f) + channel.values[i + 1] * f;
  }

  /** Corners of a box around each part, in world space. Reference surfaces count only when alone. */
  corners(visibleOnly = false) {
    this.root.updateMatrixWorld(true);
    const shown = visibleOnly ? this.parts.filter((p) => this.isVisible(p)) : this.parts;
    const solid = shown.filter((p) => !p.reference);
    const wanted = solid.length ? solid : shown.length ? shown : this.parts;
    return wanted.flatMap((p) => p.meshes).flatMap((mesh) => {
      if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
      const { min, max } = mesh.geometry.boundingBox;
      return Array.from({ length: 8 }, (_, i) =>
        new Vector3(i & 1 ? max.x : min.x, i & 2 ? max.y : min.y, i & 4 ? max.z : min.z).applyMatrix4(mesh.matrixWorld));
    });
  }

  radius() {
    return new Box3().setFromPoints(this.corners()).getSize(new Vector3()).length() / 2;
  }
}
