// Runs one lesson at a time over the model: which step it is on, what the user has found out, and
// what the picture shows for it. Knows nothing about the page, or about what the lesson teaches.
//
// A step describes its whole scene, so any step can be shown at any time and in any order.
// The user's own view is captured before the first scene and put back at the end.

const STILL = matchMedia('(prefers-reduced-motion: reduce)');
const PAUSE = 0.6; // seconds to take in a scene before it moves by itself
const NEARLY = 1e-6; // how close to a start counts as there, against rounding
const SWEEP = 1 / 16; // share of the cycle someone can drag past in one go and still count as passing through
const BESIDE = 1 / 180; // share of the cycle around a place that counts as being at it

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
    Object.assign(this, { chosen: null, found: false, hinted: false });
    this.turned = 0; // how many of the step's turns are done
    this.layer = 0; // how many layers of the scene have been taken off
    this.reached = new Set(); // which of the step's places have been found
    this.place = null; // the last of them the user was at
    this.beside = null; // the one they are at now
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
    return this.step?.ask?.hidden != null && !this.answered;
  }

  /** The step's scene as it is now. Each layer taken off changes it, and so can an answer. */
  get look() {
    const { step, layer, answered, bare } = this;
    const look = Object.assign({}, step, ...(step.layers ?? []).slice(0, layer), answered && step.ask.after);
    if (step.names) look.labels = this.names;
    if (look.column && !bare) {
      const { label, colors } = this.now.column;
      look.labels = [...(look.labels ?? []), ...(colors ? label.map((say, half) => ({ say, half, color: colors[half] })) : [{ say: label }])];
    }
    return look;
  }

  /** Whether everything a step has the user do is done. Turns, places and layers each count. */
  get done() {
    const { turn, places, layers } = this.step;
    return Boolean(turn || places || layers) && (!turn || this.turned === this.legs.length) && (!places || this.reached.size === places.items.length) && (!layers || this.layer === layers.length);
  }

  /** Where each press of the turn button ends. */
  get legs() {
    const { turn, at } = this.step;
    return turn ? Array.from({ length: turn.times ?? 1 }, (_, i) => this.model.wrap(at + turn.by * (i + 1))) : [];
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

  /** Whether any step has values or a chart. Without one, no room is kept for them. */
  get measured() {
    return this.now.steps.some(({ compare, chart, next, ask }) => compare || chart || next || ask?.hidden != null);
  }

  /** The sets in the order they start, folded in two, so each pair is half the order apart. */
  get pairs() {
    const { order } = this.model;
    return order.slice(0, order.length / 2).map((set, i) => [set, order[i + order.length / 2]]);
  }

  // ------------------------------------------------------- moving through it

  begin(lesson, index = 0) {
    const { model, stage, playback } = this;
    this.saved ??= { model: model.capture(), stage: stage.capture(), playback: playback.capture() };
    this.now = lesson;
    this.paused = false;
    this.bare = false; // true leaves the illustration out
    this.index = index;
    this.go(index);
  }

  go(index) {
    const ahead = index > this.index;
    this.index = index;
    this.#forget();
    this.show();
    if (this.step.turn?.auto && ahead && !STILL.matches) this.run(PAUSE);
  }

  /** Build the step's scene from nothing, whatever was on screen before. `moving` leaves the position and any motion alone. */
  show({ moving = false } = {}) {
    const { model, stage, playback, look } = this;
    const { position } = model;
    if (!moving) this.turned = 0;
    stage.dissolve(() => {
      this.arrange(true);
      if (!moving) playback.stop();
      model.restore({ ...this.#picture(look), ...(moving && { position }) });
      this.last = model.position; // being put here is not turning here
      this.redrawn();
      stage.resize();
      this.#aim();
    });
    this.changed();
  }

  #picture({ sets, parts, lit = null, marks = null, outer = 'solid', column = false, slice = null }) {
    const { model, out } = this;
    const shown = new Set(parts ?? model.parts.map((p) => p.id));
    return {
      shownSets: sets.length < model.sets.length ? sets : null, focus: (out ?? sets)[0],
      hidden: new Set(model.parts.map((p) => p.id).filter((id) => !shown.has(id))), only: null, selected: null,
      byConfidence: false, style: outer, opened: false, lit, litSets: out, marks, column: column && !this.bare ? { ...this.now.column, set: sets[0] } : null, slice: slice && { ...slice, set: sets[0] }, quiet: this.withheld, position: this.at, exploded: 0,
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
    this.#release(this.look);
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
    const { model, stage, playback, saved, running, look } = this;
    this.now = this.saved = null;
    this.paused = false;
    if (keep) {
      if (running) this.#release(look);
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
      model.lit = model.litSets = model.marks = model.column = model.slice = null;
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
      const { lit, column, hidden } = this.#picture(this.look);
      Object.assign(model, { lit, column, quiet: false });
      if (this.step.ask.after?.parts) model.hidden = hidden;
      model.setPosition(model.position);
      model.refresh();
    }
    this.changed(); // before the view, which keeps clear of any names the answer brings
    if (first && this.step.ask.after?.view && !stage.astray) stage.view(this.look.view);
    stage.draw();
  }

  /**
   * Take a tap on the picture as the answer, if the question is about parts. `find` says which of the
   * parts in question it was on. Returns whether it was one.
   */
  tap(find) {
    if (!this.running || this.answered || this.model.selected) return false;
    const choices = this.step.ask?.choices.map((c) => c.parts ?? []) ?? [];
    if (!choices.flat().length) return false;
    const id = find(choices.flat());
    const index = choices.findIndex((ids) => ids.includes(id));
    if (index >= 0) this.choose(index);
    return index >= 0;
  }

  /** Turn through the step's motion, from its start. With several turns to it, each asks for the next. */
  run(wait = 0) {
    const { legs, turned } = this;
    const { at, turn } = this.step;
    const leg = turned < legs.length ? turned : 0;
    this.playback.scrub(leg ? legs[leg - 1] : at);
    this.turned = leg;
    this.playback.turnBy(turn.by, turn.seconds, { wait });
    this.changed();
  }

  /** Take the next layer off the scene. The model carries on with whatever it was doing. */
  peel() {
    this.layer += 1;
    this.show({ moving: true });
  }

  /** Draw the illustration, or leave it out. */
  showColumn(on) {
    this.bare = !on;
    this.model.column = this.#picture(this.look).column;
    this.model.refresh();
    this.changed();
  }

  /** On to the next place there is, wherever the user is now. */
  seek() {
    const { model, playback, step } = this;
    if (playback.turn && !playback.playing) return playback.play(true); // it was paused on the way
    if (playback.turn) playback.finish();
    const far = (at) => model.wrap(at - model.position) || model.period;
    const next = step.places.items.flatMap((p) => p.at).reduce((a, b) => (far(b) < far(a) ? b : a));
    playback.turnTo(next, (step.places.seconds * far(next)) / model.period);
    this.changed();
  }

  /** Note which places the user came to or went past since the position was `last`. */
  #find(last) {
    const { model, step } = this;
    const { position, period } = model;
    const ahead = model.wrap(position - last);
    const moved = ahead > period / 2 ? ahead - period : ahead;
    const { items } = step.places;
    const near = (at, most) => Math.min(model.wrap(at - position), model.wrap(position - at)) <= most;
    const passed = (at) => {
      const gone = model.wrap(moved > 0 ? at - last : last - at);
      return Math.abs(moved) <= period * SWEEP && gone > 0 && gone <= Math.abs(moved);
    };
    const index = items.findIndex((p) => p.at.some((at) => near(at, NEARLY) || passed(at)));
    const beside = items.findIndex((p) => p.at.some((at) => near(at, period * BESIDE)));
    const before = [this.place, this.beside, this.reached.size].join();
    if (index >= 0) {
      this.reached.add(index);
      this.place = index;
    }
    this.beside = beside < 0 ? null : beside;
    if (step.names) this.names = beside < 0 ? undefined : [{ part: step.names, set: step.sets[0], say: items[beside].say, whole: true }];
    if (before !== [this.place, this.beside, this.reached.size].join()) this.changed();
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
    const { position } = this.model;
    const { ask, places, next } = this.step;
    const [last, settles] = [this.last, ask?.settles];
    this.last = position;
    if (position === last) return;
    if (next) this.#count(last);
    if (places) this.#find(last);
    if (!this.playback.turn && position === this.legs[this.turned]) {
      this.turned += 1;
      this.changed();
    }
    // Someone who turns past the answer, or does all there is to do, has found it for themselves.
    if (this.withheld && (settles != null ? last < settles && position >= settles : this.done)) this.#settle(() => (this.found = true));
  }

  /** Whether the user has left the step's own scene, so there is something to go back to. */
  get astray() {
    const { model, stage, playback, step } = this;
    if (!this.running || playback.playing) return false;
    const { hidden, only, style } = this.#picture(this.look);
    const rests = [step.at, ...(step.flip ?? []), ...this.legs];
    const placed = playback.turn || step.next || step.pairs || step.places || step.layers || rests.includes(model.position); // those four run anywhere
    return stage.astray || model.only !== only || model.style !== style || !placed
      || hidden.size !== model.hidden.size || [...hidden].some((id) => !model.hidden.has(id));
  }
}
