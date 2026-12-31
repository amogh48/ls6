// Runs one lesson at a time over the model: which step it is on, what the user has found out, and
// what the picture shows for it. Knows nothing about the page, or about what the lesson teaches.
//
// A step describes its whole scene, so any step can be shown at any time and in any order.
// The user's own view is captured before the first scene and put back at the end.

const STILL = matchMedia('(prefers-reduced-motion: reduce)');
const PAUSE = 0.6; // seconds to take in a scene before it moves by itself
const NEARLY = 1e-6; // how close to a start counts as there, against rounding

export class Lesson {
  /**
   * `arrange(on)` lays the page out for a lesson, or puts it back. `redrawn` runs after the picture
   * was replaced as a whole. `changed` runs after a new step, or a change within one.
   */
  constructor({ model, stage, playback }, { arrange, redrawn, changed }) {
    Object.assign(this, { model, stage, playback, arrange, redrawn, changed });
    this.now = null; // the lesson under way
    this.index = 0;
    this.paused = false;
    this.saved = null; // the user's own view
    this.#forget();
  }

  /** What the user has done in this step so far. */
  #forget() {
    Object.assign(this, { chosen: null, found: false, hinted: false, turned: false });
    this.begun = []; // the sets seen to start, as { set, gap }
    this.picked = null; // which pair is picked out
    this.apart = Boolean(this.step?.apart); // whether the sets are shown side by side
    this.#name(null);
  }

  /** Pick out some sets, with a name on each, or null for none. */
  #name(sets) {
    this.out = sets;
    this.names = sets?.map((set) => ({ part: this.step.names, set }));
  }

  get step() {
    return this.now?.steps[this.index];
  }

  get running() {
    return Boolean(this.now) && !this.paused;
  }

  get answered() {
    return this.chosen != null || this.found;
  }

  /** True while the step has a question whose answer must not show yet. */
  get withheld() {
    return this.step?.ask?.settles != null && !this.answered;
  }

  /** The step's scene as it is now. An answer can change what is lit, framed and compared. */
  get look() {
    const { step } = this;
    if (step.names) return { ...step, labels: this.names };
    return this.answered ? { ...step, ...step.ask.after } : step;
  }

  /** Where the step stands still: its own start, or the last set that was seen to start. */
  get at() {
    const last = this.begun.at(-1);
    return last ? this.model.sets.find((s) => s.id === last.set).shift : this.step.at;
  }

  /** Whether every set has been seen to start. */
  get complete() {
    return this.begun.length === this.model.sets.length;
  }

  /** The chart to show, once it gives nothing away. */
  get chart() {
    return this.step.next && !this.complete ? null : this.step.chart ?? null;
  }

  /** The sets in the order they start, folded in two, so each pair is half the order apart. */
  get pairs() {
    const { order } = this.model;
    return order.slice(0, order.length / 2).map((set, i) => [set, order[i + order.length / 2]]);
  }

  // ------------------------------------------------------- moving through it

  begin(lesson) {
    const { model, stage, playback } = this;
    this.saved ??= { model: model.capture(), stage: stage.capture(), playback: playback.capture() };
    this.now = lesson;
    this.paused = false;
    this.go(0);
  }

  go(index) {
    const ahead = index > this.index;
    this.index = index;
    this.#forget();
    this.show();
    if (this.step.turn?.auto && ahead && !STILL.matches) this.run(PAUSE);
  }

  /** Build the step's scene from nothing, whatever was on screen before. */
  show() {
    const { model, stage, playback, look } = this;
    this.turned = false;
    stage.dissolve(() => {
      this.arrange(true);
      playback.stop();
      model.restore(this.#picture(look));
      this.last = model.position; // being put here is not turning here
      this.redrawn();
      stage.resize();
      this.#aim();
    });
    this.changed();
  }

  #picture({ sets, parts, lit = null, marks = null, outer = 'solid' }) {
    const { model, out } = this;
    const shown = new Set(parts);
    return {
      shownSets: sets.length < model.sets.length ? sets : null, focus: (out ?? sets)[0],
      hidden: new Set(model.parts.map((p) => p.id).filter((id) => !shown.has(id))), only: null, selected: null,
      byConfidence: false, style: outer, opened: false, lit, litSets: out, marks, quiet: this.withheld, position: this.at, exploded: 0,
    };
  }

  /** Point the camera the way the step says, at one picture or at a pane for each set. */
  #aim() {
    const { stage, look, apart } = this;
    const other = stage.split(apart ? look.sets : null);
    stage.view(apart ? look.beside : look.view, other ? { fly: false } : {}); // there is no way to fly from one to the other
  }

  /** Show the sets side by side, or together in their own places. */
  setApart(apart) {
    if (apart === this.apart) return;
    this.apart = apart;
    this.stage.dissolve(() => this.#aim());
    this.changed();
  }

  /** Give every control back and leave the picture as it is. `resume` returns to the same step. */
  pause() {
    if (!this.running) return;
    this.paused = true;
    this.#release(this.step);
    this.changed();
  }

  resume() {
    if (!this.paused) return;
    this.paused = false;
    this.show();
  }

  /** Put the user's own view back, or `keep` what the lesson shows. */
  end({ keep = false } = {}) {
    if (!this.now) return;
    const { model, stage, playback, saved, running, step } = this;
    this.now = this.saved = null;
    this.paused = false;
    if (keep) {
      if (running) this.#release(step);
    } else {
      stage.dissolve(() => {
        this.arrange(false);
        model.restore(saved.model);
        stage.restore(saved.stage);
        playback.restore(saved.playback);
        this.redrawn();
      });
    }
    this.changed();
  }

  #release({ view }) {
    const { model, stage, playback } = this;
    const release = () => {
      playback.stop();
      this.arrange(false);
      model.lit = model.litSets = model.marks = null;
      model.quiet = false;
      model.setPosition(model.position); // glows may show again
      model.refresh();
      this.redrawn();
      stage.resize();
    };
    if (stage.panes) {
      stage.dissolve(() => {
        stage.split(null);
        release();
        stage.view(view, { fly: false });
      });
    } else release();
    stage.release();
  }

  // ------------------------------------------------------------ within a step

  choose(index) {
    this.#settle(() => (this.chosen = index));
  }

  /** Give the answer away. */
  reveal() {
    this.choose(this.step.ask.choices.findIndex((c) => c.right));
  }

  hint() {
    this.hinted = true;
    this.changed();
  }

  #settle(answer) {
    const { model, stage } = this;
    const first = !this.answered;
    answer();
    if (first) {
      model.lit = this.look.lit ?? null;
      model.quiet = false;
      model.setPosition(model.position);
      model.refresh();
      if (this.step.ask.after?.view && !stage.astray) stage.view(this.look.view);
      stage.draw();
    }
    this.changed();
  }

  /** Turn through the step's motion, from its start. */
  run(wait = 0) {
    const { at, turn } = this.step;
    this.playback.scrub(at);
    this.turned = false;
    this.playback.turnBy(turn.by, turn.seconds, { wait });
    this.changed();
  }

  /** On to the next set to start. Asked again on the way there, it gets there at once and sets off for the one after. */
  advance() {
    const { model, playback, step } = this;
    if (playback.turn && !playback.playing) return playback.play(true); // it was paused on the way
    if (playback.turn) playback.finish();
    if (this.complete) return;
    const { distance } = model.nextStart(this.at);
    if (model.wrap(model.position - this.at) >= distance) playback.scrub(this.at); // back from wherever the user went
    playback.turnTo(model.wrap(this.at + distance), step.next.seconds);
    this.changed();
  }

  /** Count the sets that started since the position was `last`, as long as they come in order and going forward. */
  #count(last) {
    const { model } = this;
    const moved = model.wrap(model.position - last);
    if (moved > model.period / 2) return; // that was backward
    let gone = model.wrap(last - this.at + NEARLY) - NEARLY;
    const found = this.begun.length;
    while (!this.complete) {
      const { set, distance } = model.nextStart(this.at);
      if (gone >= distance || gone + moved < distance - NEARLY) break;
      gone -= distance;
      this.begun.push({ set, gap: this.begun.length ? distance : null });
    }
    if (this.begun.length > found) this.pickOut([this.begun.at(-1).set]);
  }

  /** Every start at once, for someone who would rather not wait. */
  revealAll() {
    const { model, playback } = this;
    playback.stop();
    while (!this.complete) {
      const { set, distance } = model.nextStart(this.at);
      this.begun.push({ set, gap: this.begun.length ? distance : null });
    }
    this.pickOut(null);
  }

  /** Pick out one of the pairs, or none if it was picked already. */
  pick(index) {
    this.picked = this.picked === index ? null : index;
    this.pickOut(this.pairs[this.picked] ?? null);
  }

  pickOut(sets) {
    const { model } = this;
    this.#name(sets);
    model.litSets = sets;
    if (sets) [model.focus] = sets;
    model.refresh();
    this.changed();
  }

  /** Called after every change of position, whoever made it. */
  moved() {
    if (!this.running) return;
    const { position, period } = this.model;
    const { at, ask, turn } = this.step;
    const [last, settles] = [this.last, ask?.settles];
    this.last = position;
    if (position === last) return;
    if (this.step.next) this.#count(last);
    // Someone who turns past the answer has found it for themselves.
    if (this.withheld && last < settles && position >= settles) this.#settle(() => (this.found = true));
    if (turn && !this.turned && !this.playback.turn && position === (at + turn.by) % period) {
      this.turned = true;
      this.changed();
    }
  }

  /** Whether the user has left the step's own scene, so there is something to go back to. */
  get astray() {
    const { model, stage, playback, step } = this;
    if (!this.running || playback.playing) return false;
    const { hidden, only, style } = this.#picture(step);
    const rests = [step.at, ...(step.flip ?? []), ...(step.turn ? [(step.at + step.turn.by) % model.period] : [])];
    const placed = playback.turn || step.next || step.pairs || rests.includes(model.position); // those two run anywhere
    return stage.astray || model.only !== only || model.style !== style || !placed
      || hidden.size !== model.hidden.size || [...hidden].some((id) => !model.hidden.has(id));
  }
}
