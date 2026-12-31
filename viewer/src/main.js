import { buildCharts } from './chart.js';
import { el, withUnit } from './dom.js';
import { loadModel } from './model.js';
import { Side } from './side.js';
import { Stage } from './stage.js';
import './style.css';

const $ = (id) => document.getElementById(id);
const CYCLE_SECONDS = 8; // one cycle at normal speed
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
  for (const s of SPEEDS) {
    const rate = withUnit(String((s * model.period) / CYCLE_SECONDS), cycle.unit);
    $('speed').append(el('option', { value: s, selected: s === 1 }, `${rate}/s`));
  }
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
    updates.push(() => {
      const text = model.read(channel).toFixed(channel.decimals).replace(/^-(0(\.0+)?)$/, '$1');
      value.textContent = withUnit(text, channel.unit);
    });
  }

  let playing = false;
  let last = 0;
  stage.beforeDraw = (now) => {
    if (!playing) return false;
    const seconds = Math.min(Math.max(now - last, 0) / 1000, 0.1);
    last = now;
    const step = (seconds * Number($('speed').value) * model.period) / CYCLE_SECONDS;
    setPosition((model.position + step) % model.period);
    return true;
  };
  stage.onLost = (lost) => say(lost ? 'The 3D view was interrupted. Reload if it does not come back.' : '');

  function setPosition(value) {
    model.setPosition(value);
    $('cycle').value = model.position;
    const shown = withUnit(String(Math.round(model.position)), cycle.unit);
    $('cycle-value').textContent = [shown, model.sets.length ? '' : model.phase()].filter(Boolean).join(' · ');
    for (const update of updates) update();
    charts.move();
    stage.draw();
  }
  function setPlaying(on) {
    playing = on;
    last = performance.now();
    $('play').textContent = on ? 'Pause' : 'Play';
    stage.draw();
  }
  const scrub = (value) => {
    setPlaying(false);
    setPosition(value);
  };
  const setExplode = (percent) => {
    stage.follow(() => model.setExplode(percent / 100));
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
        button.setAttribute('aria-pressed', model.shownSet === id);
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
  const side = new Side(model, () => {
    setButtons();
    outerButtons();
    if (described !== model.focus) {
      described = model.focus;
      for (const update of updates) update();
      charts.refocus();
    }
    stage.draw();
  });
  setButtons();
  outerButtons();
  // Keeps the parts clear of the title, and of the buttons where they float over the view.
  stage.covered = () => {
    const [view, title, bar, outer] = ['view', 'title', 'sets', 'outer'].map((id) => $(id).getBoundingClientRect());
    const top = outer.width > view.width / 3 ? outer.bottom : title.bottom; // on a wide screen it only takes a corner
    return { top: top - view.top + 8, bottom: bar.height && bar.left < view.right ? Math.max(0, view.bottom - bar.top) : 0 };
  };
  setPosition(0); // fills the panel first, so the view is framed at its final size
  stage.show(model);
  stage.onTap((target) => {
    side.select(target);
    if (!target) side.setOpen(false);
  });

  $('cycle').addEventListener('input', (e) => scrub(Number(e.target.value)));
  $('explode').addEventListener('input', (e) => setExplode(Number(e.target.value)));
  $('play').addEventListener('click', () => setPlaying(!playing));
  $('fit').addEventListener('click', () => stage.fit());
  addEventListener('keydown', (e) => {
    if (e.key !== ' ' || e.target.closest('button, input, select, a, summary')) return;
    e.preventDefault();
    setPlaying(!playing);
  });

  setExplode(0);
  say('');
  // For automated tests: the live scene.
  window.explorer = { model, camera: stage.camera, renderer: stage.renderer, controls: stage.controls, partAt: (x, y) => stage.partAt(x, y) };
}

start();
