// Loads an exported assembly, moves it, and tracks what is shown and how it is colored.
// Knows nothing about what the assembly is: names, ranges and offsets all come from the file.
//
// A file can hold several sets of the same parts, each running a fixed distance behind the last.
// A part is then one entry in the list with one copy per set. Parts outside every set have one copy.
import { AnimationMixer, Box3, Color, Group, Vector3 } from 'three';
import { MeshoptDecoder } from 'three/examples/jsm/libs/meshopt_decoder.module.js';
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
  const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
  return new Model(await loader.parseAsync(await from.file(entry.file), ''));
}

export class Model {
  constructor(gltf) {
    this.info = gltf.asset.extras.explorer;
    this.root = new Group().add(gltf.scene);
    this.period = this.info.cycle.period;
    this.position = 0;
    this.sets = this.info.sets?.items ?? [];
    this.focus = this.sets[0]?.id ?? null; // the set that readouts and charts describe
    this.shownSet = null; // null shows every set
    this.hidden = new Set(); // part ids
    this.only = null; // { id, set } while one part is shown alone. A null set means every copy.
    this.selected = null; // the same
    this.byConfidence = false;

    const byId = new Map(this.info.parts.map((p) => [p.id, { ...p, copies: [] }]));
    gltf.scene.traverse((node) => {
      const { part, set = null } = node.userData;
      if (part) byId.get(part).copies.push({ set, node, offsetNode: node.parent, meshes: [] });
    });
    this.parts = [...byId.values()];
    for (const p of this.parts) {
      for (const copy of p.copies) {
        copy.node.traverse((o) => {
          if (!o.isMesh) return;
          o.frustumCulled = false; // morphs and motion leave the stored bounds behind
          o.userData.owner = { id: p.id, set: copy.set };
          copy.meshes.push(o);
        });
        // The loader hands every copy the same material. Each needs its own to light up alone.
        copy.material = copy.meshes[0].material.clone();
        if (p.reference) copy.material.depthWrite = false;
        for (const mesh of copy.meshes) mesh.material = copy.material;
      }
      p.ownColor = p.copies[0].material.color.clone();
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
      for (const { offsetNode } of p.copies) offsetNode.position.set(x * amount, y * amount, z * amount);
    }
  }

  // ------------------------------------------------------------ what is shown

  part(id) {
    return this.parts.find((p) => p.id === id);
  }

  setName(set) {
    return `${this.info.sets.label} ${set}`;
  }

  /** Whether a kind of part is switched on, in whichever sets are shown. */
  isVisible(p) {
    return this.only ? p.id === this.only.id : !this.hidden.has(p.id);
  }

  /** The copies of a part in the sets being shown. */
  shownCopies(p) {
    const set = (this.only?.id === p.id && this.only.set) || this.shownSet;
    return p.copies.filter((copy) => !set || !copy.set || copy.set === set);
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
    this.refresh();
  }

  /** Show one set with the parts that serve them all, or every set for null. */
  showSet(set) {
    this.shownSet = set;
    if (this.only) this.only = { ...this.only, set: null };
    if (set) {
      this.focus = set;
      const part = this.selected && this.part(this.selected.id);
      if (part?.copies.length > 1) this.selected = { id: part.id, set };
    }
    this.refresh();
  }

  select(target) {
    this.selected = target;
    if (target?.set) this.focus = target.set;
    this.refresh();
  }

  setByConfidence(on) {
    this.byConfidence = on;
    this.refresh();
  }

  refresh() {
    const { selected } = this;
    for (const p of this.parts) {
      const shown = new Set(this.isVisible(p) ? this.shownCopies(p) : []);
      for (const copy of p.copies) {
        copy.offsetNode.visible = shown.has(copy);
        const { material } = copy;
        const scored = this.byConfidence && !p.reference;
        material.color.copy(scored ? p.scoreColor : p.ownColor);
        if (scored) material.color.multiplyScalar(p.shade ?? 1);
        // Selection changes brightness only, so a color always means the same thing.
        const lit = p.id === selected?.id && (!selected.set || selected.set === copy.set) && !p.reference;
        material.emissive.copy(material.color);
        material.emissiveIntensity = lit ? 0.35 : 0;
        if (selected && !lit && !p.reference) material.color.multiplyScalar(0.3);
      }
    }
  }

  /**
   * The meshes in a scope: 'visible' is what is on screen. 'set' leaves out parts that serve every
   * set. 'all' takes the shown sets whole, whether or not each part is switched on.
   */
  #meshes(scope, keep = () => true) {
    return this.parts.filter((p) => keep(p) && (scope === 'all' || this.isVisible(p)))
      .flatMap((p) => this.shownCopies(p))
      .filter((copy) => scope !== 'set' || !this.shownSet || copy.set).flatMap((copy) => copy.meshes);
  }

  /** The nearest visible part under a ray, as { id, set }. Reference surfaces never count. */
  pick(raycaster) {
    this.root.updateMatrixWorld(true);
    return raycaster.intersectObjects(this.#meshes('visible', (p) => !p.reference), false)[0]?.object.userData.owner ?? null;
  }

  /** Corners of a box around each part, in world space. Reference surfaces count only when alone. */
  corners(scope = 'all') {
    this.root.updateMatrixWorld(true);
    const choices = [this.#meshes(scope, (p) => !p.reference), this.#meshes(scope), this.#meshes('visible'), this.#meshes('all')];
    return choices.find((meshes) => meshes.length).flatMap((mesh) => {
      if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
      const { min, max } = mesh.geometry.boundingBox;
      return Array.from({ length: 8 }, (_, i) =>
        new Vector3(i & 1 ? max.x : min.x, i & 2 ? max.y : min.y, i & 4 ? max.z : min.z).applyMatrix4(mesh.matrixWorld));
    });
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

  phase(set = this.focus, at = this.position) {
    const phases = this.info.cycle.phases ?? [];
    const own = this.local(set, at);
    return (phases.find((p) => own >= p.from && own < p.to) ?? phases.at(-1))?.label ?? '';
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

  /** A channel's value for the set in focus. Channels marked `shared` are the same for every set. */
  read(channel, at = this.position) {
    const own = channel.shared ? at : this.local(this.focus, at);
    const i = Math.min(Math.floor(own), channel.values.length - 2);
    const f = own - i;
    return channel.values[i] * (1 - f) + channel.values[i + 1] * f;
  }
}
