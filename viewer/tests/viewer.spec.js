import { expect, test } from '@playwright/test';
import { readdirSync, readFileSync, statSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import {
  copies, eye, filePosition, fingers, glows, info, lookInside, movingInside, nameOf, offscreen, open, outerNow, pickSet, piecePosition, pointOn, positions, reachable, selected, setIds,
  setOuter, setSlider, skipDrawing, tap, visible, visibleCopies, watch,
} from './helpers.js';
import * as rig from './two-parts.js';

const SITE = 'http://localhost:4173/ls6/';
const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const label = (id) => info.parts.find((p) => p.id === id).label;
const shift = (set) => info.sets.items.find((s) => s.id === set).shift;
const { period, phases } = info.cycle;
/** What a channel should read for a set, straight from the file. */
const expected = (channel, set, at) => channel.values[channel.shared ? at : (at - shift(set) + period) % period];
const phaseOf = (set, at) => phases.find((p) => (at - shift(set) + period) % period >= p.from && (at - shift(set) + period) % period < p.to).label;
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

  const matchesFile = async (page, at, explode = 0) => {
    const shown = await positions(page);
    expect(Object.keys(shown).sort()).toEqual(copies.map(([id, set]) => nameOf(id, set)).sort());
    for (const [id, set] of copies) {
      const name = nameOf(id, set);
      filePosition(id, set, at, explode).forEach((v, k) => expect(Math.abs(shown[name][k] - v), `${name} at ${at}`).toBeLessThan(3e-6));
    }
  };

  test('shows every copy where the file puts it, including the ends', async ({ page }) => {
    await skipDrawing(page);
    for (const at of [0, 90, 245, 360, 480, 719, 720]) {
      await setSlider(page, '#cycle', at);
      await matchesFile(page, at);
    }
  });

  test('pieces that move within a part follow the file too', async ({ page }) => {
    await skipDrawing(page);
    expect(movingInside).not.toEqual([]);
    for (const at of [0, 1, 45, 200, 360, 719, 720]) {
      await setSlider(page, '#cycle', at);
      for (const [id, nodes] of movingInside) {
        const shown = await page.evaluate((id) => window.explorer.model.part(id).copies[0].node.children.map((c) => c.position.toArray()), id);
        expect(shown.length).toBe(nodes.length);
        nodes.forEach((node, n) => piecePosition(node, at).forEach((v, k) =>
          expect(Math.abs(shown[n][k] - v), `${id} ${n} at ${at}`).toBeLessThan(3e-6)));
      }
    }
  });

  test('each set lights up at the start of its own cycle and at no other time', async ({ page }) => {
    await skipDrawing(page);
    const [part] = info.parts.filter((p) => p.lights);
    const { from, to, at, size } = part.lights;
    for (const set of setIds) {
      const turn = (own) => (shift(set) + own) % period;
      for (const [own, strength] of [[from, 1], [from + 6, 1 - 6 / (to - from)], [to - 1, 1 / (to - from)]]) {
        await setSlider(page, '#cycle', turn(own));
        const lit = await glows(page);
        expect(Object.keys(lit), `set ${set} at ${own}`).toEqual([`${part.id}.${set}`]);
        const [glow] = Object.values(lit);
        expect(glow.strength).toBeCloseTo(strength, 5);
        // At its true size and place, though the file stores shapes small and scales them up.
        expect(glow.wide).toBeCloseTo(size, 5);
        expect(Math.hypot(...glow.at.map((v, k) => v - filePosition(part.id, set, turn(own))[k]))).toBeCloseTo(Math.hypot(...at), 5);
      }
      await setSlider(page, '#cycle', turn(to));
      expect(await glows(page)).toEqual({});
    }
  });

  test('exploding stacks with the motion', async ({ page }) => {
    await skipDrawing(page);
    await setSlider(page, '#explode', 100);
    for (const at of [0, 130, 400]) {
      await setSlider(page, '#cycle', at);
      await matchesFile(page, at, 1);
    }
  });

  test('plays, pauses and shows live values', async ({ page }) => {
    await skipDrawing(page);
    const value = () => page.locator('#cycle').inputValue().then(Number);
    await page.getByRole('button', { name: 'Play' }).click();
    await expect.poll(value).toBeGreaterThan(3);
    await page.getByRole('button', { name: 'Pause' }).click();
    const stopped = await value();
    await page.waitForTimeout(200);
    expect(await value()).toBe(stopped);
    // The readouts describe one set, and say which.
    for (const set of [setIds[0], ...setIds]) {
      if (set !== setIds[0]) await pickSet(page, `${info.sets.label} ${set}`);
      for (const at of [0, 480, 720]) {
        await setSlider(page, '#cycle', at);
        if (at < period) await expect(page.locator('#readouts div').first()).toHaveText(`${info.sets.label} ${set}${phaseOf(set, at)}`);
        for (const c of info.channels) {
          const want = Math.abs(expected(c, set, at)).toFixed(c.decimals);
          await expect(page.locator('#readouts div', { hasText: c.label }), `${c.id} of ${set} at ${at}`).toContainText(want);
        }
      }
    }
  });

  test('phones keep the readouts to two rows', async ({ page }, testInfo) => {
    const rows = await page.locator('#readouts > div').evaluateAll((all) => all.map((e) => ({ name: e.querySelector('dt').innerText || e.querySelector('dt').textContent, top: Math.round(e.getBoundingClientRect().top), shown: e.checkVisibility() })));
    const roomy = info.channels.filter((c) => c.roomy).map((c) => c.label);
    expect(roomy).not.toEqual([]);
    expect(rows.filter((r) => !r.shown).map((r) => r.name)).toEqual(isPhone(testInfo) ? roomy : []);
    expect(new Set(rows.filter((r) => r.shown).map((r) => r.top)).size).toBe(2);
  });

  test('the buttons show one set with the parts that serve them all', async ({ page }) => {
    await skipDrawing(page);
    const everything = copies.map(([id, set]) => nameOf(id, set)).sort();
    const buttons = page.locator('#set-buttons button');
    await expect(buttons).toHaveText(['All', ...setIds]);
    expect((await visibleCopies(page)).sort()).toEqual(everything);
    for (const set of setIds) {
      await pickSet(page, `${info.sets.label} ${set}`);
      expect((await visibleCopies(page)).sort()).toEqual(copies.filter(([, s]) => !s || s === set).map(([id, s]) => nameOf(id, s)).sort());
      expect(await buttons.evaluateAll((all) => all.filter((b) => b.ariaPressed === 'true').map((b) => b.textContent))).toEqual([set]);
      // Its own parts fill the view. The shared ones may run past the edges.
      expect((await offscreen(page, { clear: true })).filter((name) => name.includes('.'))).toEqual([]);
    }
    await page.getByRole('button', { name: 'Fit view' }).click();
    expect(await offscreen(page, { clear: true })).toEqual([]);
    await pickSet(page, 'All');
    expect((await visibleCopies(page)).sort()).toEqual(everything);
    expect(await offscreen(page, { clear: true })).toEqual([]);
    expect(await page.evaluate(() => window.explorer.model.focus)).toBe(setIds.at(-1)); // the readouts stay put
  });

  test('a picked set and a hidden part work together', async ({ page }, testInfo) => {
    await skipDrawing(page);
    await openParts(page, testInfo);
    const count = page.locator('#groups li', { hasText: label('piston') }).first().locator('.count');
    await expect(count).toHaveText(`×${setIds.length}`);
    await page.getByLabel(`Show ${label('piston')}`, { exact: true }).uncheck();
    if (isPhone(testInfo)) await page.getByRole('button', { name: 'Close parts' }).click();
    await pickSet(page, `${info.sets.label} 3`);
    const shown = await visibleCopies(page);
    expect(shown).toContain('rod.3');
    expect(shown.filter((n) => n.startsWith('piston') || (n.includes('.') && !n.endsWith('.3')))).toEqual([]);
    await openParts(page, testInfo);
    await expect(count).toBeHidden(); // only one of each is on screen now
    await page.getByRole('button', { name: `Show only ${label('rod')}`, exact: true }).click();
    expect(await visibleCopies(page)).toEqual(['rod.3']);
    if (isPhone(testInfo)) await page.getByRole('button', { name: 'Close parts' }).click();
    await pickSet(page, 'All');
    expect(await visibleCopies(page)).toEqual(setIds.map((s) => `rod.${s}`));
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

  test('draws the model', async ({ page }, testInfo) => {
    for (const [name, at, explode] of [['top-center', 0, 0], ['intake-open', 480, 0], ['exploded', 480, 100]]) {
      await setSlider(page, '#cycle', at);
      await setSlider(page, '#explode', explode);
      await page.waitForTimeout(150);
      await page.screenshot({ path: `test-results/shots/${testInfo.project.name}-${name}.png` });
    }
    expect(await page.evaluate(() => window.explorer.renderer.info.render.triangles)).toBeGreaterThan(100_000);
  });

  test('fits the screen', async ({ page }) => {
    await skipDrawing(page);
    for (const explode of [0, 50, 100]) {
      await setSlider(page, '#explode', explode);
      for (let at = 0; at < 720; at += 60) {
        await setSlider(page, '#cycle', at);
        await page.evaluate(() => new Promise(requestAnimationFrame));
        expect(await offscreen(page), `outside the view at ${at}, ${explode}% apart`).toEqual([]);
      }
    }
    await setSlider(page, '#explode', 0);
    await setSlider(page, '#cycle', 0);
    await page.getByRole('button', { name: 'Fit view' }).click();
    expect(await offscreen(page, { clear: true }), 'under the title or the buttons').toEqual([]);
    // The check itself must notice when parts leave the view.
    await page.evaluate(() => window.explorer.camera.position.lerp(window.explorer.controls.target, 0.75));
    expect((await offscreen(page)).length).toBeGreaterThan(0);
    const layout = await page.evaluate(() => {
      const { renderer } = window.explorer;
      const stage = document.getElementById('stage').getBoundingClientRect();
      const panel = document.getElementById('panel').getBoundingClientRect();
      return {
        wide: document.documentElement.scrollWidth - innerWidth,
        stage: stage.height / innerHeight,
        below: panel.bottom - innerHeight,
        ratio: renderer.getPixelRatio(),
      };
    });
    expect(layout.wide).toBeLessThanOrEqual(0);
    expect(layout.below).toBeLessThanOrEqual(1);
    expect(layout.stage).toBeGreaterThan(0.45);
    expect(layout.ratio).toBeLessThanOrEqual(2);
  });

  test('a tap selects the part under it and shows every dimension with its source', async ({ page }, testInfo) => {
    await skipDrawing(page);
    await lookInside(page); // the solid covers would hide most pistons
    await setSlider(page, '#cycle', 440);
    for (const [id, set] of [['piston', '3'], ['crank', null]]) {
      await tap(page, await pointOn(page, nameOf(id, set)), isPhone(testInfo));
      expect(await selected(page)).toEqual({ id, set });
      const card = page.locator('#side-detail');
      await expect(card.getByRole('heading', { name: label(id) })).toBeInViewport();
      await expect(card.locator('.whose')).toHaveText(set ? `${info.sets.label} ${set}` : /.*/);
      await expect(card.locator('.whose')).toBeVisible({ visible: Boolean(set) });
      const part = info.parts.find((p) => p.id === id);
      const keys = [...part.dims, ...part.shape];
      await expect(card.locator('.dims li')).toHaveCount(keys.length);
      const shown = await card.locator('.dims li').allTextContents();
      keys.forEach((key, i) => {
        const d = info.dims[key];
        const value = d.unit === 'text' ? d.value : String(Number(d.value.toFixed(4)));
        for (const text of [d.label, value, info.confidence[d.confidence].label, ...d.source.map((s) => info.sources[s].title)]) {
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

  test('every part has a card that fits the panel', async ({ page }, testInfo) => {
    await skipDrawing(page);
    await openParts(page, testInfo);
    const names = page.locator('#side button.name');
    const seen = new Set();
    for (let i = 0; i < await names.count(); i++) { // the list is in groups, so its order isn't the file's
      await names.nth(i).evaluate((b) => b.click());
      const { id } = await selected(page);
      const p = info.parts.find((q) => q.id === id);
      seen.add(id);
      const card = page.locator('#side-detail');
      await expect(card.getByRole('heading', { name: p.label })).toBeAttached();
      await card.locator('details').evaluateAll((all) => all.forEach((d) => { d.open = true; }));
      const bad = await card.locator('.dims .top').evaluateAll((rows) => rows
        .filter((r) => r.scrollWidth > r.clientWidth || r.firstElementChild.clientWidth < 90 && r.firstElementChild.scrollHeight > 50)
        .map((r) => r.textContent));
      expect(bad, p.id).toEqual([]);
      await card.getByRole('button', { name: '‹ Parts' }).evaluate((b) => b.click());
    }
    expect([...seen].sort()).toEqual(info.parts.map((p) => p.id).sort());
  });

  test('a tap lights one copy and points the readouts at its set', async ({ page }, testInfo) => {
    await skipDrawing(page);
    await lookInside(page); // the solid covers would hide piston 5
    const lit = () => page.evaluate(() => window.explorer.model.parts.flatMap((p) => p.copies.filter((c) => c.material.emissiveIntensity > 0).map((c) => (c.set ? `${p.id}.${c.set}` : p.id))));
    const whose = () => page.locator('#focus').textContent();
    expect(await lit()).toEqual([]);
    await tap(page, await pointOn(page, 'piston.5'), isPhone(testInfo));
    expect(await lit()).toEqual(['piston.5']);
    await setOuter(page, 'clear');
    expect(await lit()).toEqual(['piston.5']);
    expect(await whose()).toBe(`${info.sets.label} 5`);
    expect(await page.evaluate(() => window.explorer.model.shownSet)).toBeNull(); // the rest stay on screen
    const card = page.locator('#side-detail');
    await card.getByRole('button', { name: 'Only this', exact: true }).click();
    expect(await visibleCopies(page)).toEqual(['piston.5']);
    await card.getByRole('button', { name: 'Show the rest' }).click();
    expect(await visibleCopies(page)).toHaveLength(copies.length);
    await card.getByRole('button', { name: `Hide all ${setIds.length}`, exact: true }).click();
    expect(await visible(page)).toEqual(info.parts.map((p) => p.id).filter((id) => id !== 'piston'));
    await card.getByRole('button', { name: `Show all ${setIds.length}`, exact: true }).click();
    // A part that serves every set leaves the readouts alone.
    await page.keyboard.press('Escape');
    if (isPhone(testInfo)) await page.getByRole('button', { name: 'Close parts' }).click();
    await setOuter(page, 'off');
    await tap(page, await pointOn(page, 'crank'), isPhone(testInfo));
    expect(await lit()).toEqual(['crank']);
    expect(await whose()).toBe(`${info.sets.label} 5`);
    await page.keyboard.press('Escape');
    // From the list, a row means every copy, until one set is picked.
    if (isPhone(testInfo) && !(await page.locator('#side').isVisible())) await openParts(page, testInfo);
    const row = page.locator('#groups li', { hasText: label('rod') }).locator('.name');
    await row.click();
    expect(await lit()).toEqual(setIds.map((s) => `rod.${s}`));
    await expect(card.locator('.whose')).toHaveText(`All ${setIds.length}`);
    await page.evaluate(() => document.querySelectorAll('#set-buttons button')[2].click()); // under the sheet on phones
    await expect(card.locator('.whose')).toHaveText(`${info.sets.label} 2`);
    expect(await lit()).toEqual(['rod.2']);
  });

  test('dragging turns the model and never selects', async ({ page }) => {
    await skipDrawing(page);
    await lookInside(page, 'clear');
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
    await skipDrawing(page);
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
    await skipDrawing(page);
    await lookInside(page, 'clear');
    const { x, y } = await pointOn(page, 'crank');
    await fingers(page, [['pointerdown', 1, x, y], ['pointermove', 1, x + 3, y + 3], ['pointerup', 1, x + 3, y + 3]]);
    expect(await selected(page)).toEqual({ id: 'crank', set: null });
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
    await skipDrawing(page);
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
    if (isPhone(testInfo)) await page.getByRole('button', { name: 'Close parts' }).click();
    await pickSet(page, `${info.sets.label} 6`);
    await openParts(page, testInfo);
    await page.getByRole('button', { name: `Show only ${label('retainer_intake')}`, exact: true }).click();
    if (isPhone(testInfo)) await page.getByRole('button', { name: 'Close parts' }).click();
    await page.getByRole('button', { name: 'Fit view' }).click();
    expect(await offscreen(page)).toEqual([]);
    await pointOn(page, 'retainer_intake.6');
    await pointOn(page, null);
  });

  const ids = (test) => info.parts.filter(test).map((p) => p.id);
  const [clears, solids, inside] = [ids((p) => p.outer === 'clear'), ids((p) => p.outer === 'solid'), ids((p) => !p.outer)];
  const fadedIn = (page) => page.evaluate(() => window.explorer.model.parts.filter((p) => p.copies.some((c) => c.materials.some((m) => m.opacity < 1))).map((p) => p.id));

  test('the page opens solid, and what surrounds the rest hides it', async ({ page }) => {
    await skipDrawing(page);
    for (const list of [clears, solids, inside]) expect(list.length).toBeGreaterThan(3);
    await expect(page.locator('#outer button')).toHaveText(Object.values(info.outer.choices));
    await expect(page.getByRole('group', { name: info.outer.label })).toBeVisible();

    expect(await outerNow(page)).toBe(info.outer.choices.solid); // how the page opens
    expect(await fadedIn(page)).toEqual([]);
    const whole = await reachable(page);
    expect(whole).toEqual(expect.arrayContaining(['block', 'head_driver', 'cover_driver']));
    expect(whole).not.toContain('piston');
  });

  test('what surrounds the rest can go clear, off and back to solid', async ({ page }, testInfo) => {
    await skipDrawing(page);
    await setOuter(page, 'clear');
    expect(await fadedIn(page)).toEqual(clears);
    const open = await reachable(page);
    expect(open).toEqual(expect.arrayContaining(['piston', 'crank', 'valve_intake', 'cover_driver'])); // straight through to the parts inside
    expect(open.filter((id) => clears.includes(id))).toEqual([]);
    await lookInside(page, 'clear');
    await tap(page, await pointOn(page, 'crank'), isPhone(testInfo));
    expect(await selected(page)).toEqual({ id: 'crank', set: null });
    await page.keyboard.press('Escape');
    await page.getByRole('button', { name: 'Close parts' }).click({ timeout: 500 }).catch(() => {}); // phones only

    await setOuter(page, 'off');
    expect(await visible(page)).toEqual(inside);
    await setOuter(page, 'solid');
    expect(await visible(page)).toEqual(info.parts.map((p) => p.id));
    expect(await fadedIn(page)).toEqual([]);
  });

  test('asking for something inside clears the way, and going back closes it', async ({ page }, testInfo) => {
    await skipDrawing(page);
    const { solid, clear, off } = info.outer.choices;
    await pickSet(page, `${info.sets.label} 3`);
    expect(await outerNow(page)).toBe(clear);
    await pickSet(page, 'All');
    expect(await outerNow(page)).toBe(solid);
    // If it was the user's own choice, it stays.
    for (const how of ['clear', 'off']) {
      await setOuter(page, how);
      await pickSet(page, `${info.sets.label} 5`);
      await pickSet(page, 'All');
      expect(await outerNow(page)).toBe({ clear, off }[how]);
    }
    await setOuter(page, 'solid');
    // From the list, only a part that is hidden inside does it.
    const choose = async (id) => {
      if (isPhone(testInfo) && !(await page.locator('#side').isVisible())) await openParts(page, testInfo);
      await page.locator('#groups li', { hasText: label(id) }).first().locator('.name').click();
      const now = await outerNow(page);
      await page.getByRole('button', { name: '‹ Parts' }).click();
      return now;
    };
    expect(await choose('block')).toBe(solid);
    expect(await choose('crank')).toBe(clear);
    // On its own, a part that would be clear is drawn solid.
    await page.getByRole('button', { name: `Show only ${label('block')}`, exact: true }).click();
    expect(await page.evaluate(() => window.explorer.model.part('block').copies[0].material.opacity)).toBe(1);
  });

  test('colors parts by the share of their dimensions that are sourced', async ({ page }, testInfo) => {
    await openParts(page, testInfo);
    await skipDrawing(page);
    const colors = () => page.evaluate(() => window.explorer.model.parts.map((p) => {
      const all = new Set(p.copies.map((c) => `#${c.material.color.getHexString()}`));
      return all.size === 1 ? [...all][0] : [...all];
    }));
    const swatch = (id) => page.locator('#groups li', { hasText: label(id) }).first().locator('.swatch').evaluate((el) => getComputedStyle(el).backgroundColor);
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
      if (!good && p.shade === 1) expect(scored[i]).toBe(info.confidence.estimated.color);
    }
    // A shaded part keeps the legend's hue in the list, and stands out from its neighbor in the view.
    const bright = (hex) => Math.max(...[1, 3, 5].map((k) => parseInt(hex.slice(k, k + 2), 16)));
    const at = (id) => scored[info.parts.findIndex((p) => p.id === id)];
    expect(info.parts.filter((p) => p.shade < 1).map((p) => p.id)).toEqual(['rings']);
    expect(await swatch('rings')).toBe('rgb(231, 102, 36)');
    expect(bright(at('rings'))).toBeLessThan(bright(at('piston')) * 0.8);
    expect(new Set(scored).size).toBeGreaterThan(4);
    await expect(page.locator('#legend')).toBeVisible();
    // Selecting must not change the hue, or the color would stop meaning what the legend says.
    await page.getByRole('button', { name: new RegExp(`^${label('piston')} ×`) }).click();
    expect((await colors())[info.parts.findIndex((p) => p.id === 'piston')]).toBe(scored[info.parts.findIndex((p) => p.id === 'piston')]);
    await page.getByRole('button', { name: '‹ Parts' }).click();
    await page.getByLabel('Color by confidence').uncheck();
    expect(await colors()).toEqual(own);
  });

  test('the chart follows the slider and scrubs', async ({ page }, testInfo) => {
    await skipDrawing(page);
    const chart = page.locator('.lines .plot');
    await chart.scrollIntoViewIfNeeded();
    const box = await chart.boundingBox();
    const cursor = () => page.locator('.lines .cursor').getAttribute('x1').then(Number);
    await setSlider(page, '#cycle', 0);
    const left = await cursor();
    await setSlider(page, '#cycle', 720);
    const right = await cursor();
    await setSlider(page, '#cycle', 480);
    expect(await cursor()).toBeCloseTo(left + ((right - left) * 480) / 720, 1);
    await tap(page, { x: box.x + left + ((right - left) * 245) / 720, y: box.y + box.height / 2 }, isPhone(testInfo));
    expect(Math.abs((await page.evaluate(() => window.explorer.model.position)) - 245)).toBeLessThanOrEqual(2);
    await expect(page.locator('.lines .line')).toHaveCount(info.channels.filter((c) => c.chart).length);
    // Each curve peaks where that valve really is fully open, in whichever set is picked.
    for (const set of [null, '8', '3']) {
      if (set) await pickSet(page, `${info.sets.label} ${set}`);
      const lines = await page.locator('.lines .line').evaluateAll((all) => all.map((l) => l.getAttribute('d').slice(1).split('L').map((p) => p.split(' ').map(Number))));
      info.channels.filter((c) => c.chart).forEach((c, i) => {
        const [x] = lines[i].reduce((best, p) => (p[1] < best[1] ? p : best));
        const peak = (c.values.indexOf(Math.max(...c.values)) + shift(set ?? setIds[0])) % period;
        expect(Math.abs(((x - left) / (right - left)) * period - peak), `${c.id} of ${set}`).toBeLessThan(6);
      });
    }
    await pickSet(page, `${info.sets.label} ${setIds[0]}`);
    if (!isPhone(testInfo)) {
      await page.mouse.move(box.x + left + ((right - left) * 480) / 720, box.y + 60);
      const at = parseInt(await page.locator('.lines .tip div').first().textContent(), 10);
      expect(Math.abs(at - 480)).toBeLessThanOrEqual(2); // a pixel is about two degrees wide
      for (const c of info.channels.filter((c) => c.chart)) await expect(page.locator('.lines .tip')).toContainText(c.values[at].toFixed(c.decimals));
    }
  });

  test('the order chart shows every set in turn, and scrubs', async ({ page }, testInfo) => {
    await skipDrawing(page);
    const strips = page.locator('.strips');
    const tabs = page.locator('.tabs');
    if (testInfo.project.name === 'iphone-webkit') {
      await expect(strips).toBeHidden(); // one chart at a time on an upright phone
      await tabs.getByRole('button', { name: info.cycle.order_label }).click();
      await expect(page.locator('.lines')).toBeHidden();
    } else await expect(tabs).toBeHidden();
    const plot = strips.locator('.plot');
    await plot.scrollIntoViewIfNeeded();
    await expect(plot).toBeVisible();
    const order = [...setIds].sort((a, b) => shift(a) - shift(b));
    expect(order.join('-')).toBe('1-8-7-2-6-5-4-3');
    await expect(strips.locator('text')).toHaveText(order);
    await expect(strips.locator('.strip-key span')).toHaveText(phases.map((p) => p.label));

    // Read each row back from its colors, and compare with the file at many angles.
    const { rows, x0, x1, pitch } = await plot.evaluate((node) => {
      const spans = [...node.querySelectorAll('.span')].map((r) => ({ y: r.y.baseVal.value, from: r.x.baseVal.value, to: r.x.baseVal.value + r.width.baseVal.value, fill: r.getAttribute('fill') }));
      const ys = [...new Set(spans.map((s) => s.y))].sort((a, b) => a - b);
      return { rows: ys.map((y) => spans.filter((s) => s.y === y)), x0: Math.min(...spans.map((s) => s.from)) - 1, x1: Math.max(...spans.map((s) => s.to)) + 1, pitch: ys[1] - ys[0] };
    });
    expect(rows).toHaveLength(setIds.length);
    expect(pitch).toBeGreaterThanOrEqual(9); // tall enough to read the numbers
    for (let at = 15; at < period; at += 30) {
      order.forEach((set, i) => {
        const x = x0 + ((x1 - x0) * at) / period;
        const span = rows[i].filter((s) => x >= s.from && x <= s.to);
        expect(span.map((s) => s.fill), `${set} at ${at}`).toEqual([phases.find((p) => p.label === phaseOf(set, at)).color]);
      });
    }

    const box = await plot.boundingBox();
    await tap(page, { x: box.x + x0 + ((x1 - x0) * 405) / period, y: box.y + box.height / 2 }, isPhone(testInfo));
    expect(Math.abs((await page.evaluate(() => window.explorer.model.position)) - 405)).toBeLessThanOrEqual(2);
    const cursor = Number(await plot.locator('.cursor').getAttribute('x1'));
    expect(cursor).toBeCloseTo(x0 + ((x1 - x0) * (await page.evaluate(() => window.explorer.model.position))) / period, 0);
    await expect(strips.locator('text.focus')).toHaveText(setIds[0]);
    await pickSet(page, `${info.sets.label} 7`);
    await expect(strips.locator('text.focus')).toHaveText('7');
    if (!isPhone(testInfo)) {
      await page.mouse.move(box.x + x0 + ((x1 - x0) * 100) / period, box.y + 2 + pitch * 1.5);
      await expect(strips.locator('.tip')).toContainText(`${info.sets.label} ${order[1]} ${phaseOf(order[1], 100)}`);
    }
  });

  test('phone sheet opens, closes and keeps targets big enough', async ({ page }, testInfo) => {
    test.skip(!isPhone(testInfo), 'phones only');
    const side = page.locator('#side');
    await expect(side).toBeHidden();
    await openParts(page, testInfo);
    await expect(side).toBeVisible();
    await page.waitForTimeout(300);
    await expect(page.locator('#set-buttons button')).toHaveCount(setIds.length + 1);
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
    await skipDrawing(page);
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
  await expect(page.locator('#sets')).toBeHidden(); // nothing repeats, so there is nothing to pick
  expect(await page.evaluate(() => window.explorer.model.parts.some((p) => p.copies.some((c) => c.glow)))).toBe(false); // and nothing lights up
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

test('runs a made-up assembly with repeated sets', async ({ page }, testInfo) => {
  const problems = watch(page, SITE);
  await page.route('**/models/index.json', (r) => r.fulfill({ json: { default: 'rig', models: [{ id: 'rig', file: 'rig.glb' }] } }));
  await page.route('**/models/rig.glb', (r) => r.fulfill({ body: rig.glb({ sets: true }), contentType: 'model/gltf-binary' }));
  await open(page);
  await expect(page.locator('#set-buttons button')).toHaveText(['All', 'east', 'west']);
  await expect(page.locator('#sets-label')).toHaveText('Lane');
  // West runs half a cycle late, and stands turned round on the far side of the plate.
  for (const [at, east, west] of [[0, 0, 3], [25, 1.5, 1.5], [50, 3, 0]]) {
    await setSlider(page, '#cycle', at);
    const shown = await positions(page);
    expect(shown['slider.east'], `east at ${at}`).toEqual([east, 1, 2].map((v) => expect.closeTo(v, 5)));
    expect(shown['slider.west'], `west at ${at}`).toEqual([-west, 1, -2].map((v) => expect.closeTo(v, 5)));
  }
  // Each glows above its own slider for the first fifth of its own cycle, and follows it.
  for (const [at, name, spot] of [[10, 'slider.east', [0.6, 1.5, 2]], [60, 'slider.west', [-0.6, 1.5, -2]]]) {
    await setSlider(page, '#cycle', at);
    const lit = await glows(page);
    expect(Object.keys(lit)).toEqual([name]);
    expect(lit[name]).toEqual({ strength: expect.closeTo(0.5, 5), at: spot.map((v) => expect.closeTo(v, 5)), wide: expect.closeTo(0.3, 5) });
  }
  await setSlider(page, '#cycle', 20);
  expect(await glows(page)).toEqual({});
  await setSlider(page, '#cycle', 10);
  await expect(page.locator('#readouts')).toContainText('Lane eastOut');
  await expect(page.locator('#readouts')).toContainText('Travel0.6 mm');
  await page.locator('#set-buttons').getByRole('button', { name: 'Lane west' }).click();
  expect((await visibleCopies(page)).sort()).toEqual(['base', 'slider.west']);
  await expect(page.locator('#readouts')).toContainText('Lane westBack');
  await expect(page.locator('#readouts')).toContainText('Travel2.4 mm');
  await expect(page.locator('.strips text')).toHaveText(['east', 'west']);
  await tap(page, await pointOn(page, 'slider.west'), isPhone(testInfo));
  await expect(page.locator('#side-detail')).toContainText('Sliding blockLane west');
  expect(problems).toEqual([]);
});

test('the offline file works on its own, with no server or network', async ({ page, context }, testInfo) => {
  const file = pathToFileURL(join(ROOT, 'dist/offline.html')).href;
  const problems = watch(page, file);
  await context.setOffline(true);
  await open(page, file);
  await setSlider(page, '#cycle', 480);
  const shown = await positions(page);
  for (const [id, set] of copies) filePosition(id, set, 480).forEach((v, k) => expect(Math.abs(shown[nameOf(id, set)][k] - v)).toBeLessThan(3e-6));
  await expect(page.locator('#set-buttons button')).toHaveCount(setIds.length + 1);
  if (testInfo.project.name === 'iphone-webkit') await page.locator('.tabs').getByRole('button', { name: info.cycle.order_label }).click();
  await expect(page.locator('.strips .span')).not.toHaveCount(0);
  await pickSet(page, `${info.sets.label} 4`);
  expect((await visibleCopies(page)).filter((name) => name.includes('.')).every((name) => name.endsWith('.4'))).toBe(true);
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
    const names = [info.assembly.title, ...info.parts.flatMap((p) => [p.id, p.label, p.group]), ...info.channels.flatMap((c) => [c.id, c.label, c.chart ?? '']), ...info.cycle.phases.map((p) => p.label), info.cycle.label, info.cycle.order_label, info.sets.label];
    const common = new Set(['and', 'its', 'from', 'live', 'angle', 'reference', 'surface', 'ratio', 'power', 'assembly', 'throw', 'order', 'side']); // throw is also JavaScript
    const words = [...new Set(names.flatMap((n) => n.toLowerCase().split(/[^a-z0-9]+/)))].filter((w) => w.length > 2 && !common.has(w));
    expect(words).toEqual(expect.arrayContaining(['ls6', 'crank', 'piston', 'rocker', 'intake', 'lift', 'cylinder', 'firing']));
    const sources = [join(ROOT, 'viewer/index.html'), ...readdirSync(join(ROOT, 'viewer/src')).map((f) => join(ROOT, 'viewer/src', f))];
    // Splits camAngle into cam and angle, so names inside identifiers count but "camera" does not.
    const split = (text) => new Set(text.replace(/([a-z0-9])([A-Z])/g, '$1 $2').toLowerCase().split(/[^a-z0-9]+/));
    expect([...split('const camAngle = pistons[0]')]).toEqual(expect.arrayContaining(['cam', 'pistons']));
    // HTML, CSS and JavaScript have words of their own that also name parts. Only these exact uses are skipped.
    const syntax = /<\/?(head|main|body)\b|^( *|html, )body \{|\/src\/main\.js|viewport-fit=cover|display: (inline-)?block|touch-action: pan-y|\.toLowerCase\(|\.filter\(/gm;
    expect([...split('<head> head display: block; block'.replace(syntax, ' '))]).toEqual(expect.arrayContaining(['head', 'block']));
    expect([...split('<body> .filter( touch-action: pan-y'.replace(syntax, ' '))]).toEqual(['']);
    expect([...split('body filter pan'.replace(syntax, ' '))]).toEqual(['body', 'filter', 'pan']);
    const found = sources.flatMap((path) => {
      const used = split(readFileSync(path, 'utf8').replace(syntax, ' '));
      return words.filter((w) => used.has(w) || used.has(`${w}s`)).map((w) => `${path}: ${w}`);
    });
    expect(found).toEqual([]);
  });
});
