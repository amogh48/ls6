// Runs one lesson at a time over the model: which step it is on, what the user has found out, and
// what the picture shows for it. Knows nothing about the page, or about what the lesson teaches.
//
// A step describes its whole scene, so any step can be shown at any time and in any order.
// The user's own view is captured before the first scene and put back at the end.

const STILL = matchMedia('(prefers-reduced-motion: reduce)');
const PAUSE = 0.6; // seconds to take in a scene before it moves by itself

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
    return this.answered ? { ...this.step, ...this.step.ask.after } : this.step;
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
      stage.view(look.view);
    });
    this.changed();
  }

  #picture({ at, sets, parts, lit = null, outer = 'solid' }) {
    const shown = new Set(parts);
    return {
      shownSets: sets, focus: sets[0], hidden: new Set(this.model.parts.map((p) => p.id).filter((id) => !shown.has(id))),
      only: null, selected: null, byConfidence: false, style: outer, opened: false, lit, quiet: this.withheld, position: at, exploded: 0,
    };
  }

  /** Give every control back and leave the picture as it is. `resume` returns to the same step. */
  pause() {
    if (!this.running) return;
    this.paused = true;
    this.#release();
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
    const { model, stage, playback, saved } = this;
    const running = this.running;
    this.now = this.saved = null;
    this.paused = false;
    if (keep) {
      if (running) this.#release();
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

  #release() {
    const { model, stage, playback } = this;
    playback.stop();
    this.arrange(false);
    model.lit = null;
    model.quiet = false;
    model.setPosition(model.position); // glows may show again
    model.refresh();
    this.redrawn();
    stage.resize();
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

  /** Called after every change of position, whoever made it. */
  moved() {
    if (!this.running) return;
    const { position, period } = this.model;
    const { at, ask, turn } = this.step;
    const [last, settles] = [this.last, ask?.settles];
    this.last = position;
    if (position === last) return;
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
    return stage.astray || model.only !== only || model.style !== style || !(playback.turn || rests.includes(model.position))
      || hidden.size !== model.hidden.size || [...hidden].some((id) => !model.hidden.has(id));
  }
}
