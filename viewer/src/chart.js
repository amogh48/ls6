// Charts over the whole cycle, with a cursor at the current position. Dragging any of them scrubs.
//   Lines   the channels marked `chart`, for the set in focus
//   Strips  every set's phases, one row each, in the order they start
import { el, groupBy, svg, withUnit } from './dom.js';

const SIDE = { left: 34, right: 10 }; // the same in every chart, so the cursors line up

/** One line chart per unit, so no chart ever needs two scales. */
export function buildCharts(host, model, onScrub) {
  const { phases } = model.info.cycle;
  const strips = model.sets.length > 1 && phases?.length ? [new Strips(model, onScrub)] : [];
  const units = groupBy(model.info.channels.filter((c) => c.chart), (c) => c.unit);
  const lines = [...units].map(([unit, channels]) => new Lines(model, onScrub, channels, unit));
  const charts = [...lines, ...strips];
  host.append(...charts.map((c) => c.node));
  host.hidden = !charts.length;
  if (charts.length > 1) {
    // Upright phones have room for one chart at a time. Everywhere else the tabs are hidden.
    const tabs = charts.map((c) => el('button', { type: 'button', onclick: () => pick(c) }, c.title));
    const pick = (chosen) => charts.forEach((c, i) => {
      c.node.classList.toggle('current', c === chosen);
      tabs[i].setAttribute('aria-pressed', c === chosen);
    });
    host.prepend(el('div', { class: 'tabs', role: 'group', 'aria-label': 'Chart' }, tabs));
    pick(charts[0]);
  }
  return {
    move: () => charts.forEach((c) => c.move()),
    refocus: () => charts.forEach((c) => c.refocus()),
    /** Keep just the chart of one kind in a crowded panel, or null for the usual ones. `ids` keeps just some of its lines. */
    only: (name, ids = null) => {
      host.classList.toggle('one', Boolean(name));
      charts.forEach((c) => c.node.classList.toggle('wanted', c.name === name));
      lines.forEach((c) => c.keep(ids));
    },
  };
}

function niceStep(span) {
  const rough = span / 3;
  const size = 10 ** Math.floor(Math.log10(rough));
  return size * [1, 2, 5, 10].find((k) => k * size >= rough);
}

/** Sizing, cursor, scrubbing and hover. Subclasses draw, and say what the pointer is over. */
class Chart {
  constructor(model, onScrub, name, title, pad) {
    Object.assign(this, { model, name, title, pad });
    this.svg = svg('svg', { role: 'img' });
    this.tip = el('div', { class: 'tip', hidden: true });
    this.plot = el('div', { class: 'plot' }, this.svg, this.tip);
    this.node = el('div', { class: `chart ${name}` }, this.plot);
    new ResizeObserver(() => this.layout()).observe(this.plot);

    let held = false;
    const at = (e) => {
      const box = this.svg.getBoundingClientRect();
      const share = (e.clientX - box.left - SIDE.left) / (box.width - SIDE.left - SIDE.right);
      return Math.round(Math.min(Math.max(share, 0), 1) * model.period);
    };
    this.plot.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;
      held = true;
      this.plot.setPointerCapture(e.pointerId);
      this.#hover(null);
      onScrub(at(e));
    });
    this.plot.addEventListener('pointermove', (e) => {
      if (held) onScrub(at(e));
      else if (e.pointerType === 'mouse') this.#hover(at(e), e.clientY - this.svg.getBoundingClientRect().top);
    });
    for (const type of ['pointerup', 'pointercancel']) this.plot.addEventListener(type, () => (held = false));
    this.plot.addEventListener('pointerleave', () => this.#hover(null));
  }

  layout() {
    const { clientWidth: w, clientHeight: h } = this.plot;
    if (!w || !h) return;
    Object.assign(this, { w, h });
    this.svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
    const ends = { y1: this.pad.top, y2: h - this.pad.bottom };
    this.hair = svg('line', { class: 'hair', ...ends, visibility: 'hidden' });
    this.cursor = svg('line', { class: 'cursor', ...ends });
    this.svg.replaceChildren(...this.draw(), this.hair, this.cursor, ...this.marks());
    this.svg.setAttribute('aria-label', this.describe());
    this.move();
  }

  x(value) {
    return SIDE.left + (value / this.model.period) * (this.w - SIDE.left - SIDE.right);
  }

  marks() {
    return [];
  }

  move() {
    if (!this.cursor) return;
    const x = this.x(this.model.position);
    this.cursor.setAttribute('x1', x);
    this.cursor.setAttribute('x2', x);
  }

  refocus() {
    this.#hover(null);
    this.layout();
  }

  #hover(at, y) {
    this.tip.hidden = at == null;
    this.hair?.setAttribute('visibility', at == null ? 'hidden' : 'visible');
    if (at == null || !this.hair) return;
    const x = this.x(at);
    this.hair.setAttribute('x1', x);
    this.hair.setAttribute('x2', x);
    this.tip.replaceChildren(el('div', { class: 'muted' }, withUnit(String(at), this.model.info.cycle.unit)), ...this.explain(at, y));
    const right = x > this.w / 2;
    this.tip.style.left = right ? '' : `${x + 10}px`;
    this.tip.style.right = right ? `${this.w - x + 10}px` : '';
  }
}

class Lines extends Chart {
  constructor(model, onScrub, channels, unit) {
    super(model, onScrub, 'lines', channels[0].chart, { top: 20, bottom: 18 });
    Object.assign(this, { channels, unit, every: channels });
    const all = channels.flatMap((c) => c.values);
    this.step = niceStep(Math.max(...all) - Math.min(0, ...all) || 1);
    this.low = Math.floor(Math.min(0, ...all) / this.step + 1e-9) * this.step;
    this.high = Math.ceil(Math.max(...all) / this.step - 1e-9) * this.step;
  }

  /** Draw only some of the channels, on the same scale as ever, or null for all of them. */
  keep(ids) {
    const channels = this.every.filter((c) => !ids || ids.includes(c.id));
    if (String(channels.map((c) => c.id)) === String(this.channels.map((c) => c.id))) return;
    this.channels = channels;
    this.dots = null; // the old ones, if the chart is out of sight and can't be drawn yet
    this.layout();
  }

  describe() {
    const { model, unit } = this;
    const peaks = this.channels.map((c) => `${c.label} peaks at ${withUnit(Math.max(...c.values).toFixed(c.decimals), unit)}`);
    const whose = model.focus ? `${model.setName(model.focus)}. ` : '';
    return `${whose}${peaks.join('. ')}. The readouts give the values at any position.`;
  }

  y(value) {
    return this.h - this.pad.bottom - ((value - this.low) / (this.high - this.low)) * (this.h - this.pad.top - this.pad.bottom);
  }

  draw() {
    const { model, w, h, pad } = this;
    const parts = [];
    const digits = Math.max(0, -Math.floor(Math.log10(this.step) + 1e-9));
    for (let v = this.low; v <= this.high + this.step / 2; v += this.step) {
      parts.push(
        svg('line', { class: 'grid', x1: SIDE.left, x2: w - SIDE.right, y1: this.y(v), y2: this.y(v) }),
        svg('text', { class: 'tick', x: SIDE.left - 6, y: this.y(v) + 4, 'text-anchor': 'end' }, v.toFixed(digits)),
      );
    }
    const spans = model.phaseSpans();
    for (const { phase, from, to } of spans) {
      if (from) parts.push(svg('line', { class: 'grid', x1: this.x(from), x2: this.x(from), y1: pad.top, y2: h - pad.bottom }));
      // A phase cut in two by the end of the cycle may have no piece wide enough for its name.
      const wide = this.x(to) - this.x(from) >= phase.label.length * 6;
      if (wide) parts.push(svg('text', { class: 'tick', x: this.x((from + to) / 2), y: h - 4, 'text-anchor': 'middle' }, phase.label));
    }
    if (!spans.length) {
      for (const [v, anchor] of [[0, 'start'], [model.period, 'end']]) {
        parts.push(svg('text', { class: 'tick', x: this.x(v), y: h - 4, 'text-anchor': anchor }, withUnit(String(v), model.info.cycle.unit)));
      }
    }
    const names = [];
    for (const c of this.channels) {
      const values = Array.from({ length: model.period + 1 }, (_, i) => model.read(c, i));
      const d = values.map((v, i) => `${i ? 'L' : 'M'}${this.x(i).toFixed(1)} ${this.y(v).toFixed(1)}`).join('');
      parts.push(svg('path', { class: 'line', d, stroke: c.color }));
      names.push({ c, x: this.x(values.indexOf(Math.max(...values))) });
    }
    // Names sit over their peaks, kept inside the chart and off each other.
    names.sort((a, b) => a.x - b.x);
    const half = 48;
    let edge = SIDE.left;
    names.forEach((n, i) => {
      const last = w - SIDE.right - half * (2 * (names.length - i) - 1);
      n.x = Math.max(edge + half, Math.min(n.x, last));
      edge = n.x + half;
      parts.push(svg('text', { class: 'name', x: n.x, y: pad.top - 7, 'text-anchor': 'middle' }, n.c.label));
    });
    return parts;
  }

  marks() {
    this.dots = this.channels.map((c) => svg('circle', { class: 'dot', r: 4, fill: c.color }));
    return this.dots;
  }

  move() {
    super.move();
    this.dots?.forEach((dot, i) => {
      dot.setAttribute('cx', this.x(this.model.position));
      dot.setAttribute('cy', this.y(this.model.read(this.channels[i])));
    });
  }

  explain(at) {
    return this.channels.map((c) => el('div', {},
      el('i', { class: 'key', style: `background:${c.color}` }),
      el('b', {}, withUnit(this.model.read(c, at).toFixed(c.decimals), this.unit)), ` ${c.label}`));
  }
}

class Strips extends Chart {
  constructor(model, onScrub) {
    super(model, onScrub, 'strips', model.info.cycle.order_label ?? model.info.sets.label, { top: 2, bottom: 2 });
    this.rows = [...model.sets].sort((a, b) => a.shift - b.shift);
    this.node.prepend(el('div', { class: 'strip-key' },
      el('b', {}, this.title),
      model.info.cycle.phases.map((p) => el('span', {}, el('i', { class: 'swatch', style: `background:${this.#color(p)}` }), p.label))));
  }

  #color(phase) {
    return phase.color ?? '#626c7a';
  }

  describe() {
    const { model } = this;
    const first = model.info.cycle.phases[0].label;
    return `${this.title}: ${this.rows.map((r) => r.id).join(', ')}. ${model.info.sets.label} rows, sorted by when ${first} starts.`;
  }

  #pitch() {
    return (this.h - this.pad.top - this.pad.bottom) / this.rows.length;
  }

  draw() {
    const { model } = this;
    const pitch = this.#pitch();
    const thick = Math.max(pitch - 2, 2);
    return this.rows.flatMap(({ id }, i) => {
      const y = this.pad.top + i * pitch + (pitch - thick) / 2;
      const mine = (model.litSets ?? [model.focus]).includes(id);
      return [
        ...model.phaseSpans(id).map(({ phase, from, to }) => svg('rect', {
          class: 'span', x: this.x(from) + 1, width: Math.max(this.x(to) - this.x(from) - 2, 0), y, height: thick, rx: Math.min(2, thick / 3), fill: this.#color(phase),
        })),
        svg('text', { class: mine ? 'tick focus' : 'tick', x: SIDE.left - 8, y: y + thick / 2, 'text-anchor': 'end', 'dominant-baseline': 'central', style: `font-size:${Math.min(11, pitch)}px` }, id),
        mine && svg('rect', { class: 'mine', x: this.x(0) - 1.5, width: this.x(model.period) - this.x(0) + 3, y: y - 1.5, height: thick + 3, rx: 3 }),
      ].filter(Boolean);
    });
  }

  explain(at, y) {
    const row = this.rows[Math.min(Math.max(Math.floor((y - this.pad.top) / this.#pitch()), 0), this.rows.length - 1)];
    const phase = this.model.info.cycle.phases.find((p) => p.label === this.model.phase(row.id, at));
    return [el('div', {}, el('i', { class: 'swatch', style: `background:${this.#color(phase)}` }), el('b', {}, this.model.setName(row.id)), ` ${phase.label}`)];
  }
}
