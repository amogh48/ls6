import { expect } from '@playwright/test';
import { readFileSync } from 'node:fs';

// Reads the GLB directly, to compare with what the page actually shows.
const glb = readFileSync(new URL('../public/models/ls6.glb', import.meta.url));
const jsonSize = glb.readUInt32LE(12);
export const doc = JSON.parse(glb.subarray(20, 20 + jsonSize));
export const info = doc.asset.extras.explorer;
const blob = glb.subarray(28 + jsonSize);

function row(accessor, index, width) {
  const view = doc.bufferViews[doc.accessors[accessor].bufferView];
  return Array.from({ length: width }, (_, k) => blob.readFloatLE(view.byteOffset + (index * width + k) * 4));
}
export function filePosition(part, at) {
  const node = doc.nodes.findIndex((n) => n.extras?.part === part);
  const anim = doc.animations[0];
  const track = anim.channels.find((c) => c.target.node === node && c.target.path === 'translation');
  if (!track) return doc.nodes[node].translation;
  const out = anim.samplers[track.sampler].output;
  const i = Math.min(Math.floor(at), info.cycle.period - 1);
  const [a, b] = [row(out, i, 3), row(out, i + 1, 3)];
  return a.map((v, k) => v + (at - i) * (b[k] - v));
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
export const positions = (page) =>
  page.evaluate(() => {
    const { model } = window.explorer;
    model.root.updateMatrixWorld(true);
    return Object.fromEntries(model.parts.map((p) => [p.id, p.node.matrixWorld.elements.slice(12, 15)]));
  });
export const visible = (page) => page.evaluate(() => window.explorer.model.parts.filter((p) => p.offsetNode.visible).map((p) => p.id));
export const selected = (page) => page.evaluate(() => window.explorer.model.selected);
export const eye = (page) => page.evaluate(() => {
  const { camera, controls } = window.explorer;
  return { at: camera.position.toArray(), away: camera.position.distanceTo(controls.target) };
});

/** Drawn parts with a corner of their box outside the visible 3D area. */
export const offscreen = (page) =>
  page.evaluate(() => {
    const { model, camera } = window.explorer;
    camera.updateMatrixWorld();
    model.root.updateMatrixWorld(true);
    return model.parts.filter((p) => !p.reference && p.offsetNode.visible).filter((p) => p.meshes.some((mesh) => {
      const at = mesh.geometry.attributes.position;
      const point = camera.position.clone();
      for (let i = 0; i < at.count; i += 7) {
        point.fromBufferAttribute(at, i).applyMatrix4(mesh.matrixWorld).project(camera);
        if (Math.max(Math.abs(point.x), Math.abs(point.y)) > 1) return true;
      }
      return false;
    })).map((p) => p.id);
  });

/** A window point showing this part, away from its edges. Null finds empty background. */
export async function pointOn(page, id) {
  const spot = await page.evaluate((id) => {
    const box = document.getElementById('view').getBoundingClientRect();
    const { partAt } = window.explorer;
    for (let y = box.top + 60; y < box.bottom - 10; y += 6) {
      for (let x = box.left + 10; x < box.right - 10; x += 6) {
        const near = [[0, 0], [4, 0], [-4, 0], [0, 4], [0, -4], [4, 4]];
        if (near.every(([dx, dy]) => partAt(x + dx, y + dy) === id) && document.elementFromPoint(x, y).id === 'view') return { x, y };
      }
    }
    return null;
  }, id);
  expect(spot, `a point on ${id}`).not.toBeNull();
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
