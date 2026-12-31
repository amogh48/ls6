// Channels marked `chart`, drawn over the whole cycle with a cursor at the current position.
import { el, groupBy, svg, withUnit } from './dom.js';

const PAD = { left: 34, right: 10, top: 20, bottom: 18 };

/** One chart per unit, so no chart ever needs two scales. */
export function buildCharts(host, model, onScrub) {
  const units = groupBy(model.info.channels.filter((c) => c.chart), (c) => c.unit);
  const charts = [...units].map(([unit, channels]) => new Chart(model, channels, unit, onScrub));
  host.append(...charts.map((c) => c.node));
  host.hidden = !charts.length;
  return () => charts.forEach((c) => c.move());
}

function niceStep(span) {
  const rough = span / 3;
  const size = 10 ** Math.floor(Math.log10(rough));
  return size * [1, 2, 5, 10].find((k) => k * size >= rough);
}

class Chart {
  constructor(model, channels, unit, onScrub) {
    Object.assign(this, { model, channels, unit });
    const all = channels.flatMap((c) => c.values);
    this.step = niceStep(Math.max(...all) - Math.min(0, ...all) || 1);
    this.low = Math.floor(Math.min(0, ...all) / this.step + 1e-9) * this.step;
    this.high = Math.ceil(Math.max(...all) / this.step - 1e-9) * this.step;
    const peaks = channels.map((c) => `${c.label} peaks at ${withUnit(Math.max(...c.values).toFixed(c.decimals), unit)}`);
    this.svg = svg('svg', { role: 'img', 'aria-label': `${peaks.join('. ')}. The readouts give the values at any position.` });
    this.tip = el('div', { class: 'tip', hidden: true });
    this.node = el('div', { class: 'chart' }, this.svg, this.tip);
    new ResizeObserver(() => this.#layout()).observe(this.node);

    let held = false;
    const at = (e) => {
      const box = this.svg.getBoundingClientRect();
      const share = (e.clientX - box.left - PAD.left) / (box.width - PAD.left - PAD.right);
      return Math.round(Math.min(Math.max(share, 0), 1) * model.period);
    };
    this.node.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;
      held = true;
      this.node.setPointerCapture(e.pointerId);
      this.#hover(null);
      onScrub(at(e));
    });
    this.node.addEventListener('pointermove', (e) => {
      if (held) onScrub(at(e));
      else if (e.pointerType === 'mouse') this.#hover(at(e));
    });
    for (const type of ['pointerup', 'pointercancel']) this.node.addEventListener(type, () => (held = false));
    this.node.addEventListener('pointerleave', () => this.#hover(null));
  }

  #layout() {
    const { clientWidth: w, clientHeight: h } = this.node;
    if (!w || !h) return;
    const { model } = this;
    this.x = (v) => PAD.left + (v / model.period) * (w - PAD.left - PAD.right);
    this.y = (v) => h - PAD.bottom - ((v - this.low) / (this.high - this.low)) * (h - PAD.top - PAD.bottom);
    this.svg.setAttribute('viewBox', `0 0 ${w} ${h}`);
    const parts = [];
    const digits = Math.max(0, -Math.floor(Math.log10(this.step) + 1e-9));
    for (let v = this.low; v <= this.high + this.step / 2; v += this.step) {
      parts.push(
        svg('line', { class: 'grid', x1: PAD.left, x2: w - PAD.right, y1: this.y(v), y2: this.y(v) }),
        svg('text', { class: 'tick', x: PAD.left - 6, y: this.y(v) + 4, 'text-anchor': 'end' }, v.toFixed(digits)),
      );
    }
    const { phases, unit } = model.info.cycle;
    if (phases?.length) {
      for (const p of phases) {
        if (p.from) parts.push(svg('line', { class: 'grid', x1: this.x(p.from), x2: this.x(p.from), y1: PAD.top, y2: h - PAD.bottom }));
        parts.push(svg('text', { class: 'tick', x: this.x((p.from + p.to) / 2), y: h - 4, 'text-anchor': 'middle' }, p.label));
      }
    } else {
      for (const [v, anchor] of [[0, 'start'], [model.period, 'end']]) {
        parts.push(svg('text', { class: 'tick', x: this.x(v), y: h - 4, 'text-anchor': anchor }, withUnit(String(v), unit)));
      }
    }
    for (const c of this.channels) {
      const d = c.values.map((v, i) => `${i ? 'L' : 'M'}${this.x(i).toFixed(1)} ${this.y(v).toFixed(1)}`).join('');
      parts.push(svg('path', { class: 'line', d, stroke: c.color }));
      const top = c.values.indexOf(Math.max(...c.values));
      const x = Math.min(Math.max(this.x(top), PAD.left + 48), w - PAD.right - 48);
      parts.push(svg('text', { class: 'name', x, y: PAD.top - 7, 'text-anchor': 'middle' }, c.label));
    }
    this.hair = svg('line', { class: 'hair', y1: PAD.top, y2: h - PAD.bottom, visibility: 'hidden' });
    this.cursor = svg('line', { class: 'cursor', y1: PAD.top, y2: h - PAD.bottom });
    this.dots = this.channels.map((c) => svg('circle', { class: 'dot', r: 4, fill: c.color }));
    this.svg.replaceChildren(...parts, this.hair, this.cursor, ...this.dots);
    this.move();
  }

  move() {
    if (!this.cursor) return;
    const x = this.x(this.model.position);
    this.cursor.setAttribute('x1', x);
    this.cursor.setAttribute('x2', x);
    this.channels.forEach((c, i) => {
      this.dots[i].setAttribute('cx', x);
      this.dots[i].setAttribute('cy', this.y(this.model.read(c)));
    });
  }

  #hover(at) {
    this.tip.hidden = at == null;
    this.hair?.setAttribute('visibility', at == null ? 'hidden' : 'visible');
    if (at == null || !this.hair) return;
    const x = this.x(at);
    this.hair.setAttribute('x1', x);
    this.hair.setAttribute('x2', x);
    this.tip.replaceChildren(
      el('div', { class: 'muted' }, withUnit(String(at), this.model.info.cycle.unit)),
      ...this.channels.map((c) => el('div', {},
        el('i', { class: 'key', style: `background:${c.color}` }),
        el('b', {}, withUnit(this.model.read(c, at).toFixed(c.decimals), this.unit)), ` ${c.label}`)),
    );
    const right = x > this.node.clientWidth / 2;
    this.tip.style.left = right ? '' : `${x + 10}px`;
    this.tip.style.right = right ? `${this.node.clientWidth - x + 10}px` : '';
  }
}
