// Side panel: the list of parts, one part's dimensions with their sources, and room for a second
// page beside the list. A bottom sheet on phones.
import { el, groupBy, withUnit } from './dom.js';

const $ = (id) => document.getElementById(id);

export class Side {
  #refreshDetailButtons = null;
  #page = 'list'; // what shows when no part is open: this, or 'learn'

  /** `changed` runs after anything that alters the picture. */
  constructor(model, changed) {
    this.model = model;
    this.changed = changed;
    this.panel = $('side');
    this.levels = Object.entries(model.info.confidence);
    this.sheet = matchMedia('(max-width: 899px)');
    this.open = false;
    this.docked = false; // under the picture and always open, where it would otherwise be a sheet over it
    this.backName = () => (this.#page === 'list' ? '‹ Parts' : '‹ Learn');
    this.follow = null; // opens a lesson at the step a note names
    this.busy = () => false; // whether a lesson has the picture already

    this.rows = new Map();
    this.repeated = (p) => p.copies.length > 1;
    const groups = groupBy(model.parts, (p) => p.group);
    this.groups = [...groups].map(([name, parts]) => {
      const box = el('input', {
        type: 'checkbox', 'aria-label': `Show ${name}`,
        onchange: (e) => this.#act(() => model.setVisible(parts.map((p) => p.id), e.target.checked)),
      });
      $('groups').append(el('section', {}, el('h3', {}, el('label', { class: 'check' }, box, name)), el('ul', {}, parts.map((p) => this.#row(p)))));
      return { box, parts };
    });
    $('show-all').addEventListener('click', () => this.#act(() => model.showAll()));
    $('by-confidence').addEventListener('change', (e) => this.#act(() => model.setByConfidence(e.target.checked)));
    $('open-parts').addEventListener('click', () => this.setOpen(!this.open));
    this.panel.querySelector('.close').addEventListener('click', () => this.setOpen(false));
    addEventListener('keydown', (e) => e.key === 'Escape' && (this.model.selected ? this.select(null) : this.setOpen(false)));
    this.sheet.addEventListener('change', () => this.setOpen(this.open));
    this.#dragToClose();
    this.#legend();
    this.panel.hidden = false;
    this.setOpen(false);
    this.refresh();
  }

  #act(change) {
    change();
    this.refresh();
    this.changed();
  }

  #row(p) {
    const show = el('input', {
      type: 'checkbox', 'aria-label': `Show ${p.label}`,
      onchange: (e) => this.#act(() => this.model.setVisible([p.id], e.target.checked)),
    });
    const swatch = el('i', { class: 'swatch' });
    const score = el('small', {}, `${p.sourced} of ${p.total} sourced`);
    const count = el('span', { class: 'count' }, ` ×${p.copies.length}`);
    const name = el('button', { class: 'name', type: 'button', onclick: () => this.select(this.#target(p), true) }, swatch, el('span', {}, p.label, count, score));
    const only = el('button', {
      class: 'only', type: 'button', 'aria-label': `Show only ${p.label}`,
      onclick: () => this.#act(() => this.model.isolate(this.model.only?.id === p.id ? null : { id: p.id, set: null })),
    }, 'Only');
    const row = el('li', {}, el('label', { class: 'hit' }, show), name, only);
    this.rows.set(p.id, { row, show, swatch, score, count, only });
    return row;
  }

  /** What choosing a part from the list means: every copy, or the one in the set being shown. */
  #target(p) {
    return { id: p.id, set: this.repeated(p) ? this.model.shownSet : null };
  }

  refresh() {
    const { model } = this;
    for (const p of model.parts) {
      const { row, show, swatch, score, count, only } = this.rows.get(p.id);
      const visible = model.isVisible(p);
      show.checked = visible;
      row.classList.toggle('off', !visible);
      swatch.style.background = model.byConfidence ? `#${p.scoreColor.getHexString()}` : p.color;
      score.hidden = !model.byConfidence;
      count.hidden = !this.repeated(p) || Boolean(model.shownSet);
      only.setAttribute('aria-pressed', model.only?.id === p.id);
    }
    for (const { box, parts } of this.groups) {
      const shown = parts.filter((p) => model.isVisible(p)).length;
      box.checked = shown === parts.length;
      box.indeterminate = shown > 0 && shown < parts.length;
    }
    $('show-all').hidden = this.#page !== 'list' || model.parts.every((p) => model.isVisible(p));
    $('legend').hidden = $('meaning').hidden = !model.byConfidence;
    this.#refreshDetailButtons?.();
  }

  showSet(set) {
    this.#act(() => this.model.showSet(set));
  }

  setOuter(how) {
    this.#act(() => this.model.setOuter(how));
  }

  /** Shows the details of { id, set }, or the list for null. `inside` if it was chosen from the list. */
  select(target, inside) {
    const from = this.model.selected;
    const inPanel = this.panel.contains(document.activeElement);
    this.model.select(target, inside);
    this.sync();
    if (target) {
      this.setOpen(true);
      this.panel.scrollTop = 0;
    } else if (from && inPanel) {
      const last = this.#page === 'list' ? this.rows.get(from.id).row.querySelector('.name') : $('side-learn').querySelector('h2');
      last?.focus();
    }
    this.changed();
  }

  /** Match the panel to the model, however it got the way it is. */
  sync() {
    const { selected } = this.model;
    this.#refreshDetailButtons = null;
    $('side-home').hidden = Boolean(selected);
    for (const page of ['list', 'learn']) $(`side-${page}`).hidden = Boolean(selected) || page !== this.#page;
    $('side-detail').hidden = !selected;
    if (selected) $('side-detail').replaceChildren(...this.#detail(this.model.part(selected.id)));
    $('by-confidence').checked = this.model.byConfidence;
    this.refresh();
  }

  /** Put a second page beside the list. `opened` hears which of the two the user picks. */
  addPage(opened) {
    $('side-title').hidden = true;
    $('side-tabs').hidden = false;
    for (const tab of $('side-tabs').children) {
      tab.addEventListener('click', () => {
        this.show(tab.value);
        opened(tab.value);
      });
    }
    this.show(this.#page);
  }

  show(page) {
    this.#page = page;
    for (const tab of $('side-tabs').children) tab.setAttribute('aria-pressed', tab.value === page);
    this.sync();
    this.panel.scrollTop = 0;
  }

  /** For when the button that had the focus is gone. */
  focusTab() {
    $('side-tabs').querySelector('[aria-pressed=true]').focus();
  }

  /** The same, back on a part's card if one is open. */
  focusCard() {
    if (this.model.selected) $('side-detail').querySelector('.back').focus();
    else this.focusTab();
  }

  /** What a part does, in a row that stays closed, and unfetched, until someone opens it. */
  #note(p) {
    const { model } = this;
    if (!model.noted?.has(p.id)) return null;
    const inside = el('div');
    const say = (...content) => inside.replaceChildren(...content);
    const load = async () => {
      say(el('p', { class: 'muted' }, 'Loading…'));
      try {
        const { sourceHash, notes } = await model.loadLessons();
        if (sourceHash !== model.info.sourceHash) return say(el('p', { class: 'muted' }, 'This page is out of date. Reload it to read this.'));
        const { lines, sources, lesson } = notes.find((n) => n.parts.includes(p.id));
        say(
          el('dl', {}, lines.flatMap(([heading, text]) => [el('dt', {}, heading), el('dd', {}, text)])),
          ...[lesson && !this.busy() && el('button', { class: 'follow', type: 'button', onclick: () => this.follow(lesson) }, lesson.say),
            sources.length && el('p', { class: 'muted' }, sources.length > 1 ? 'Sources: ' : 'Source: ', this.#links(sources))].filter(Boolean));
      } catch (error) {
        console.error(error);
        say(el('p', { class: 'muted' }, 'This could not be loaded. Check your connection.'), el('button', { type: 'button', onclick: load }, 'Try again'));
      }
    };
    return el('details', { class: 'note', ontoggle: (e) => e.target.open && !inside.hasChildNodes() && load() }, el('summary', {}, 'How it works'), inside);
  }

  #detail(p) {
    const { model } = this;
    const hide = el('button', { type: 'button', onclick: () => this.#act(() => model.setVisible([p.id], !model.isVisible(p))) });
    const only = el('button', { type: 'button', onclick: () => this.#act(() => model.isolate(model.only?.id === p.id ? null : model.selected)) });
    const whose = el('p', { class: 'whose' });
    // Hiding works on a kind of part, so with several on screen the button says how many go.
    this.#refreshDetailButtons = () => {
      const one = model.selected.set;
      const many = this.repeated(p) && !model.shownSet;
      whose.hidden = !this.repeated(p);
      whose.textContent = one ? model.setName(one) : `All ${p.copies.length}`;
      hide.textContent = (model.isVisible(p) ? 'Hide' : 'Show') + (many ? ` all ${p.copies.length}` : '');
      only.textContent = model.only?.id === p.id ? 'Show the rest' : many && !one ? 'Only these' : 'Only this';
    };
    const bar = el('div', { class: 'mix', 'aria-hidden': 'true' }, this.levels.filter(([id]) => p.count[id]).map(([id, level]) =>
      el('i', { style: `flex:${p.count[id]};background:${level.color}` })));
    const counts = el('p', { class: 'counts' }, this.levels.filter(([id]) => p.count[id]).map(([id, level]) =>
      el('span', { title: level.meaning }, this.#dot(id), `${p.count[id]} ${level.label.toLowerCase()}`)));
    return [
      el('div', { class: 'side-top' },
        el('button', { class: 'back', type: 'button', onclick: () => this.select(null) }, this.backName()),
        el('button', { class: 'close', type: 'button', 'aria-label': 'Close details', onclick: () => { this.select(null); this.setOpen(false); } }, '✕')),
      el('h2', {}, p.label), whose,
      el('div', { class: 'row' }, hide, only),
      this.#note(p),
      p.total ? bar : null, p.total ? counts : el('p', { class: 'muted' }, 'No dimensions listed.'),
      el('ul', { class: 'dims' }, p.dims.map((key) => this.#dim(key))),
      p.shape?.length ? el('details', {},
        el('summary', {}, `Other shape dimensions (${p.shape.length})`),
        el('ul', { class: 'dims' }, p.shape.map((key) => this.#dim(key)))) : null,
    ].filter(Boolean);
  }

  #dot(level) {
    return el('i', { class: 'dot', style: `background:${this.model.info.confidence[level].color}` });
  }

  #sources(ids) {
    return this.#links(ids.map((id) => this.model.info.sources[id]));
  }

  #links(sources) {
    return sources.flatMap(({ title, url }, i) => {
      const safe = /^https:\/\//.test(url ?? '');
      return [i ? '; ' : null, safe ? el('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, title) : title];
    });
  }

  #dim(key) {
    const d = this.model.info.dims[key];
    const show = (v) => (typeof v === 'number' ? withUnit(String(Number(v.toFixed(4))), d.unit) : v);
    const level = this.model.info.confidence[d.confidence];
    return el('li', {},
      el('div', { class: 'top' }, el('span', {}, d.label), el('span', {}, el('b', {}, show(d.value)), d.kind ? ` ${d.kind}` : '')),
      el('div', { class: 'why' }, el('span', { class: 'level', title: level.meaning }, this.#dot(d.confidence), level.label), el('span', {}, this.#sources(d.source))),
      d.from ? el('p', {}, `From ${d.from} to ${d.to}.`) : null,
      d.note ? el('p', {}, d.note) : null,
      d.expr ? el('p', {}, 'Formula: ', el('code', {}, d.expr)) : null,
      (d.alternates ?? []).map((a) => el('p', {}, 'Also listed: ', a.value == null ? el('code', {}, a.expr) : show(a.value),
        ' (', this.#sources(a.source), ')', a.note ? `. ${a.note}` : '')));
  }

  #legend() {
    const sourced = this.levels.filter(([, l]) => l.sourced).map(([, l]) => l.label.toLowerCase());
    const stops = [0, 0.25, 0.5, 0.75, 1].map((s) => `#${this.model.shareColor(s).getHexString()}`);
    $('ramp').style.background = `linear-gradient(90deg,${stops})`;
    $('meaning').textContent = `Each part is colored by how many of its dimensions are sourced, meaning ${sourced.join(' or ')}.`;
  }

  dock(on) {
    this.docked = on;
    this.setOpen(this.open);
  }

  /** On wide screens the panel is always there. On phones it slides up over the controls, unless it is docked. */
  setOpen(wanted) {
    const open = wanted || this.docked;
    const had = this.panel.contains(document.activeElement);
    this.open = open;
    this.panel.classList.toggle('open', open);
    this.panel.inert = this.sheet.matches && !open;
    this.panel.style.transform = '';
    $('open-parts').setAttribute('aria-expanded', open);
    if (this.sheet.matches && !open) {
      if (this.model.selected) this.select(null);
      if (had) $('open-parts').focus({ preventScroll: true });
    }
  }

  #dragToClose() {
    const handle = $('handle');
    let start = null;
    handle.addEventListener('pointerdown', (e) => {
      start = e.clientY;
      handle.setPointerCapture(e.pointerId);
    });
    handle.addEventListener('pointermove', (e) => {
      if (start != null) this.panel.style.transform = `translateY(${Math.max(0, e.clientY - start)}px)`;
    });
    const end = (e) => {
      if (start == null) return;
      const moved = e.clientY - start;
      start = null;
      this.setOpen(e.type === 'pointercancel' || moved < 60);
    };
    handle.addEventListener('pointerup', end);
    handle.addEventListener('pointercancel', end);
  }
}
