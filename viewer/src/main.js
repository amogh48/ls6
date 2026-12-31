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

  const { assembly, cycle, channels } = model.info;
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
  const readouts = channels.map((channel) => {
    const value = el('dd');
    const key = channel.chart && el('i', { class: 'key', style: `background:${channel.color}` });
    $('readouts').append(el('div', {}, el('dt', {}, key, channel.label), value));
    return () => {
      const text = model.read(channel).toFixed(channel.decimals).replace(/^-(0(\.0+)?)$/, '$1');
      value.textContent = withUnit(text, channel.unit);
    };
  });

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
    $('cycle-value').textContent = [shown, model.phase()].filter(Boolean).join(' · ');
    for (const update of readouts) update();
    moveCursor();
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

  $('panel').hidden = false;
  $('fit').hidden = false;
  const moveCursor = buildCharts($('charts'), model, scrub);
  const side = new Side(model, () => stage.draw());
  setPosition(0); // fills the panel first, so the view is framed at its final size
  stage.show(model);
  stage.onTap((id) => {
    side.select(id);
    if (!id) side.setOpen(false);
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
