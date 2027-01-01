// Names for a few copies, in the margins on either side of the picture, each with a line to what it
// names. The name of a set has an arrow too, for the way it is moving. Margins keep them off the parts and off each other.
// While sets stand side by side, each name sits under its own pane and needs no line.
// On a small screen they can go in a row under the picture instead, where that leaves it bigger.
import { Vector3 } from 'three';
import { el, svg } from './dom.js';

const EDGE = 16; // CSS pixels kept clear at the sides
const TOP = 70; // room for the title
const APART = 34; // from one name to the next in the same margin
const FOOT = 48; // kept clear for the names under panes, or under the picture
const GAP = 8; // from one name to the next in a row
const NONE = [];
const RESTING = 1e-4; // share of the whole model a copy must move in one unit to count as moving

export class Labels {
  constructor(host, stage, model) {
    Object.assign(this, { host, stage, model });
    this.items = NONE;
    this.shown = '[]';
    this.size = model.radius();
  }

  /**
   * `labels` is a list of { part, set, say }. Without `say`, a label names its set, and without `set`
   * more than just that part. `whole` says so of a label with both. Without `part`, it names the illustration,
   * or the `half` of it in this `color`.
   * It goes in the nearer margin, or on the `side` it asks for. `off` is as for `Model.middle`.
   */
  show(labels = NONE) {
    const wanted = JSON.stringify(labels);
    if (wanted === this.shown) return;
    this.shown = wanted;
    this.items = labels.map(({ part, set = null, say, side, off, half, color, whole = Boolean(set) !== Boolean(say) }) => {
      const arrow = el('i', {});
      const key = color && el('i', { class: 'key', style: `background:${color}` });
      if (!part) return { copy: null, set, half, arrow, box: el('span', { class: 'drawn' }, key, say), line: svg('line'), end: svg('circle', { r: 3 }) };
      const p = this.model.part(part);
      return {
        copy: p.copies.find((c) => c.set === set || !c.set), set, side, off, arrow, whole,
        box: el('span', {}, say ?? (set ? this.model.setName(set) : p.label), say ? null : arrow),
        line: svg('line'), end: svg('circle', { r: 3 }),
      };
    });
    this.host.replaceChildren(svg('svg', {}, this.items.flatMap((i) => [i.line, i.end])), ...this.items.map((i) => i.box));
    for (const item of this.items) item.wide = item.box.offsetWidth;
  }

  /** How much of each side of the view the names take up. */
  get margin() {
    return this.items.length && !this.stage.panes ? Math.max(...this.items.map((i) => i.wide)) + 2 * EDGE : 0;
  }

  /** How much of the bottom of the view they take up. */
  get foot() {
    return this.stage.panes ? FOOT : 0;
  }

  /** What they take up in a row under the picture, or null if they can't go there. */
  get row() {
    return this.items.length && !this.stage.panes ? FOOT : null;
  }

  /** The part whose name is at a point in the window, or null. */
  at(x, y) {
    const item = this.items.find(({ box }) => {
      const { left, right, top, bottom } = box.getBoundingClientRect();
      return x >= left && x <= right && y >= top && y <= bottom;
    });
    return item?.copy?.meshes[0].userData.owner.id ?? null;
  }

  #onScreen(point) {
    const { x, y, z } = point.project(this.stage.camera);
    return { x: ((x + 1) / 2) * this.host.clientWidth, y: ((1 - y) / 2) * this.host.clientHeight, ahead: z < 1 };
  }

  /** Follow the picture. Runs after each time it is drawn. */
  place() {
    const { panes } = this.stage;
    this.host.classList.toggle('panes', Boolean(panes));
    if (!this.items.length) return;
    if (panes) return this.#underPanes(panes);
    const { clientWidth: w, clientHeight: h } = this.host;
    const under = Boolean(this.stage.room?.under);
    const reach = Math.min(w / 2 - EDGE, h * 0.8); // near the parts, however wide the window is
    for (const item of this.items) {
      const { copy } = item;
      const mesh = copy ? copy.meshes[0] : this.model.columnMesh;
      item.shown = Boolean(mesh);
      if (!mesh) continue;
      const middle = this.model.middle(copy, item);
      item.at = this.#onScreen(middle);
      item.shown = (copy?.offsetNode ?? mesh).visible && item.at.ahead && item.at.x > 0 && item.at.x < w && item.at.y > 0 && item.at.y < h;
      if (item.box.contains(item.arrow)) this.#point(item, middle);
      item.left = item.side ? item.side === 'left' : item.at.x < w / 2;
      item.y = Math.min(Math.max(item.at.y, TOP), h - APART);
    }
    for (const left of [true, false]) {
      const column = this.items.filter((i) => i.shown && i.left === left).sort((a, b) => a.y - b.y);
      column.forEach((item, i) => (item.y = Math.max(item.y, i ? column[i - 1].y + APART : 0)));
    }
    if (under) this.#inRow(w);
    for (const { shown, left, wide, at, y: beside, row, box, line, end } of this.items) {
      for (const node of [box, line, end]) node.style.display = shown ? '' : 'none';
      if (!shown) continue;
      const x = under ? row : left ? w / 2 - reach : w / 2 + reach - wide;
      const y = under ? h - FOOT / 2 : beside;
      box.style.transform = `translate(${x}px, ${y}px) translateY(-50%)`;
      const from = under ? { x1: x + wide / 2, y1: y - box.offsetHeight / 2 } : { x1: left ? x + wide : x, y1: y };
      for (const [name, value] of Object.entries({ ...from, x2: at.x, y2: at.y })) line.setAttribute(name, value);
      end.setAttribute('cx', at.x);
      end.setAttribute('cy', at.y);
    }
    if (!this.stage.queued) this.#fadeCovered();
  }

  /** Each name as near as it can be to straight under its part, in one row and off the others. */
  #inRow(w) {
    const row = this.items.filter((i) => i.shown).sort((a, b) => a.at.x - b.at.x);
    row.forEach((item, i) => {
      const before = row[i - 1];
      item.row = Math.max(item.at.x - item.wide / 2, before ? before.row + before.wide + GAP : EDGE);
    });
    row.reduceRight((end, item) => (item.row = Math.min(item.row, end - item.wide)) - GAP, w - EDGE);
  }

  /** Turn a name's arrow the way its copy is moving on screen. */
  #point({ copy, arrow }, from) {
    const step = this.model.heading(copy);
    const [now, next] = [from, from.clone().add(step)].map((p) => this.#onScreen(p.clone()));
    arrow.textContent = step.length() < this.size * RESTING ? '' : next.y < now.y ? '↑' : '↓';
  }

  #underPanes(panes) {
    const { clientWidth: w, clientHeight: h } = this.host;
    for (const item of this.items) {
      const { copy, set, wide, box, line, end } = item;
      const pane = panes.indexOf(set);
      for (const node of [line, end]) node.style.display = 'none';
      box.style.display = pane < 0 ? 'none' : '';
      if (pane < 0) continue;
      box.classList.remove('covered');
      box.style.transform = `translate(${((pane + 0.5) * w) / panes.length - wide / 2}px, ${h - FOOT / 2}px) translateY(-50%)`;
      this.model.alone(set, panes[0], () => this.#point(item, new Vector3().setFromMatrixPosition(copy.node.matrixWorld)));
    }
  }

  /** Once the picture is still, fade the names of what something else hides. */
  #fadeCovered() {
    const view = this.host.getBoundingClientRect();
    for (const { shown, at, copy, box, whole } of this.items) {
      if (!copy) continue; // it can be seen through whatever is inside it
      const nearest = shown && this.stage.partAt(view.left + at.x, view.top + at.y);
      const { id, set } = copy.meshes[0].userData.owner;
      // A label for a whole set, or for what several parts make up, is not covered by the rest of it.
      box.classList.toggle('covered', Boolean(nearest) && (nearest.set !== set || (!whole && nearest.id !== id)));
    }
  }
}
