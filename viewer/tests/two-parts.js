// A made-up assembly with nothing in common with the real one: two boxes, one sliding.
// Written by hand here, so it also checks the file format without the Python exporter.
export const info = {
  assembly: { title: 'Test rig', subtitle: 'Two blocks', note: 'Made up.' },
  cycle: { label: 'Progress', unit: '%', period: 100, seconds: 4 },
  parts: [
    { id: 'base', label: 'Base plate', group: 'Fixed', color: '#8899aa', explode: [0, -1, 0], dims: ['base.width'], shape: ['base.guess'] },
    { id: 'slider', label: 'Sliding block', group: 'Moving', color: '#cc8844', explode: [0, 2, 0], dims: [] },
  ],
  dims: {
    'base.width': { label: 'Plate width', value: 2, unit: 'mm', confidence: 'measured', source: ['ruler'], from: 'left edge', to: 'right edge' },
    'base.guess': { label: '<b>Plate</b> depth', value: 1.5, unit: 'mm', confidence: 'guessed', source: ['nobody'] },
  },
  confidence: {
    measured: { label: 'Measured', color: '#338ced', sourced: true, meaning: 'Measured.' },
    guessed: { label: 'Guessed', color: '#e76624', sourced: false, meaning: 'Guessed.' },
  },
  sources: { ruler: { title: 'A ruler', url: 'https://example.com/ruler' }, nobody: { title: 'Nobody', url: 'javascript:alert(1)' } },
  channels: [{ id: 'travel', label: 'Travel', unit: 'mm', decimals: 1, values: Array.from({ length: 101 }, (_, i) => i / 10) }],
};

/** The same rig with two sliders, half a cycle apart. The second stands turned round. */
const paired = {
  ...info,
  // The slider glows for the first fifth of its own cycle, half a unit above its middle.
  parts: info.parts.map((p) => (p.id === 'slider' ? { ...p, lights: { from: 0, to: 20, at: [0, 0.5, 0], size: 0.3, color: '#ffaa00' } } : p)),
  sets: { label: 'Lane', items: [{ id: 'east', shift: 0 }, { id: 'west', shift: 50 }] },
  cycle: { ...info.cycle, phases: [{ from: 0, to: 50, label: 'Out' }, { from: 50, to: 100, label: 'Back' }] },
  channels: [{ ...info.channels[0], values: Array.from({ length: 101 }, (_, i) => (i <= 50 ? i : 100 - i) * 0.06) }],
};

/** A made-up lesson for the paired rig, with a turn past the end of the cycle and one all the way round. */
const both = { sets: ['east', 'west'], parts: ['slider'], view: { from: [1, 1, 1], frame: ['slider'] } };
export const lesson = {
  id: 'lanes', title: 'Which lane is first?', about: 'Two blocks.', phase: 'Leg',
  views: { together: 'Mixed', apart: 'Split', note: 'One is turned round.' },
  column: { part: 'slider', along: [0, 1, 0], reads: 'travel', wide: 0.6, most: 3, rest: 0.5, unit: 1, label: 'Filling (drawn)', say: 'Show the filling', note: 'Only drawn.' },
  steps: [
    {
      ...both, id: 'ask', title: 'Which is coming back?', text: 'Both are moving.', at: 60, compare: ['travel'],
      ask: { hidden: 'Hidden for now.', settles: 90, found: 'You saw it.', choices: [{ say: 'Lane east', reply: 'Yes.', right: true }, { say: 'Lane west', reply: 'No.' }], after: { compare: ['phase', 'travel'] } },
    },
    { ...both, id: 'on', title: 'On to the start', text: 'Past the end.', at: 80, turn: { by: 20, seconds: 0.4, say: 'Go on', then: 'Back at the start.' } },
    { ...both, id: 'round', title: 'Once round', text: 'All of it.', at: 10, turn: { by: 100, seconds: 1, say: 'All the way', then: 'Once round.' } },
    {
      ...both, id: 'split', title: 'One each', text: 'Side by side.', at: 10, apart: true, beside: both.view, parts: ['slider', 'base'],
      marks: [{ part: 'base', face: [0, 0, 1], along: [0, 1, 0], from: 0.1, to: 0.5, wide: 0.1 }],
    },
    { ...both, id: 'starts', title: 'In turn', text: 'One, then the other.', at: 75, names: 'slider', next: { say: 'On', seconds: 0.2, hidden: 'Not yet.', then: 'Both.' } },
    {
      sets: ['east'], parts: ['base', 'slider'], view: both.view, id: 'under', title: 'What is under the plate?', text: 'Take it off.', at: 20, compare: ['travel'], names: 'slider',
      layers: [{ say: 'Plate off', then: 'It is off.', parts: ['slider'], view: { from: [1, 0, 0], up: [0, 0, 1], frame: ['slider'] } }],
      places: { say: 'Go there', seconds: 0.4, then: 'All of them.', items: [{ at: [50], say: 'Far end', then: 'As far as it goes.' }] },
      ask: { hidden: 'Hidden for now.', found: 'There it is.', choices: [{ say: 'Plate', reply: 'No.', parts: ['base'] }, { say: 'Block', reply: 'Yes.', parts: ['slider'], right: true }], after: { column: true } },
    },
    { sets: ['east'], parts: ['base', 'slider'], view: both.view, id: 'thin', title: 'Thin', text: 'A slice of the plate.', at: 20, slice: { part: 'base', along: [1, 0, 0], around: 'base', wide: 0.4, unit: 1 } },
    { ...both, id: 'pair', title: 'The pair', text: 'Half a cycle apart.', at: 0, names: 'slider', pairs: { rows: ['One', 'Two'], then: 'Together.' } },
  ],
};

export const note = { parts: ['base'], lines: [['Purpose', 'Holds <b>still</b>.']], sources: [], lesson: { id: 'lanes', step: 'thin', say: 'See it thin' } };

export function glb({ sets = false } = {}) {
  const chunks = [];
  const doc = {
    asset: { version: '2.0', extras: { explorer: sets ? paired : info } },
    scene: 0, scenes: [{ nodes: sets ? [1, 4, 7] : [1, 3] }],
    nodes: [
      { mesh: 0, extras: { part: 'base' }, translation: [0, 0, 0] }, { children: [0], extras: { offset: 'base' } },
      ...(sets
        ? ['east', 'west'].flatMap((set, i) => [
          { mesh: 1, extras: { part: 'slider', set }, translation: [0, 1, 2] },
          { children: [2 + 3 * i], extras: { offset: 'slider', set } },
          { children: [3 + 3 * i], rotation: i ? [0, 1, 0, 0] : [0, 0, 0, 1] },
        ])
        : [{ mesh: 1, extras: { part: 'slider' }, translation: [0, 1, 0] }, { children: [2], extras: { offset: 'slider' } }]),
    ],
    materials: [0, 1].map(() => ({ pbrMetallicRoughness: { baseColorFactor: [0.5, 0.5, 0.5, 1] } })),
    meshes: [0, 1].map((material) => ({ primitives: [{ attributes: { POSITION: 0, NORMAL: 1 }, indices: 2, material }] })),
    accessors: [], bufferViews: [],
    animations: [{
      samplers: sets ? [{ input: 3, output: 4 }, { input: 3, output: 5 }] : [{ input: 3, output: 4 }],
      channels: (sets ? [2, 5] : [2]).map((node, sampler) => ({ sampler, target: { node, path: 'translation' } })),
    }],
  };
  const add = (array, componentType, type, width, extra = {}) => {
    const byteOffset = chunks.reduce((n, c) => n + c.length, 0);
    doc.bufferViews.push({ buffer: 0, byteOffset, byteLength: array.byteLength });
    doc.accessors.push({ bufferView: doc.bufferViews.length - 1, componentType, type, count: array.length / width, ...extra });
    const bytes = Buffer.from(array.buffer);
    chunks.push(Buffer.concat([bytes, Buffer.alloc((4 - (bytes.length % 4)) % 4)]));
  };
  const points = [], normals = [], faces = [];
  for (const axis of [0, 1, 2]) for (const sign of [-1, 1]) {
    const start = points.length / 3;
    for (const [u, v] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
      const p = [0, 0, 0], n = [0, 0, 0];
      p[axis] = 0.4 * sign; p[(axis + 1) % 3] = 0.4 * u; p[(axis + 2) % 3] = 0.4 * v; n[axis] = sign;
      points.push(...p); normals.push(...n);
    }
    faces.push(...(sign > 0 ? [0, 1, 2, 0, 2, 3] : [0, 2, 1, 0, 3, 2]).map((i) => start + i));
  }
  add(new Float32Array(points), 5126, 'VEC3', 3, { min: [-0.4, -0.4, -0.4], max: [0.4, 0.4, 0.4] });
  add(new Float32Array(normals), 5126, 'VEC3', 3);
  add(new Uint16Array(faces), 5123, 'SCALAR', 1);
  if (sets) {
    add(new Float32Array([0, 2, 4]), 5126, 'SCALAR', 1, { min: [0], max: [4] });
    add(new Float32Array([0, 1, 2, 3, 1, 2, 0, 1, 2]), 5126, 'VEC3', 3);
    add(new Float32Array([3, 1, 2, 0, 1, 2, 3, 1, 2]), 5126, 'VEC3', 3);
  } else {
    add(new Float32Array([0, 4]), 5126, 'SCALAR', 1, { min: [0], max: [4] });
    add(new Float32Array([0, 1, 0, 3, 1, 0]), 5126, 'VEC3', 3);
  }
  const blob = Buffer.concat(chunks);
  doc.buffers = [{ byteLength: blob.length }];
  let json = Buffer.from(JSON.stringify(doc));
  json = Buffer.concat([json, Buffer.alloc((4 - (json.length % 4)) % 4, ' ')]);
  const head = Buffer.alloc(20);
  head.write('glTF', 0); head.writeUInt32LE(2, 4); head.writeUInt32LE(28 + json.length + blob.length, 8);
  head.writeUInt32LE(json.length, 12); head.write('JSON', 16);
  const mid = Buffer.alloc(8);
  mid.writeUInt32LE(blob.length, 0); mid.write('BIN\0', 4);
  return Buffer.concat([head, json, mid, blob]);
}
