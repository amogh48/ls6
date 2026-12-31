import { expect, test } from '@playwright/test';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import {
  eye, filePosition, fingers, info, offscreen, open, pointOn, positions, selected, setSlider, tap, visible, watch,
} from './helpers.js';
import * as rig from './two-parts.js';

const SITE = 'http://localhost:4173/ls6/';
const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const label = (id) => info.parts.find((p) => p.id === id).label;
const isPhone = (testInfo) => testInfo.project.name.startsWith('iphone');

test.describe('the site', () => {
  test.beforeEach(async ({ page }) => {
    page.problems = watch(page, SITE);
    await open(page);
  });
  test.afterEach(({ page }) => expect(page.problems).toEqual([]));

  const openParts = async (page, testInfo) => {
    if (isPhone(testInfo)) await page.getByRole('button', { name: 'Parts', exact: true }).click();
  };

  test('shows the poses stored in the file, including the ends', async ({ page }) => {
    for (const at of [0, 90, 245, 360, 480, 719, 720]) {
      await setSlider(page, '#cycle', at);
      const shown = await positions(page);
      for (const { id } of info.parts) {
        filePosition(id, at).forEach((v, k) => expect(Math.abs(shown[id][k] - v), `${id} at ${at}`).toBeLessThan(2e-6));
      }
    }
  });

  test('exploding stacks with the motion', async ({ page }) => {
    await setSlider(page, '#explode', 100);
    for (const at of [0, 130, 400]) {
      await setSlider(page, '#cycle', at);
      const shown = await positions(page);
      for (const p of info.parts) {
        filePosition(p.id, at).forEach((v, k) => expect(shown[p.id][k] - v).toBeCloseTo(p.explode[k], 5));
      }
    }
  });

  test('plays, pauses and shows live values', async ({ page }) => {
    const value = () => page.locator('#cycle').inputValue().then(Number);
    await page.getByRole('button', { name: 'Play' }).click();
    await expect.poll(value).toBeGreaterThan(3);
    await page.getByRole('button', { name: 'Pause' }).click();
    const stopped = await value();
    await page.waitForTimeout(200);
    expect(await value()).toBe(stopped);
    await setSlider(page, '#cycle', 480);
    for (const c of info.channels) {
      await expect(page.locator('#readouts div', { hasText: c.label })).toContainText(Math.abs(c.values[480]).toFixed(c.decimals));
    }
  });

  test('speed control sets the rate it names', async ({ page }) => {
    await page.clock.install();
    await open(page);
    await page.evaluate(() => (window.explorer.renderer.render = () => {})); // drawing is tested elsewhere, and slow in software
    await page.clock.pauseAt(Date.now() + 60_000);
    for (const [option, rate] of [['90°/s', 90], ['360°/s', 360], ['22.5°/s', 22.5]]) {
      await page.locator('#speed').selectOption(option);
      await page.getByRole('button', { name: 'Play' }).click();
      await page.clock.runFor(50);
      const from = await page.evaluate(() => window.explorer.model.position);
      await page.clock.runFor(500);
      const to = await page.evaluate(() => window.explorer.model.position);
      // Whole frames only, so the distance can be off by one frame's worth.
      expect(Math.abs(((to - from + 720) % 720) - rate / 2), option).toBeLessThan(rate / 50);
      await page.getByRole('button', { name: 'Pause' }).click();
    }
  });

  test('draws the model and fits the screen', async ({ page }, testInfo) => {
    for (const [name, at, explode] of [['top-center', 0, 0], ['intake-open', 480, 0], ['exploded', 480, 100]]) {
      await setSlider(page, '#cycle', at);
      await setSlider(page, '#explode', explode);
      await page.waitForTimeout(150);
      await page.screenshot({ path: `test-results/shots/${testInfo.project.name}-${name}.png` });
    }
    for (const explode of [0, 50, 100]) {
      await setSlider(page, '#explode', explode);
      for (let at = 0; at < 720; at += 60) {
        await setSlider(page, '#cycle', at);
        await page.evaluate(() => new Promise(requestAnimationFrame));
        expect(await offscreen(page), `outside the view at ${at}, ${explode}% apart`).toEqual([]);
      }
    }
    const layout = await page.evaluate(() => {
      const { renderer } = window.explorer;
      const stage = document.getElementById('stage').getBoundingClientRect();
      const panel = document.getElementById('panel').getBoundingClientRect();
      return {
        triangles: renderer.info.render.triangles,
        wide: document.documentElement.scrollWidth - innerWidth,
        stage: stage.height / innerHeight,
        below: panel.bottom - innerHeight,
        ratio: renderer.getPixelRatio(),
      };
    });
    expect(layout.triangles).toBeGreaterThan(5000);
    expect(layout.wide).toBeLessThanOrEqual(0);
    expect(layout.below).toBeLessThanOrEqual(1);
    expect(layout.stage).toBeGreaterThan(0.45);
    expect(layout.ratio).toBeLessThanOrEqual(2);
  });

  test('a tap selects the part under it and shows every dimension with its source', async ({ page }, testInfo) => {
    await setSlider(page, '#cycle', 440);
    for (const id of ['piston', 'crank']) {
      await tap(page, await pointOn(page, id), isPhone(testInfo));
      expect(await selected(page)).toBe(id);
      const card = page.locator('#side-detail');
      await expect(card.getByRole('heading', { name: label(id) })).toBeInViewport();
      const part = info.parts.find((p) => p.id === id);
      const keys = [...part.dims, ...part.shape];
      await expect(card.locator('.dims li')).toHaveCount(keys.length);
      const shown = await card.locator('.dims li').allTextContents();
      keys.forEach((key, i) => {
        const d = info.dims[key];
        for (const text of [d.label, String(Number(d.value.toFixed(4))), info.confidence[d.confidence].label, ...d.source.map((s) => info.sources[s].title)]) {
          expect(shown[i], key).toContain(text);
        }
      });
      await page.getByRole('button', { name: 'Close details' }).or(page.getByRole('button', { name: '‹ Parts' })).first().click();
    }
    await page.getByRole('button', { name: 'Close parts' }).click({ timeout: 500 }).catch(() => {}); // phones only
    await tap(page, await pointOn(page, 'piston'), isPhone(testInfo));
    await tap(page, await pointOn(page, null), isPhone(testInfo));
    expect(await selected(page)).toBeNull();
  });

  test('dragging turns the model and never selects', async ({ page }) => {
    const { x, y } = await pointOn(page, 'crank');
    const before = await eye(page);
    await page.mouse.move(x, y);
    await page.mouse.down();
    await page.mouse.move(x + 60, y - 20, { steps: 6 });
    await page.mouse.move(x, y, { steps: 6 }); // ends where it began, which must not count either
    await page.mouse.move(x + 40, y, { steps: 4 });
    await page.mouse.up();
    await page.waitForTimeout(100);
    const after = await eye(page);
    expect(Math.hypot(...after.at.map((v, k) => v - before.at[k]))).toBeGreaterThan(0.02);
    expect(after.away).toBeCloseTo(before.away, 3);
    expect(await selected(page)).toBeNull();
  });

  test('a tap lands on the right part straight after the view changes', async ({ page }) => {
    // Same frame: explode, fit and pick, with no chance to draw in between.
    const [now, later] = await page.evaluate(async () => {
      const { partAt } = window.explorer;
      const box = document.getElementById('view').getBoundingClientRect();
      const scan = () => Array.from({ length: 400 }, (_, i) => partAt(box.left + ((i % 20) + 0.5) * box.width / 20, box.top + (Math.floor(i / 20) + 0.5) * box.height / 20));
      const slider = document.getElementById('explode');
      slider.value = 100;
      slider.dispatchEvent(new Event('input', { bubbles: true }));
      const now = scan();
      await new Promise((done) => setTimeout(done, 300));
      return [now, scan()];
    });
    expect(now.filter(Boolean).length).toBeGreaterThan(5);
    expect(now).toEqual(later);
  });

  test('a shaky tap counts, a pinch zooms and never selects', async ({ page }) => {
    const { x, y } = await pointOn(page, 'crank');
    await fingers(page, [['pointerdown', 1, x, y], ['pointermove', 1, x + 3, y + 3], ['pointerup', 1, x + 3, y + 3]]);
    expect(await selected(page)).toBe('crank');
    await page.keyboard.press('Escape');
    expect(await selected(page)).toBeNull();
    await page.waitForTimeout(600); // let the view settle
    const before = await eye(page);
    // Barely moves the first finger, so only the second one tells this apart from a tap.
    await fingers(page, [
      ['pointerdown', 1, x, y], ['pointerdown', 2, x + 40, y], ...[60, 80, 100, 120].map((d) => ['pointermove', 2, x + d, y]),
      ['pointerup', 2, x + 120, y], ['pointerup', 1, x, y],
    ]);
    await page.waitForTimeout(300);
    expect((await eye(page)).away).toBeLessThan(before.away * 0.8);
    expect(await selected(page)).toBeNull();
    expect(await page.evaluate(() => [scrollX, scrollY, visualViewport.scale])).toEqual([0, 0, 1]);
    expect(await page.locator('#view').evaluate((el) => getComputedStyle(el).touchAction)).toBe('none');
  });

  test('hides, isolates and restores parts', async ({ page }, testInfo) => {
    await openParts(page, testInfo);
    const all = info.parts.map((p) => p.id);
    await page.getByLabel(`Show ${label('piston')}`, { exact: true }).uncheck();
    expect(await visible(page)).toEqual(all.filter((id) => id !== 'piston'));
    await page.getByRole('button', { name: `Show only ${label('rod')}`, exact: true }).click();
    expect(await visible(page)).toEqual(['rod']);
    await page.getByRole('button', { name: `Show only ${label('rod')}`, exact: true }).click();
    expect(await visible(page)).toEqual(all.filter((id) => id !== 'piston')); // back to how it was
    await page.getByRole('button', { name: 'Show all' }).click();
    expect(await visible(page)).toEqual(all);
    for (const group of new Set(info.parts.map((p) => p.group))) {
      await page.getByLabel(`Show ${group}`, { exact: true }).uncheck();
      expect(await visible(page)).toEqual(info.parts.filter((p) => p.group !== group).map((p) => p.id));
      await page.getByLabel(`Show ${group}`, { exact: true }).check();
    }
    // A hidden part cannot be tapped, and one small part alone fills the view.
    await page.getByRole('button', { name: `Show only ${label('retainer_intake')}`, exact: true }).click();
    if (isPhone(testInfo)) await page.getByRole('button', { name: 'Close parts' }).click();
    await page.getByRole('button', { name: 'Fit view' }).click();
    expect(await offscreen(page)).toEqual([]);
    await pointOn(page, 'retainer_intake');
    await pointOn(page, null);
  });

  test('reference surfaces are never tapped', async ({ page }) => {
    const found = await page.evaluate(() => {
      const { model, partAt } = window.explorer;
      model.setVisible(model.parts.filter((p) => !p.reference).map((p) => p.id), false);
      const box = document.getElementById('view').getBoundingClientRect();
      const hits = new Set();
      for (let x = box.left; x < box.right; x += 10) for (let y = box.top; y < box.bottom; y += 10) hits.add(partAt(x, y));
      return [...hits];
    });
    expect(found).toEqual([null]);
  });

  test('colors parts by the share of their dimensions that are sourced', async ({ page }, testInfo) => {
    await openParts(page, testInfo);
    const colors = () => page.evaluate(() => window.explorer.model.parts.map((p) => `#${p.meshes[0].material.color.getHexString()}`));
    const own = await colors();
    await page.getByLabel('Color by confidence').check();
    const scored = await colors();
    const share = info.parts.map((p) => {
      const keys = [...p.dims, ...p.shape];
      return [keys.filter((k) => info.dims[k].confidence !== 'estimated').length, keys.length];
    });
    for (const [i, p] of info.parts.entries()) {
      const [good, total] = share[i];
      await expect(page.locator('#groups li', { hasText: p.label }).first()).toContainText(`${good} of ${total} sourced`);
      if (p.reference) expect(scored[i]).toBe(own[i]);
      if (!good) expect(scored[i]).toBe(info.confidence.estimated.color);
    }
    expect(new Set(scored).size).toBeGreaterThan(4);
    await expect(page.locator('#legend')).toBeVisible();
    // Selecting must not change the hue, or the color would stop meaning what the legend says.
    await page.getByRole('button', { name: new RegExp(`^${label('piston')}`) }).click();
    expect((await colors())[info.parts.findIndex((p) => p.id === 'piston')]).toBe(scored[info.parts.findIndex((p) => p.id === 'piston')]);
    await page.getByRole('button', { name: '‹ Parts' }).click();
    await page.getByLabel('Color by confidence').uncheck();
    expect(await colors()).toEqual(own);
  });

  test('the chart follows the slider and scrubs', async ({ page }, testInfo) => {
    const chart = page.locator('.chart');
    const box = await chart.boundingBox();
    const cursor = () => page.locator('.chart .cursor').getAttribute('x1').then(Number);
    await setSlider(page, '#cycle', 0);
    const left = await cursor();
    await setSlider(page, '#cycle', 720);
    const right = await cursor();
    await setSlider(page, '#cycle', 480);
    expect(await cursor()).toBeCloseTo(left + ((right - left) * 480) / 720, 1);
    await tap(page, { x: box.x + left + ((right - left) * 245) / 720, y: box.y + box.height / 2 }, isPhone(testInfo));
    expect(Math.abs((await page.evaluate(() => window.explorer.model.position)) - 245)).toBeLessThanOrEqual(2);
    await expect(page.locator('.chart .line')).toHaveCount(info.channels.filter((c) => c.chart).length);
    if (!isPhone(testInfo)) {
      await page.mouse.move(box.x + left + ((right - left) * 480) / 720, box.y + 60);
      const at = parseInt(await page.locator('.tip div').first().textContent(), 10);
      expect(Math.abs(at - 480)).toBeLessThanOrEqual(2); // a pixel is about two degrees wide
      for (const c of info.channels.filter((c) => c.chart)) await expect(page.locator('.tip')).toContainText(c.values[at].toFixed(c.decimals));
    }
  });

  test('phone sheet opens, closes and keeps targets big enough', async ({ page }, testInfo) => {
    test.skip(!isPhone(testInfo), 'phones only');
    const side = page.locator('#side');
    await expect(side).toBeHidden();
    await openParts(page, testInfo);
    await expect(side).toBeVisible();
    await page.waitForTimeout(300);
    const small = await page.locator('button:visible, select:visible, #groups label:visible').evaluateAll((all) =>
      all.map((el) => [el.textContent || el.id, el.getBoundingClientRect().height]).filter(([, h]) => h < 34));
    expect(small).toEqual([]);
    await page.keyboard.press('Escape');
    await expect(side).toBeHidden();
    if (testInfo.project.name === 'iphone-webkit') {
      await openParts(page, testInfo);
      await page.waitForTimeout(300);
      const handle = await page.locator('#handle').boundingBox();
      await page.mouse.move(handle.x + handle.width / 2, handle.y + 10);
      await page.mouse.down();
      await page.mouse.move(handle.x + handle.width / 2, handle.y + 150, { steps: 5 });
      await page.mouse.up();
      await expect(side).toBeHidden();
    }
  });

  test('keeps the model in view when the phone turns', async ({ page }) => {
    const { width, height } = page.viewportSize();
    await page.setViewportSize({ width: height, height: width });
    await page.waitForTimeout(300);
    expect(await offscreen(page)).toEqual([]);
    await page.setViewportSize({ width, height });
    await page.waitForTimeout(300);
    expect(await offscreen(page)).toEqual([]);
  });

  test('comes back after the browser drops the 3D context', async ({ page }) => {
    const triangles = () => page.evaluate(() => window.explorer.renderer.info.render.triangles);
    await expect.poll(triangles).toBeGreaterThan(5000); // the first full draw
    const before = await triangles();
    await page.evaluate(() => {
      window.lose = window.explorer.renderer.getContext().getExtension('WEBGL_lose_context');
      window.lose.loseContext();
    });
    await expect(page.locator('#message')).toBeVisible();
    await page.evaluate(() => window.lose.restoreContext());
    await expect(page.locator('#message')).toBeHidden();
    await setSlider(page, '#cycle', 100);
    await page.waitForTimeout(200);
    expect(await triangles()).toBe(before);
    expect(await page.evaluate(() => window.explorer.renderer.getContext().isContextLost())).toBe(false);
  });
});

test('runs a made-up assembly it has never seen', async ({ page }, testInfo) => {
  const problems = watch(page, SITE);
  await page.route('**/models/index.json', (r) => r.fulfill({ json: { default: 'rig', models: [{ id: 'rig', file: 'rig.glb' }] } }));
  await page.route('**/models/rig.glb', (r) => r.fulfill({ body: rig.glb(), contentType: 'model/gltf-binary' }));
  await open(page);
  await expect(page.getByRole('heading', { name: 'Test rig' })).toBeVisible();
  await expect(page).toHaveTitle('Test rig · Two blocks');
  await expect(page.locator('#cycle')).toHaveAttribute('max', '100');
  await setSlider(page, '#cycle', 50);
  await expect(page.locator('#cycle-value')).toHaveText('50 %');
  await expect(page.locator('#readouts')).toContainText('5.0 mm');
  expect((await positions(page)).slider).toEqual([1.5, 1, 0].map((v) => expect.closeTo(v, 5)));
  await setSlider(page, '#explode', 100);
  expect((await positions(page)).slider).toEqual([1.5, 3, 0].map((v) => expect.closeTo(v, 5)));
  await expect(page.locator('.chart')).toHaveCount(0);
  await tap(page, await pointOn(page, 'base'), isPhone(testInfo));
  const card = page.locator('#side-detail');
  await expect(card).toContainText('Base plate');
  await expect(card).toContainText('Plate width');
  await expect(card.locator('.dims li').last()).toContainText('<b>Plate</b> depth'); // data is text, never markup
  await expect(card.getByRole('link')).toHaveCount(1); // the javascript: address is not a link
  expect(problems).toEqual([]);
});

test('the offline file works on its own, with no server or network', async ({ page, context }) => {
  const file = pathToFileURL(join(ROOT, 'dist/offline.html')).href;
  const problems = watch(page, file);
  await context.setOffline(true);
  await open(page, file);
  await setSlider(page, '#cycle', 480);
  const shown = await positions(page);
  for (const { id } of info.parts) filePosition(id, 480).forEach((v, k) => expect(Math.abs(shown[id][k] - v)).toBeLessThan(2e-6));
  await page.waitForTimeout(150);
  expect(await page.evaluate(() => window.explorer.renderer.info.render.triangles)).toBeGreaterThan(5000);
  expect(problems).toEqual([]);
});

test.describe('files', () => {
  test.beforeEach(({}, testInfo) => test.skip(testInfo.project.name !== 'desktop-chromium', 'once is enough'));

  test('the whole site is under 3 MB uncompressed', () => {
    const site = join(ROOT, 'dist/site');
    const files = readdirSync(site, { recursive: true }).map((f) => statSync(join(site, f))).filter((s) => s.isFile());
    expect(files.reduce((sum, s) => sum + s.size, 0)).toBeLessThan(3_000_000);
  });

  test('viewer code has no words from the assembly', () => {
    // Every word used to name a part, readout or phase, except ones any viewer would use.
    const names = [info.assembly.title, ...info.parts.flatMap((p) => [p.id, p.label, p.group]), ...info.channels.flatMap((c) => [c.id, c.label]), ...info.cycle.phases.map((p) => p.label), info.cycle.label];
    const common = new Set(['and', 'its', 'from', 'live', 'angle', 'reference', 'surface', 'ratio', 'power', 'assembly', 'throw']); // throw is also JavaScript
    const words = [...new Set(names.flatMap((n) => n.toLowerCase().split(/[^a-z0-9]+/)))].filter((w) => w.length > 2 && !common.has(w));
    expect(words).toEqual(expect.arrayContaining(['ls6', 'crank', 'piston', 'rocker', 'intake', 'lift']));
    const sources = [join(ROOT, 'viewer/index.html'), ...readdirSync(join(ROOT, 'viewer/src')).map((f) => join(ROOT, 'viewer/src', f))];
    // Splits camAngle into cam and angle, so names inside identifiers count but "camera" does not.
    const split = (text) => new Set(text.replace(/([a-z0-9])([A-Z])/g, '$1 $2').toLowerCase().split(/[^a-z0-9]+/));
    expect([...split('const camAngle = pistons[0]')]).toEqual(expect.arrayContaining(['cam', 'pistons']));
    const found = sources.flatMap((path) => {
      const used = split(readFileSync(path, 'utf8'));
      return words.filter((w) => used.has(w) || used.has(`${w}s`)).map((w) => `${path}: ${w}`);
    });
    expect(found).toEqual([]);
  });
});
