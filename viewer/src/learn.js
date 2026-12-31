// The page side of lessons: the list to pick from, the card for one step, and its live values.
import { el, reading, withUnit } from './dom.js';

export class Learn {
  #lessons = null;
  #shown = null; // the step the card was built for
  #latest = null; // the lesson it was part of
  #visiting = false; // whether it was opened from a part's card

  constructor({ model, lesson, side, page, table, restore }) {
    Object.assign(this, { model, lesson, side, page, table, restore });
    restore.addEventListener('click', () => {
      lesson.show();
      this.title.focus({ preventScroll: true });
    });
  }

  /** Fetch the lessons the first time they are asked for. */
  async open() {
    if (this.lesson.paused) this.lesson.resume();
    if (!this.#lessons) {
      this.page.replaceChildren(el('p', { class: 'muted' }, 'Loading lessons…'));
      try {
        const { sourceHash, lessons } = await this.model.loadLessons();
        if (sourceHash !== this.model.info.sourceHash) return this.page.replaceChildren(el('p', { class: 'muted' }, 'This page is out of date. Reload it to get the lessons.'));
        this.#lessons = lessons;
      } catch (error) {
        console.error(error);
        return this.page.replaceChildren(
          el('p', { class: 'muted' }, 'The lessons could not be loaded. Check your connection.'),
          el('button', { type: 'button', onclick: () => this.open() }, 'Try again'));
      }
    }
    this.update();
  }

  /** From a part's card into one step of a lesson. Ending it leads back to the card. */
  async visit({ id, step }) {
    this.#lessons ??= (await this.model.loadLessons()).lessons;
    const wanted = this.#lessons.find((l) => l.id === id);
    this.#visiting = true;
    this.side.show('learn');
    this.lesson.begin(wanted, wanted.steps.findIndex((s) => s.id === step));
  }

  /** Match the page to the lesson. Rebuilds only when the step is a new one. */
  update() {
    const { lesson, page } = this;
    if (!this.#lessons) return;
    if (!lesson.now && this.#visiting) {
      this.#visiting = false;
      this.side.show('list');
      this.side.focusCard();
    }
    if (!lesson.running) {
      const inside = page.contains(document.activeElement);
      this.#shown = null;
      page.replaceChildren(...this.#list());
      if (inside) page.querySelectorAll('.lessons button')[Math.max(this.#lessons.indexOf(this.#latest), 0)]?.focus(); // the one that was pressed is gone
    } else if (this.#shown !== lesson.step) {
      this.#shown = lesson.step;
      this.#latest = lesson.now;
      page.replaceChildren(...this.#card());
      page.parentElement.scrollTop = 0;
      if (!page.hidden) this.title.focus({ preventScroll: true });
    }
    if (lesson.running) {
      this.#refreshCard();
      this.#fillTable();
    }
    this.move();
  }

  #list() {
    const inside = (l) => [el('b', {}, l.title), el('span', { class: 'muted' }, l.about)];
    return [
      el('p', { class: 'muted' }, 'Short experiments with the model itself. Your own view comes back when you finish.'),
      el('ul', { class: 'lessons' }, this.#lessons.map((l) => el('li', {}, el('button', { type: 'button', onclick: () => this.lesson.begin(l) }, inside(l))))),
    ];
  }

  /** Begin a lesson by its id. */
  start(id) {
    const wanted = this.#lessons?.find((l) => l.id === id);
    if (wanted) this.lesson.begin(wanted);
  }

  // --------------------------------------------------------------- the card

  /** The lesson after this one, if there is one. */
  get #following() {
    return this.#lessons[this.#lessons.indexOf(this.lesson.now) + 1];
  }

  #button(text, onclick) {
    return el('button', { type: 'button', onclick }, text);
  }

  #card() {
    const { lesson } = this;
    const { now, step, index } = lesson;
    const { ask, turn, flip, next, pairs, beside, layers, places } = step;
    const last = index === now.steps.length - 1;
    const after = last && this.#following;
    this.title = el('h2', { tabindex: -1 }, step.title);
    this.choices = ask?.choices.map((c, i) => this.#button(c.say, () => lesson.choose(i))) ?? [];
    [this.reply, this.hinted, this.then] = ['reply', 'hint', 'then'].map((name) => el('p', { class: name, role: 'status' }));
    this.hint = ask?.hint && this.#button('Hint', () => lesson.hint());
    this.reveal = (next || ask?.hidden != null) && this.#button('Show me', () => (next ? lesson.revealAll() : lesson.reveal()));
    this.run = turn && this.#button(turn.say, () => lesson.run());
    this.flips = (flip ?? []).map((at) => ({ at, button: this.#button(withUnit(String(at), this.model.info.cycle.unit), () => lesson.playback.scrub(at)) }));
    this.views = beside ? [false, true].map((apart) => this.#button(apart ? now.views.apart : now.views.together, () => lesson.setApart(apart))) : [];
    this.turned = beside && el('p', { class: 'muted' }, now.views.note);
    this.next = next && this.#button(next.say, () => (lesson.complete ? lesson.go(index) : lesson.advance()));
    this.slots = next ? this.model.sets.map(() => el('li')) : [];
    this.latest = next && el('p', { class: 'muted', role: 'status' });
    this.pairs = pairs ? lesson.pairs.map((pair, i) => el('button', {
      type: 'button', 'aria-label': pair.map((set) => this.model.setName(set)).join(' and '), onclick: () => lesson.pick(i),
    }, pair.map((set) => el('b', {}, set)))) : [];
    this.peel = layers && this.#button('', () => lesson.peel());
    this.seek = places && this.#button(places.say, () => lesson.seek());
    this.places = places?.items.map((p) => el('li', {}, p.say)) ?? [];
    this.told = places && el('p', { class: 'muted', role: 'status' });
    const { column } = now;
    this.shows = column && [step, ask?.after].some((s) => s?.column) && el('input', { type: 'checkbox', onchange: (e) => lesson.showColumn(e.target.checked) });
    this.drawn = this.shows && el('label', { class: 'check drawn' }, this.shows, el('span', {}, column.say, el('small', {}, column.note)));
    const back = this.#button('Back', () => lesson.go(index - 1));
    back.disabled = index === 0;
    this.steps = el('div', { class: 'steps' }, back, el('span', { class: 'muted' }, `${index + 1} of ${now.steps.length}`),
      last ? this.#button('Finish', () => lesson.end()) : this.#button('Next', () => lesson.go(index + 1)));
    return [
      el('div', { class: 'lesson-top' }, el('span', { class: 'muted' }, now.title), this.#button('End lesson', () => lesson.end())),
      this.title,
      el('p', {}, step.text),
      beside && el('div', { class: 'views', role: 'group', 'aria-label': 'View' }, this.views),
      this.turned,
      ask && el('div', { class: ask.choices.some((c) => c.parts) ? 'choices two' : 'choices', role: 'group', 'aria-label': step.title }, this.choices),
      layers && el('div', { class: 'choices' }, this.peel),
      places && el('ul', { class: 'places' }, this.places),
      this.told,
      places && el('div', { class: 'choices' }, this.seek),
      next && el('div', { class: 'choices' }, this.next),
      next && el('ol', { class: 'slots' }, this.slots),
      this.latest,
      pairs && el('div', { class: 'pairs' }, el('div', { class: 'muted' }, pairs.rows.map((r) => el('span', {}, r))), this.pairs),
      (this.hint || this.reveal) && el('div', { class: 'row' }, this.hint, this.reveal),
      this.hinted, this.reply,
      turn && el('div', { class: 'choices' }, this.run),
      this.then,
      flip && el('div', { class: 'row flips', role: 'group', 'aria-label': this.model.info.cycle.label }, this.flips.map((f) => f.button)),
      this.drawn,
      step.deeper && el('details', {}, el('summary', {}, 'Go deeper'), el('p', {}, step.deeper),
        [step.source ?? []].flat().map(({ title, url }) => el('p', { class: 'muted' }, 'Source: ', el('a', { href: url, target: '_blank', rel: 'noopener noreferrer' }, title)))),
      last && el('div', { class: 'choices' }, after && this.#button(`Next lesson: ${after.title}`, () => lesson.begin(after)), this.#button('Explore from here', () => this.#leave()), this.#button('Start again', () => lesson.go(0))),
      this.steps,
    ].filter(Boolean);
  }

  /** On to the list of parts, with the picture as the lesson left it. */
  #leave() {
    this.side.show('list');
    this.lesson.end({ keep: true });
    this.side.focusTab();
    if (this.side.sheet.matches) this.side.setOpen(false); // it would lie over the picture
  }

  #refreshCard() {
    const { lesson } = this;
    const { ask, turn, next, pairs, layers, places } = lesson.step;
    const say = (node, text) => {
      if (node.textContent === text) return; // or it is read out again
      node.textContent = text;
      // On a small card, bring it up from under the buttons.
      if (text && node.getBoundingClientRect().bottom > this.steps.getBoundingClientRect().top) node.scrollIntoView(false);
    };
    this.choices.forEach((button, i) => button.setAttribute('aria-pressed', lesson.chosen === i));
    say(this.hinted, lesson.hinted && !lesson.answered ? ask.hint : '');
    say(this.reply, lesson.chosen != null ? ask.choices[lesson.chosen].reply : lesson.found ? ask.found : '');
    if (this.hint) this.hint.hidden = lesson.answered || lesson.hinted;
    if (this.reveal) this.reveal.hidden = next ? lesson.complete : lesson.answered;
    if (turn) this.run.textContent = lesson.turned === lesson.legs.length || (lesson.playback.turn && !lesson.turned) ? 'Replay' : lesson.turned ? turn.again : turn.say;
    if (layers) {
      this.peel.hidden = lesson.done;
      this.peel.textContent = layers[lesson.layer]?.say;
    }
    this.places.forEach((node, i) => {
      node.classList.toggle('reached', lesson.reached.has(i));
      node.classList.toggle('latest', lesson.beside === i);
    });
    if (places) say(this.told, places.items[lesson.place]?.then ?? '');
    if (this.shows) {
      this.shows.checked = !lesson.bare;
      this.drawn.hidden = !lesson.look.column;
    }
    if (next) this.#refreshSlots(next);
    this.views.forEach((button, i) => button.setAttribute('aria-pressed', lesson.apart === Boolean(i)));
    if (this.turned) this.turned.hidden = !lesson.apart;
    this.pairs.forEach((button, i) => button.setAttribute('aria-pressed', lesson.picked === i));
    const then = lesson.turned ? [turn.then].flat()[lesson.turned - 1]
      : lesson.layer ? layers[lesson.layer - 1].then
        : (places && lesson.done ? places : next && lesson.complete ? next : pairs && lesson.picked != null ? pairs : null)?.then;
    say(this.then, then ?? '');
  }

  /** The sets seen to start so far, in order, each with how far it came after the one before. */
  #refreshSlots(next) {
    const { model, lesson } = this;
    const { begun } = lesson;
    const far = (gap) => withUnit(String(gap), model.info.cycle.unit);
    this.next.textContent = lesson.complete ? 'Start over' : next.say;
    this.slots.forEach((slot, i) => {
      const { set, gap } = begun[i] ?? {};
      slot.replaceChildren(...[set && el('b', {}, set), gap && el('small', {}, `+${far(gap)}`)].filter(Boolean));
      slot.classList.toggle('latest', Boolean(set) && lesson.out?.[0] === set);
    });
    const [before, last] = [begun.at(-2), begun.at(-1)];
    const text = !last ? '' : before ? `${model.setName(last.set)}, ${far(last.gap)} after ${model.setName(before.set)}.` : `${model.setName(last.set)} is first.`;
    if (this.latest.textContent !== text) this.latest.textContent = text;
  }

  // --------------------------------------------------------- the live values

  #fillTable() {
    const { model, lesson, table } = this;
    const { sets, compare = [] } = lesson.look;
    this.cells = [];
    const find = (id) => model.info.channels.find((c) => c.id === id);
    const named = compare.every((id) => find(id)?.shared) ? [] : sets; // no name over what belongs to no set
    const rows = compare.map((id) => {
      const channel = find(id);
      const cells = (channel?.shared ? [null] : sets).map((set) => {
        const cell = el('td', { role: 'cell', colspan: set ? null : sets.length }); // a shared value is nobody's in particular
        this.cells.push(() => (cell.textContent = channel ? reading(channel, model.read(channel, model.position, set)) : model.phase(set)));
        return cell;
      });
      const key = channel?.chart && el('i', { class: 'key', style: `background:${channel.color}` }); // the parts wear it too
      return el('tr', { role: 'row' }, el('th', { scope: 'row', role: 'rowheader' }, key, channel ? channel.label : lesson.now.phase), cells);
    });
    table.replaceChildren(...[
      rows.length && el('table', { role: 'table' }, el('thead', { role: 'rowgroup' }, el('tr', { role: 'row' }, el('td', { role: 'cell' }), named.map((set) => el('th', { scope: 'col', role: 'columnheader' }, model.setName(set))))), el('tbody', { role: 'rowgroup' }, rows)),
      lesson.withheld && el('p', { class: 'muted' }, lesson.step.ask.hidden),
      lesson.step.next && !lesson.complete && el('p', { class: 'muted' }, lesson.step.next.hidden),
    ].filter(Boolean));
  }

  /** Refresh what follows the model's position and the camera. */
  move() {
    const { lesson } = this;
    this.restore.hidden = !lesson.astray;
    if (!lesson.running) return;
    for (const fill of this.cells ?? []) fill();
    for (const { at, button } of this.flips ?? []) button.setAttribute('aria-pressed', this.model.position === at);
  }
}
