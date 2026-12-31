// The page side of lessons: the list to pick from, the card for one step, and its live values.
import { el, reading, withUnit } from './dom.js';

export class Learn {
  #lessons = null;
  #shown = null; // the step the card was built for

  constructor({ model, lesson, side, page, table, restore }) {
    Object.assign(this, { model, lesson, side, page, table, restore });
    side.sheet.addEventListener('change', () => {
      if (side.sheet.matches) lesson.pause(); // no room beside the picture any more
      this.update();
    });
    restore.addEventListener('click', () => {
      lesson.show();
      this.title.focus({ preventScroll: true });
    });
  }

  /** Fetch the lessons the first time they are asked for. */
  async open() {
    if (this.lesson.paused && !this.side.sheet.matches) this.lesson.resume();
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

  /** Match the page to the lesson. Rebuilds only when the step is a new one. */
  update() {
    const { lesson, page } = this;
    if (!this.#lessons) return;
    if (!lesson.running) {
      const inside = page.contains(document.activeElement);
      this.#shown = null;
      page.replaceChildren(...this.#list());
      if (inside) page.querySelector('button')?.focus(); // the one that was pressed is gone
    } else if (this.#shown !== lesson.step) {
      this.#shown = lesson.step;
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
    const narrow = this.side.sheet.matches;
    const inside = (l) => [el('b', {}, l.title), el('span', { class: 'muted' }, l.about)];
    return [
      el('p', { class: 'muted' }, narrow ? 'Lessons need a wider screen for now, such as a computer.' : 'Short experiments with the model itself. Your own view comes back when you finish.'),
      el('ul', { class: 'lessons' }, this.#lessons.map((l) => el('li', {}, narrow ? el('div', {}, inside(l)) : el('button', { type: 'button', onclick: () => this.lesson.begin(l) }, inside(l))))),
    ];
  }

  // --------------------------------------------------------------- the card

  #button(text, onclick) {
    return el('button', { type: 'button', onclick }, text);
  }

  #card() {
    const { lesson } = this;
    const { now, step, index } = lesson;
    const { ask, turn, flip } = step;
    const last = index === now.steps.length - 1;
    this.title = el('h2', { tabindex: -1 }, step.title);
    this.choices = ask?.choices.map((c, i) => this.#button(c.say, () => lesson.choose(i))) ?? [];
    [this.reply, this.hinted, this.then] = ['reply', 'hint', 'then'].map((name) => el('p', { class: name, role: 'status' }));
    this.hint = ask?.hint && this.#button('Hint', () => lesson.hint());
    this.reveal = ask?.settles != null && this.#button('Show me', () => lesson.reveal());
    this.run = turn && this.#button(turn.say, () => lesson.run());
    this.flips = (flip ?? []).map((at) => ({ at, button: this.#button(withUnit(String(at), this.model.info.cycle.unit), () => lesson.playback.scrub(at)) }));
    const back = this.#button('Back', () => lesson.go(index - 1));
    back.disabled = index === 0;
    return [
      el('div', { class: 'lesson-top' }, el('span', { class: 'muted' }, now.title), this.#button('End lesson', () => lesson.end())),
      this.title,
      el('p', {}, step.text),
      ask && el('div', { class: 'choices', role: 'group', 'aria-label': step.title }, this.choices),
      ask && el('div', { class: 'row' }, this.hint, this.reveal),
      this.hinted, this.reply,
      turn && el('div', { class: 'choices' }, this.run),
      this.then,
      flip && el('div', { class: 'row flips', role: 'group', 'aria-label': this.model.info.cycle.label }, this.flips.map((f) => f.button)),
      step.deeper && el('details', {}, el('summary', {}, 'Go deeper'), el('p', {}, step.deeper)),
      last && el('div', { class: 'choices' }, this.#button('Explore from here', () => this.#leave()), this.#button('Start again', () => lesson.go(0))),
      el('div', { class: 'steps' }, back, el('span', { class: 'muted' }, `${index + 1} of ${now.steps.length}`),
        last ? this.#button('Finish', () => lesson.end()) : this.#button('Next', () => lesson.go(index + 1))),
    ].filter(Boolean);
  }

  /** On to the list of parts, with the picture as the lesson left it. */
  #leave() {
    this.side.show('list');
    this.lesson.end({ keep: true });
    this.side.focusTab();
  }

  #refreshCard() {
    const { lesson } = this;
    const { ask, turn } = lesson.step;
    const say = (node, text) => {
      if (node.textContent !== text) node.textContent = text; // or it is read out again
    };
    this.choices.forEach((button, i) => button.setAttribute('aria-pressed', lesson.chosen === i));
    say(this.hinted, lesson.hinted && !lesson.answered ? ask.hint : '');
    say(this.reply, lesson.chosen != null ? ask.choices[lesson.chosen].reply : lesson.found ? ask.found : '');
    if (this.hint) this.hint.hidden = lesson.answered || lesson.hinted;
    if (this.reveal) this.reveal.hidden = lesson.answered;
    if (turn) this.run.textContent = lesson.turned || lesson.playback.turn ? 'Replay' : turn.say;
    say(this.then, lesson.turned ? turn.then ?? '' : '');
  }

  // --------------------------------------------------------- the live values

  #fillTable() {
    const { model, lesson, table } = this;
    const { sets, compare = [] } = lesson.look;
    this.cells = [];
    const rows = compare.map((id) => {
      const channel = model.info.channels.find((c) => c.id === id);
      const cells = sets.map((set) => {
        const cell = el('td');
        this.cells.push(() => (cell.textContent = channel ? reading(channel, model.read(channel, model.position, set)) : model.phase(set)));
        return cell;
      });
      return el('tr', {}, el('th', { scope: 'row' }, channel ? channel.label : lesson.now.phase), cells);
    });
    table.replaceChildren(...[
      rows.length && el('table', {}, el('thead', {}, el('tr', {}, el('td'), sets.map((set) => el('th', { scope: 'col' }, model.setName(set))))), el('tbody', {}, rows)),
      lesson.withheld && el('p', { class: 'muted' }, lesson.step.ask.hidden),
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
