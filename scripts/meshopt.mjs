// Compresses a GLB with meshoptimizer, or undoes it:
//   node scripts/meshopt.mjs pack in.glb out.glb
//   node scripts/meshopt.mjs unpack in.glb out.glb
// Nothing is rounded. Vertices and triangles are only put in an order that packs well, so an
// unpacked file holds the same shapes and exactly the same motion. `uv run ls6-build` runs the
// first; the tests run the second.
import { readFileSync, writeFileSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
import { MeshoptDecoder, MeshoptEncoder } from 'meshoptimizer';

const NAME = 'EXT_meshopt_compression';
const VERSION = 0; // the stream version that extension allows
const SIZE = { 5120: 1, 5121: 1, 5122: 2, 5123: 2, 5125: 4, 5126: 4 };
const WIDTH = { SCALAR: 1, VEC2: 2, VEC3: 3, VEC4: 4 };
const padded = (n) => n + (-n & 3);

function read(file) {
  const bytes = new Uint8Array(file); // a copy, so number arrays can be laid over it
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  const size = view.getUint32(12, true);
  return { doc: JSON.parse(new TextDecoder().decode(bytes.subarray(20, 20 + size))), blob: bytes.subarray(28 + size) };
}

function write(doc, chunks) {
  const text = new TextEncoder().encode(JSON.stringify(doc));
  const [head, body] = [padded(text.length), chunks.reduce((sum, c) => sum + padded(c.length), 0)];
  const out = new Uint8Array(28 + head + body).fill(0x20, 20, 20 + head);
  const view = new DataView(out.buffer);
  [0x46546c67, 2, out.length, head, 0x4e4f534a].forEach((n, i) => view.setUint32(i * 4, n, true));
  out.set(text, 20);
  view.setUint32(20 + head, body, true);
  view.setUint32(24 + head, 0x004e4942, true);
  let at = 28 + head;
  for (const chunk of chunks) {
    out.set(chunk, at);
    at += padded(chunk.length);
  }
  return out;
}

export async function pack(bytes) {
  await Promise.all([MeshoptEncoder.ready, MeshoptDecoder.ready]);
  const { doc, blob } = read(bytes);
  const { accessors, bufferViews: views } = doc;
  const data = views.map((v) => blob.slice(v.byteOffset, v.byteOffset + v.byteLength));
  const plan = views.map((v, i) => {
    const used = accessors.filter((a) => a.bufferView === i);
    const stride = v.byteStride ?? SIZE[used[0].componentType] * WIDTH[used[0].type];
    return { mode: 'ATTRIBUTES', stride, count: v.byteLength / stride };
  });

  // Each shape once, though several meshes may draw it in different materials.
  const shapes = new Map(doc.meshes.flatMap((m) => m.primitives).map((p) => [p.indices, p]));
  for (const p of shapes.values()) {
    const index = accessors[p.indices];
    const wide = index.componentType === 5125;
    const old = data[index.bufferView];
    const order = Uint32Array.from(new (wide ? Uint32Array : Uint16Array)(old.buffer, old.byteOffset, index.count));
    const [remap, count] = MeshoptEncoder.reorderMesh(order, true, true);
    data[index.bufferView] = new Uint8Array((wide ? order : Uint16Array.from(order)).buffer);
    Object.assign(plan[index.bufferView], { mode: 'TRIANGLES', stride: wide ? 4 : 2, count: index.count });
    for (const id of [...Object.values(p.attributes), ...(p.targets ?? []).flatMap((t) => Object.values(t))]) {
      const { bufferView, count: before } = accessors[id];
      if (count !== before) throw new Error('a shape has vertices that no triangle uses');
      const { stride } = plan[bufferView];
      const moved = new Uint8Array(data[bufferView].length);
      remap.forEach((to, from) => moved.set(data[bufferView].subarray(from * stride, (from + 1) * stride), to * stride));
      data[bufferView] = moved;
    }
  }

  // Shapes that differ only in size can end up with the same normals and triangles. Keep one copy.
  // This has to come last: a list shared any earlier would be put in order once for each shape.
  // Lists are compared as they will be unpacked, since the codec may start a triangle at another
  // of its corners. It works in steps of four bytes, which one-number tracks and whole-number rows
  // all are.
  const packed = plan.map(({ mode, stride, count }, i) => MeshoptEncoder.encodeGltfBuffer(data[i], count, stride, mode, VERSION));
  const kept = new Map();
  const home = views.map((_, i) => {
    const { mode, stride, count } = plan[i];
    const seen = new Uint8Array(count * stride);
    MeshoptDecoder.decodeGltfBuffer(seen, count, stride, packed[i], mode);
    const key = `${mode} ${stride} ${Buffer.from(seen).toString('latin1')}`;
    if (!kept.has(key)) kept.set(key, { i, at: kept.size });
    return kept.get(key).at;
  });
  for (const a of accessors) a.bufferView = home[a.bufferView];
  const unique = [...kept.values()].map(({ i }) => i);
  doc.bufferViews = unique.map((i) => views[i]);

  let [at, plain] = [0, 0];
  const chunks = unique.map((i) => {
    const v = views[i];
    const { mode, stride, count } = plan[i];
    const chunk = packed[i];
    v.extensions = { [NAME]: { buffer: 0, byteOffset: at, byteLength: chunk.length, byteStride: stride, count, mode } };
    Object.assign(v, { buffer: 1, byteOffset: plain });
    at += padded(chunk.length);
    plain += padded(v.byteLength);
    return chunk;
  });
  doc.buffers = [{ byteLength: at }, { byteLength: plain, extensions: { [NAME]: { fallback: true } } }];
  for (const list of ['extensionsUsed', 'extensionsRequired']) doc[list] = [...(doc[list] ?? []), NAME];
  return write(doc, chunks);
}

export async function unpack(bytes) {
  await MeshoptDecoder.ready;
  const { doc, blob } = read(bytes);
  let at = 0;
  const chunks = doc.bufferViews.map((v) => {
    const { byteOffset, byteLength, byteStride, count, mode } = v.extensions[NAME];
    const chunk = new Uint8Array(count * byteStride);
    MeshoptDecoder.decodeGltfBuffer(chunk, count, byteStride, blob.subarray(byteOffset, byteOffset + byteLength), mode);
    delete v.extensions;
    Object.assign(v, { buffer: 0, byteOffset: at });
    at += padded(chunk.length);
    return chunk;
  });
  doc.buffers = [{ byteLength: at }];
  for (const list of ['extensionsUsed', 'extensionsRequired']) doc[list] = doc[list].filter((n) => n !== NAME);
  return write(doc, chunks);
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? '').href) {
  const [how, from, to] = process.argv.slice(2);
  writeFileSync(to, await { pack, unpack }[how](readFileSync(from)));
}
