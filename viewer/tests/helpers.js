import { expect } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { unpack } from '../../scripts/meshopt.mjs';

// Reads the GLB directly, to compare with what the page actually shows.
const glb = Buffer.from(await unpack(readFileSync(new URL('../public/models/ls6.glb', import.meta.url))));
const jsonSize = glb.readUInt32LE(12);
export const doc = JSON.parse(glb.subarray(20, 20 + jsonSize));
export const info = doc.asset.extras.explorer;
const blob = glb.subarray(28 + jsonSize);

/** Every copy of every part, as [part, set]. Parts that serve every set have a null set. */
export const copies = doc.nodes.filter((n) => n.extras?.part).map((n) => [n.extras.part, n.extras.set ?? null]);
export const nameOf = (id, set) => (set ? `${id}.${set}` : id);
export const setIds = info.sets.items.map((s) => s.id);

function row(accessor, index, width) {
  const { bufferView, byteOffset = 0 } = doc.accessors[accessor];
  const start = doc.bufferViews[bufferView].byteOffset + byteOffset;
  return Array.from({ length: width }, (_, k) => blob.readFloatLE(start + (index * width + k) * 4));
}
function turn([x, y, z, w], [a, b, c]) {
  const [p, q, r] = [2 * (y * c - z * b), 2 * (z * a - x * c), 2 * (x * b - y * a)];
  return [a + w * p + y * r - z * q, b + w * q + z * p - x * r, c + w * r + x * q - y * p];
}
/** Where one copy should be, from the file alone: its motion, then its exploded offset, then its set's fixed place. */
export function filePosition(part, set, at, explode = 0) {
  const node = doc.nodes.findIndex((n) => n.extras?.part === part && (n.extras.set ?? null) === set);
  const holder = (child) => doc.nodes.findIndex((n) => n.children?.includes(child));
  const anim = doc.animations[0];
  const track = anim.channels.find((c) => c.target.node === node && c.target.path === 'translation');
  let place = doc.nodes[node].translation ?? [0, 0, 0];
  if (track) {
    const out = anim.samplers[track.sampler].output;
    const i = Math.min(Math.floor(at), info.cycle.period - 1);
    const [a, b] = [row(out, i, 3), row(out, i + 1, 3)];
    place = a.map((v, k) => v + (at - i) * (b[k] - v));
  }
  const offset = info.parts.find((p) => p.id === part).explode;
  place = place.map((v, k) => v + explode * offset[k]);
  const frame = doc.nodes[holder(holder(node))];
  if (!frame) return place;
  return turn(frame.rotation ?? [0, 0, 0, 1], place).map((v, k) => v + (frame.translation?.[k] ?? 0));
}

/** Parts whose own pieces move, each with its pieces in order. */
const driven = new Map(doc.animations[0].channels.filter((c) => c.target.path === 'translation').map((c) => [c.target.node, doc.animations[0].samplers[c.sampler]]));
export const movingInside = doc.nodes.filter((n) => n.extras?.part && n.children?.some((i) => driven.has(i))).map((n) => [n.extras.part, n.children]);
/** Where the file puts such a piece within its part. Its motion can have a clock of its own. */
export function piecePosition(node, at) {
  const { input, output } = driven.get(node);
  const last = doc.accessors[input].count - 1;
  const time = (at / info.cycle.period) * row(input, last, 1)[0];
  let i = 0;
  while (i < last - 1 && row(input, i + 1, 1)[0] <= time) i += 1;
  const [from, to] = [row(input, i, 1)[0], row(input, i + 1, 1)[0]];
  const [a, b] = [row(output, i, 3), row(output, i + 1, 3)];
  return a.map((v, k) => v + ((time - from) / (to - from)) * (b[k] - v));
}

/** Collects console errors, page errors and requests that leave the site. */
export function watch(page, allowed) {
  const problems = [];
  const fine = /GPU stall|swiftshader|Context (Lost|Restored)/i;
  page.on('console', (m) => ['error', 'warning'].includes(m.type()) && !fine.test(m.text()) && problems.push(m.text()));
  page.on('pageerror', (e) => problems.push(String(e)));
  page.on('request', (r) => /^(blob|data):/.test(r.url()) || r.url().startsWith(allowed) || problems.push(`outside request: ${r.url()}`));
  return problems;
}
export async function open(page, url = './') {
  await page.goto(url);
  await page.waitForFunction(() => window.explorer);
}
export const setSlider = (page, id, value) =>
  page.locator(id).evaluate((el, v) => {
    el.value = v;
    el.dispatchEvent(new Event('input', { bubbles: true }));
  }, value);
/** Drawing is slow in software and tested on its own, so tests of everything else can skip it. Everything still moves to its place. */
export const skipDrawing = (page) => page.evaluate(() => {
  const { renderer } = window.explorer;
  window.reallyDraw ??= renderer.render;
  renderer.render = (scene, camera) => {
    scene.updateMatrixWorld();
    camera.updateMatrixWorld();
  };
});
export const drawAgain = (page) => page.evaluate(() => (window.explorer.renderer.render = window.reallyDraw));
export const pickSet = (page, name) => page.locator('#set-buttons').getByRole('button', { name, exact: true }).click();
/** Draw what surrounds the rest as 'solid', 'clear' or 'off'. */
export const setOuter = (page, how) => page.locator('#outer').getByRole('button', { name: info.outer.choices[how], exact: true }).click();
export const outerNow = (page) => page.locator('#outer button[aria-pressed="true"]').textContent();
/** Every part a tap could reach from here, on a grid over the view. */
export const reachable = (page) => page.evaluate(() => {
  const box = document.getElementById('view').getBoundingClientRect();
  const hits = new Set();
  for (let x = box.left + 2; x < box.right; x += 7) for (let y = box.top + 2; y < box.bottom; y += 7) hits.add(window.explorer.partAt(x, y)?.id);
  hits.delete(undefined);
  return [...hits];
});
/** Where every copy is, by name: 'part' or 'part.set'. */
export const positions = (page) =>
  page.evaluate(() => {
    const { model } = window.explorer;
    model.root.updateMatrixWorld(true);
    return Object.fromEntries(model.parts.flatMap((p) => p.copies.map((c) => [c.set ? `${p.id}.${c.set}` : p.id, c.node.matrixWorld.elements.slice(12, 15)])));
  });
/** Every glow that is lit, by copy: how strong, where in the scene, and how wide. */
export const glows = (page) =>
  page.evaluate(() => {
    const { model } = window.explorer;
    model.root.updateMatrixWorld(true);
    return Object.fromEntries(model.parts.flatMap((p) => p.copies.filter((c) => c.glow?.visible).map((c) => {
      const m = c.glow.matrixWorld.elements;
      return [c.set ? `${p.id}.${c.set}` : p.id, { strength: c.glow.material.opacity, at: m.slice(12, 15), wide: Math.hypot(m[0], m[1], m[2]) }];
    })));
  });
/** Names of the copies on screen, and of the parts with any. */
export const visibleCopies = (page) => page.evaluate(() =>
  window.explorer.model.parts.flatMap((p) => p.copies.filter((c) => c.offsetNode.visible).map((c) => (c.set ? `${p.id}.${c.set}` : p.id))));
export const visible = async (page) => [...new Set((await visibleCopies(page)).map((name) => name.split('.')[0]))];
export const selected = (page) => page.evaluate(() => window.explorer.model.selected);
export const eye = (page) => page.evaluate(() => {
  const { camera, controls } = window.explorer;
  return { at: camera.position.toArray(), away: camera.position.distanceTo(controls.target) };
});

/** Names of drawn copies that reach outside the 3D area, or under the title or buttons if `clear` is set. */
export const offscreen = (page, { clear = false } = {}) =>
  page.evaluate((clear) => {
    const { model, camera } = window.explorer;
    camera.updateMatrixWorld();
    model.root.updateMatrixWorld(true);
    const box = (id) => document.getElementById(id).getBoundingClientRect();
    const [view, title, bar, outer] = [box('view'), box('title'), box('sets'), box('outer')];
    const height = (y) => 1 - (2 * (y - view.top)) / view.height;
    const top = clear ? height(title.bottom) : 1;
    const wide = (x) => (2 * (x - view.left)) / view.width - 1;
    const under = (p) => clear && p.x > wide(outer.left) && p.x < wide(outer.right) && p.y < height(outer.top) && p.y > height(outer.bottom);
    const low = clear && bar.height && bar.left < view.right ? Math.max(-1, height(bar.top)) : -1;
    const point = camera.position.clone();
    const out = (mesh) => {
      const at = mesh.geometry.attributes.position;
      for (let i = 0; i < at.count; i += 7) {
        point.fromBufferAttribute(at, i).applyMatrix4(mesh.matrixWorld);
        if (mesh.material.clippingPlanes?.some((plane) => plane.distanceToPoint(point) < 0)) continue; // cut away
        point.project(camera);
        if (Math.abs(point.x) > 1 || point.y > top || point.y < low || under(point)) return true;
      }
      return false;
    };
    const names = () => model.parts.flatMap((p) => p.copies.filter((c) => c.offsetNode.visible && c.meshes.some(out)).map((c) => (c.set ? `${p.id}.${c.set}` : p.id)));
    const { panes } = window.explorer.stage;
    return panes ? panes.flatMap((set) => model.alone(set, panes[0], names)) : names();
  }, clear);

/** What surrounds the moving parts out of the way, then seen from the side and as large as they fit. */
export async function lookInside(page, how = 'off') {
  await setOuter(page, how);
  await page.evaluate(() => {
    const { camera, controls } = window.explorer;
    const away = camera.position.distanceTo(controls.target);
    camera.position.set(1, 0.25, 0.4).setLength(away).add(controls.target);
  });
  await page.getByRole('button', { name: 'Fit view' }).click();
}

/** A window point showing 'part' or 'part.set', away from its edges. Null finds empty background. */
export async function pointOn(page, name) {
  const spot = await page.evaluate((name) => {
    const box = document.getElementById('view').getBoundingClientRect();
    const [id, set] = name?.split('.') ?? [];
    const fits = (x, y) => {
      const hit = window.explorer.partAt(x, y);
      return name ? hit?.id === id && (!set || hit.set === set) : !hit;
    };
    const near = [[0, 0], [4, 0], [-4, 0], [0, 4], [0, -4], [4, 4]];
    for (const step of [30, 6, 2]) { // a coarse look first: a fine one alone takes seconds
      for (let y = box.top + 60; y < box.bottom - 10; y += step) {
        for (let x = box.left + 10; x < box.right - 10; x += step) {
          if (near.every(([dx, dy]) => fits(x + dx, y + dy)) && document.elementFromPoint(x, y).id === 'view') return { x, y };
        }
      }
    }
    return null;
  }, name);
  expect(spot, `a point on ${name}`).not.toBeNull();
  return spot;
}
/** One finger on phones, the mouse on desktop. */
export const tap = (page, { x, y }, phone) => (phone ? page.touchscreen.tap(x, y) : page.mouse.click(x, y));

/** Touch gestures as raw pointer events. Playwright has no multi-touch. */
export const fingers = (page, steps) =>
  page.evaluate((steps) => {
    const canvas = document.getElementById('view');
    canvas.setPointerCapture = () => {}; // made-up pointers cannot be captured
    canvas.releasePointerCapture = () => {};
    for (const [type, pointerId, x, y] of steps) {
      canvas.dispatchEvent(new PointerEvent(type, {
        pointerId, clientX: x, clientY: y, pageX: x, pageY: y, pointerType: 'touch', isPrimary: pointerId === 1, button: type === 'pointermove' ? -1 : 0, bubbles: true, cancelable: true,
      }));
    }
  }, steps);
