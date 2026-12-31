import { buildCharts } from './chart.js';
import { el, reading, withUnit } from './dom.js';
import { Labels } from './labels.js';
import { Learn } from './learn.js';
import { Lesson } from './lesson.js';
import { loadModel } from './model.js';
import { Playback } from './playback.js';
import { Side } from './side.js';
import { Stage } from './stage.js';
import './style.css';

const $ = (id) => document.getElementById(id);
const SPEEDS = [0.25, 0.5, 1, 2, 4];

function say(text) {
  $('message').textContent = text;
  $('message').hidden = !text;
}

async function start() {
  let stage;
  try {
    stage = new Stage($('view'));
  } catch {
    return say('This browser could not start 3D graphics (WebGL 2).');
  }
  let model;
  try {
    model = await loadModel(`${import.meta.env.BASE_URL}models/`);
  } catch (error) {
    console.error(error);
    return say('The model could not be loaded. Check your connection and reload.');
  }

  const { assembly, cycle, channels, sets } = model.info;
  document.title = [assembly.title, assembly.subtitle].filter(Boolean).join(' · ');
  $('title').textContent = assembly.title;
  $('subtitle').textContent = assembly.subtitle ?? '';
  $('note').textContent = assembly.note ?? '';
  $('cycle-label').textContent = cycle.label;
  $('cycle').max = model.period;
  const playback = new Playback(model, { moved, changed: playChanged });
  for (const s of SPEEDS) $('speed').append(el('option', { value: s, selected: s === playback.speed }, `${withUnit(String(playback.rate(s)), cycle.unit)}/s`));
  const updates = []; // each refreshes one live value
  if (model.sets.length) {
    // Names the set that the readouts below describe, and what it is doing.
    const [name, value] = [el('dt', { id: 'focus' }), el('dd')];
    $('readouts').append(el('div', {}, name, value));
    updates.push(() => {
      name.textContent = model.setName(model.focus);
      value.textContent = model.phase() || '–';
    });
  }
  for (const channel of channels) {
    const value = el('dd');
    const key = channel.chart && el('i', { class: 'key', style: `background:${channel.color}` });
    $('readouts').append(el('div', {}, el('dt', {}, key, channel.label), value));
    updates.push(() => (value.textContent = reading(channel, model.read(channel))));
  }

  stage.beforeDraw = (now) => playback.step(now);
  stage.onLost = (lost) => say(lost ? 'The 3D view was interrupted. Reload if it does not come back.' : '');

  function moved() {
    $('cycle').value = model.position;
    const shown = withUnit(String(Math.round(model.position)), cycle.unit);
    $('cycle-value').textContent = [shown, model.sets.length ? '' : model.phase()].filter(Boolean).join(' · ');
    for (const update of updates) update();
    charts.move();
    lesson?.moved();
    stage.draw();
  }
  function playChanged() {
    $('play').textContent = playback.playing ? 'Pause' : 'Play';
    $('speed').value = playback.speed;
    $('speed').disabled = Boolean(playback.turn); // a guided turn has its own pace
    stage.draw();
  }
  const scrub = (value) => playback.scrub(value);
  const showExplode = () => {
    const percent = Math.round(model.exploded * 100);
    $('explode').value = percent;
    $('explode-value').textContent = `${percent}%`;
  };

  /** How the outer parts are drawn. Returns a function that marks the current choice. */
  function buildOuterButtons() {
    if (!model.parts.some((p) => p.outer)) return () => {};
    const { label, choices } = model.info.outer;
    $('outer').hidden = false;
    $('outer').setAttribute('aria-label', label);
    const buttons = Object.entries(choices).map(([how, name]) => ({ how, button: el('button', { type: 'button', onclick: () => side.setOuter(how) }, name) }));
    $('outer').append(...buttons.map((b) => b.button));
    return () => buttons.forEach(({ how, button }) => button.setAttribute('aria-pressed', model.outer === how));
  }

  /** All, then one button per set. Returns a function that marks the current one. */
  function buildSetButtons() {
    if (model.sets.length < 2) return () => {};
    $('sets').hidden = false;
    $('sets-label').textContent = sets.label;
    const buttons = [null, ...model.sets.map((s) => s.id)].map((id) => {
      const button = el('button', {
        type: 'button', 'aria-label': id && model.setName(id),
        onclick: () => {
          side.showSet(id);
          stage.fit({ scope: 'set' });
        },
      }, id ?? 'All');
      return { id, button };
    });
    $('set-buttons').append(...buttons.map((b) => b.button));
    return () => {
      for (const { id, button } of buttons) {
        button.setAttribute('aria-pressed', id ? Boolean(model.shownSets?.includes(id)) : !model.shownSets);
        button.classList.toggle('focus', !model.shownSet && model.focus === id);
      }
    };
  }

  $('panel').hidden = false;
  $('fit').hidden = false;
  const charts = buildCharts($('charts'), model, scrub);
  const setButtons = buildSetButtons();
  const outerButtons = buildOuterButtons();
  let described = model.focus;
  const pictureChanged = () => {
    setButtons();
    outerButtons();
    if (described !== model.focus) {
      described = model.focus;
      for (const update of updates) update();
      charts.refocus();
    }
    stage.draw();
  };
  const side = new Side(model, pictureChanged);
  let lesson = null;
  let labels = null;
  if (model.loadLessons) addLessons();
  setButtons();
  outerButtons();

  /** Lessons run over the same picture. They can always be paused, and put back what they changed. */
  function addLessons() {
    labels = new Labels($('labels'), stage, model);
    const showLabels = () => labels.show(lesson.running ? lesson.look.labels : undefined);
    lesson = new Lesson({ model, stage, playback }, {
      arrange: (on) => document.documentElement.classList.toggle('lesson', on),
      redrawn: () => {
        showLabels(); // first, since the view keeps clear of them
        side.sync();
        showExplode();
        moved();
        pictureChanged();
      },
      changed: () => {
        showLabels();
        $('paused').hidden = !lesson.paused;
        learn.update();
        stage.draw();
      },
    });
    const learn = new Learn({ model, lesson, side, page: $('side-learn'), table: $('data'), restore: $('restore') });
    const { backName } = side;
    side.backName = () => (lesson.running ? '‹ Back to lesson' : backName());
    side.addPage((page) => (page === 'learn' ? learn.open() : lesson.pause()));
    $('resume').addEventListener('click', () => {
      side.show('learn');
      learn.open();
    });
    $('end').addEventListener('click', () => {
      lesson.end();
      side.focusTab();
    });
    stage.afterDraw = () => {
      labels.place();
      learn.move();
    };
  }
  // Keeps the parts clear of the title, and of the buttons where they float over the view.
  stage.covered = () => {
    const [view, title, bar, outer] = ['view', 'title', 'sets', 'outer'].map((id) => $(id).getBoundingClientRect());
    const top = outer.width > view.width / 3 ? outer.bottom : title.bottom; // on a wide screen it only takes a corner
    return { top: top - view.top + 8, bottom: bar.height && bar.left < view.right ? Math.max(0, view.bottom - bar.top) : 0, sides: labels?.margin ?? 0 };
  };
  playback.set(0); // fills the panel first, so the view is framed at its final size
  stage.show(model);
  stage.onTap((target) => {
    side.select(target);
    if (!target) side.setOpen(false);
  });

  $('cycle').addEventListener('input', (e) => scrub(Number(e.target.value)));
  $('explode').addEventListener('input', (e) => {
    stage.follow(() => model.setExplode(Number(e.target.value) / 100));
    showExplode();
  });
  $('speed').addEventListener('change', (e) => (playback.speed = Number(e.target.value)));
  $('play').addEventListener('click', () => playback.play(!playback.playing));
  $('fit').addEventListener('click', () => stage.fit());
  addEventListener('keydown', (e) => {
    if (e.key !== ' ' || e.target.closest('button, input, select, a, summary')) return;
    e.preventDefault();
    playback.play(!playback.playing);
  });

  showExplode();
  say('');
  // For automated tests: the live scene.
  window.explorer = { model, stage, playback, lesson, camera: stage.camera, renderer: stage.renderer, controls: stage.controls, partAt: (x, y) => stage.partAt(x, y) };
}

start();
