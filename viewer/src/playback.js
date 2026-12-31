// Moves the model through its cycle: free play, jumps, and guided turns that stop where they are told.
// Runs inside the stage's own drawing loop, one `step` per frame.

const CYCLE_SECONDS = 8; // one cycle at normal speed
const CLOSE = 1e-6; // seconds from the end of a turn that count as the end, or rounding could make a frame of its own of them
const RAMP = 0.15; // share of a guided turn spent getting going, and the same slowing down

/** Distance covered at a share of the time: gentle at both ends, steady in between. */
function eased(share) {
  const top = 1 / (1 - RAMP);
  if (share < RAMP) return (top * share * share) / (2 * RAMP);
  if (share > 1 - RAMP) return 1 - (top * (1 - share) ** 2) / (2 * RAMP);
  return top * (share - RAMP / 2);
}

export class Playback {
  #last = 0;

  /** `moved` runs after every change of position, `changed` when motion starts or stops. */
  constructor(model, { moved, changed }) {
    Object.assign(this, { model, moved, changed });
    this.speed = 1;
    this.playing = false;
    this.turn = null; // a guided turn, kept while paused so it can carry on
  }

  /** How far the model moves each second at a given speed. */
  rate(speed = this.speed) {
    return (speed * this.model.period) / CYCLE_SECONDS;
  }

  set(position) {
    this.model.setPosition(position);
    this.moved();
  }

  play(on) {
    this.playing = on;
    this.#last = performance.now();
    this.changed();
  }

  /** End whatever was moving, right where it is. */
  stop() {
    this.turn = null;
    this.play(false);
  }

  /** Go somewhere by hand. */
  scrub(position) {
    this.stop();
    this.set(position);
  }

  /** Move forward by a distance, through every position on the way, then stop exactly there. */
  turnBy(distance, seconds, { wait = 0 } = {}) {
    const { model } = this;
    this.turn = { from: model.position, distance, seconds, spent: -wait, to: model.wrap(model.position + distance) };
    this.play(true);
  }

  /** Move forward to a position. */
  turnTo(position, seconds) {
    const { model } = this;
    this.turnBy(model.wrap(position - model.position) || model.period, seconds);
    this.turn.to = position; // not a rounding error away from it
  }

  /** Go straight to where the turn under way ends. */
  finish() {
    this.scrub(this.turn.to);
  }

  /** Move on by one frame. Returns whether there is more to come. */
  step(now) {
    if (!this.playing) return false;
    const seconds = Math.min(Math.max(now - this.#last, 0) / 1000, 0.1);
    this.#last = now;
    const { turn } = this;
    if (!turn) {
      this.set((this.model.position + seconds * this.rate()) % this.model.period);
      return true;
    }
    turn.spent += seconds;
    const done = turn.spent >= turn.seconds - CLOSE;
    if (done) this.stop();
    // Wrapped, so a turn to the end of the cycle lands on its start.
    this.set(done ? turn.to : this.model.wrap(turn.from + turn.distance * eased(Math.max(turn.spent, 0) / turn.seconds)));
    return this.playing;
  }

  capture() {
    return { playing: this.playing && !this.turn, speed: this.speed };
  }

  restore({ playing, speed }) {
    this.turn = null;
    this.speed = speed;
    this.play(playing);
  }
}
