import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { copies, drawAgain, glows, info, nameOf, offscreen, open, pickSet, pointOn, selected, setOuter, setSlider, skipDrawing, visibleCopies, watch } from './helpers.js';
import * as rig from './two-parts.js';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const packed = JSON.parse(readFileSync(join(ROOT, 'viewer/public/models/ls6.lessons.json'), 'utf8'));
const lesson = packed.lessons.find((l) => l.id === 'fires-next');
const four = packed.lessons.find((l) => l.id === 'four-stroke');
const cam = packed.lessons.find((l) => l.id === 'camshaft');
const oil = packed.lessons.find((l) => l.id === 'oil-pump');
const { period, phases } = info.cycle;
const index = (id) => lesson.steps.findIndex((s) => s.id === id);
const outer = info.parts.filter((p) => p.outer).map((p) => p.id);
const setName = (set) => `${info.sets.label} ${set}`;
const own = (set, at) => (at - info.sets.items.find((s) => s.id === set).shift + period) % period;
const phaseOf = (set, at) => phases.find((p) => own(set, at) >= p.from && own(set, at) < p.to).label;
const shown = (channel, set, at) => `${channel.values[channel.shared ? at : own(set, at)].toFixed(channel.decimals).replace(/^-(0(\.0+)?)$/, '$1')}${channel.unit === '°' ? '°' : ` ${channel.unit}`}`;

const card = (page) => page.locator('#side-learn');
const button = (page, name) => card(page).getByRole('button', { name, exact: true });
const position = (page) => page.evaluate(() => window.explorer.model.position);
const detail = (page) => page.locator('#side-detail');
/** Open a part's card from the list, wherever the list is. */
const pick = (page, id) => page.locator('#groups .name').nth(info.parts.map((p) => p.group).filter((g, i, all) => all.indexOf(g) === i).flatMap((g) => info.parts.filter((p) => p.group === g)).findIndex((p) => p.id === id)).evaluate((b) => b.click());
const tab = (page, name) => page.locator('#side-tabs').getByRole('button', { name }).click();

async function begin(page, title = lesson.title) {
  await tab(page, 'Learn');
  await card(page).getByRole('button', { name: title }).click();
}
async function goTo(page, id, { title, steps } = lesson) {
  await begin(page, title);
  const to = steps.findIndex((s) => s.id === id);
  for (let i = 0; i < to; i++) await button(page, 'Next').click();
  await expect(card(page).locator('h2')).toHaveText(steps[to].title);
}
/** Do everything a step has to offer, so its card is as long as it gets. */
async function doAll(page, step) {
  for (const { say } of step.layers ?? []) await button(page, say).click();
  if (step.ask) await button(page, step.ask.choices.reduce((a, b) => (b.reply.length > a.reply.length ? b : a)).say).click();
  for (const { at } of step.places?.items ?? []) await setSlider(page, '#cycle', at[0]);
  for (let i = 1; i <= (step.turn ? step.turn.times ?? 1 : 0); i++) {
    await setSlider(page, '#cycle', (step.at + 1) % period); // away from the end, if it is where it began
    await setSlider(page, '#cycle', (step.at + step.turn.by * i) % period);
  }
  if (step.next) await button(page, 'Show me').click();
  if (step.pairs) await card(page).locator('.pairs button').first().click();
}
/** Wait until neither the camera nor the crank is moving by itself. */
const settled = (page) => page.waitForFunction(() => !window.explorer.stage.flight && !window.explorer.stage.tipping && !window.explorer.playback.playing);

/** Every part that a label lies over. */
const underLabels = (page) => page.evaluate(async () => {
  await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
  const hits = [];
  for (const box of document.querySelectorAll('#labels span')) {
    const { left, right, top, bottom } = box.getBoundingClientRect();
    for (let x = left; x <= right; x += (right - left) / 12) for (const y of [top, (top + bottom) / 2, bottom]) hits.push(window.explorer.partAt(x, y)?.id);
  }
  return [...new Set(hits.filter(Boolean))];
});

/** Everything a lesson could disturb: the picture, the camera, playback and what the controls say. */
const everything = (page) => page.evaluate(() => {
  const { model, stage, playback } = window.explorer;
  const { hidden, ...picture } = model.capture();
  const { target, away, lens, aspect } = stage.capture();
  const round = (v) => Number(v.toFixed(6));
  const text = (id) => document.getElementById(id).innerText;
  return {
    picture, hidden: [...hidden].sort(), playback: playback.capture(),
    camera: [...target.toArray(), ...away.toArray(), lens, aspect].map(round),
    size: [stage.wide, stage.high], stands: model.root.quaternion.toArray().map(round),
    controls: ['cycle', 'explode', 'speed'].map((id) => document.getElementById(id).value),
    checks: [...document.querySelectorAll('#side-list input')].map((i) => [i.checked, i.indeterminate]),
    pressed: [...document.querySelectorAll('#outer button, #set-buttons button')].map((b) => [b.getAttribute('aria-pressed'), b.className]),
    said: ['cycle-value', 'explode-value', 'readouts', 'sets', 'outer'].map(text),
    fit: document.getElementById('fit').offsetHeight > 0,
    glows: model.parts.flatMap((p) => p.copies.map((c) => c.glow?.visible ?? null)),
    colors: model.parts.flatMap((p) => p.copies.map((c) => [c.material.color.getHex(), c.material.opacity])),
  };
});

test.describe('on a computer', () => {
  test.beforeEach(async ({ page, baseURL }, testInfo) => {
    test.skip(testInfo.project.name !== 'desktop-chromium', 'phones have their own tests below');
    page.problems = watch(page, baseURL);
    page.lessonRequests = [];
    page.on('request', (r) => r.url().includes('lessons') && page.lessonRequests.push(r.url()));
    await open(page);
  });
  test.afterEach(({ page }) => expect(page.problems ?? []).toEqual([]));

  test('nothing is fetched until someone opens the lessons, and then only once', async ({ page }) => {
    await skipDrawing(page);
    await expect(page.locator('#side-list')).toBeVisible(); // the page still opens on the parts
    await expect(page.locator('#labels span')).toHaveCount(0);
    await page.locator('#play').click();
    await page.mouse.click(300, 300);
    await page.keyboard.press('Escape');
    expect(page.lessonRequests).toEqual([]);
    await tab(page, 'Learn');
    await expect(card(page).getByRole('button')).toHaveText(packed.lessons.map((l) => l.title + l.about));
    expect(await page.evaluate(() => window.explorer.playback.playing)).toBe(true); // looking at the list disturbs nothing
    await tab(page, 'Parts');
    await tab(page, 'Learn');
    expect(page.lessonRequests).toHaveLength(1);
  });

  for (const lesson of packed.lessons) test(`every step shows its own scene, values and labels: ${lesson.id}`, async ({ page }) => {
    await skipDrawing(page);
    await page.emulateMedia({ reducedMotion: 'reduce' }); // so nothing turns by itself
    await begin(page, lesson.title);
    for (const [i, step] of lesson.steps.entries()) {
      await expect(card(page).locator('h2')).toHaveText(step.title);
      await expect(card(page).locator('h2')).toBeFocused();
      await expect(card(page)).toContainText(step.text);
      await expect(card(page)).toContainText(`${i + 1} of ${lesson.steps.length}`);
      expect(await position(page)).toBe(step.at);
      const want = copies.filter(([id, set]) => (step.parts?.includes(id) ?? true) && (!set || step.sets.includes(set)));
      expect((await visibleCopies(page)).sort()).toEqual(want.map(([id, set]) => nameOf(id, set)).sort());
      const { compare = [], column } = step;
      const labels = [...(step.labels ?? []), ...(column ? [lesson.column.label].flat().map((say) => ({ say })) : [])];
      const rows = compare.map((id) => {
        const channel = info.channels.find((c) => c.id === id);
        const sets = channel?.shared ? [null] : step.sets; // one value for both
        return [channel?.label ?? lesson.phase, ...sets.map((set) => (channel ? shown(channel, set, step.at) : phaseOf(set, step.at)))].join('');
      });
      await expect(page.locator('#data thead th')).toHaveText(rows.length ? step.sets.map(setName) : []);
      await expect(page.locator('#data tbody tr')).toHaveText(rows);
      await expect(page.locator('#labels span')).toHaveText(labels.map((l) => new RegExp(`^${(l.say ?? setName(l.set)).replace(/[()]/g, '\\$&')}.?$`)));
      expect(await page.evaluate(() => window.explorer.stage.panes)).toEqual(step.apart ? step.sets : null);
      await expect(page.locator('#restore')).toBeHidden();
      if (i < lesson.steps.length - 1) await button(page, 'Next').click();
    }
  });

  test('nothing gives the answer away before it is asked for', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'predict');
    const { ask, compare, at } = lesson.steps[index('predict')];
    const secrets = [...phases.map((p) => p.label), info.cycle.order_label, ...info.channels.filter((c) => !compare.includes(c.id)).map((c) => c.label)];
    // The part before the question is settled, all the way round from the start of the cycle.
    for (const angle of [0, 90, 200, at, ask.settles - 1]) {
      await setSlider(page, '#cycle', 0); // so no jump here passes the answer
      await setSlider(page, '#cycle', angle);
      const text = await page.evaluate(() => document.documentElement.innerText + [...document.querySelectorAll('[aria-label], [title]')].filter((e) => e.checkVisibility()).map((e) => e.getAttribute('aria-label') + e.title).join());
      expect(secrets.filter((s) => text.includes(s)), `at ${angle}`).toEqual([]);
      expect(await glows(page), `at ${angle}`).toEqual({});
    }
    await expect(page.locator('#data')).toContainText(ask.hidden);
    await expect(card(page).locator('.reply')).toHaveText('');
    // Turning on past it shows what happens, and counts as finding out.
    await setSlider(page, '#cycle', ask.settles);
    await expect(card(page).locator('.reply')).toHaveText(ask.found);
    expect(Object.keys(await glows(page))).toEqual(['plug.6']);
    await expect(page.locator('#data')).not.toContainText(ask.hidden);
  });

  test('every answer gets its reply, and any can be tried', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'predict');
    const { ask, at } = lesson.steps[index('predict')];
    await button(page, 'Hint').click();
    await expect(card(page).locator('.hint')).toHaveText(ask.hint);
    for (const choice of ask.choices) {
      await button(page, choice.say).click();
      await expect(card(page).locator('.reply')).toHaveText(choice.reply);
      await expect(card(page).locator('.choices [aria-pressed=true]')).toHaveText(choice.say);
    }
    await expect(card(page).locator('.hint')).toHaveText('');
    await expect(page.locator('#data tbody th')).toHaveText(ask.after.compare.map((id) => info.channels.find((c) => c.id === id)?.label ?? lesson.phase));
    expect(await page.evaluate(() => window.explorer.model.lit)).toEqual(ask.after.lit);
    expect(await position(page)).toBe(at);
    // Coming back asks again. "Show me" picks the right one.
    await button(page, 'Back').click();
    await button(page, 'Next').click();
    await expect(card(page).locator('.reply')).toHaveText('');
    await button(page, 'Show me').click();
    await expect(card(page).locator('.choices [aria-pressed=true]')).toHaveText(ask.choices.find((c) => c.right).say);
  });

  test('a guided turn stops exactly where it should, and can be paused and replayed', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'turn');
    const { at, turn } = lesson.steps[index('turn')];
    expect(await position(page)).toBe(at); // it waits to be asked
    await expect(page.locator('#speed')).toBeEnabled();
    await button(page, turn.say).click();
    await expect(page.locator('#speed')).toBeDisabled();
    await expect.poll(() => position(page)).toBeGreaterThan(at + 20);
    await page.locator('#play').click();
    const paused = await position(page);
    await page.waitForTimeout(200);
    expect(await position(page)).toBe(paused);
    await expect(card(page).locator('.then')).toHaveText('');
    await page.locator('#play').click();
    await settled(page);
    expect(await position(page)).toBe((at + turn.by) % period);
    await expect(card(page).locator('.then')).toHaveText(turn.then);
    await expect(page.locator('#restore')).toBeHidden(); // the end of the turn is part of the step
    await expect(page.locator('#data tbody tr').first()).toHaveText([lesson.phase, ...['1', '6'].map((s) => phaseOf(s, at + turn.by))].join(''));
    await button(page, 'Replay').click();
    await expect(card(page).locator('.then')).toHaveText('');
    await expect.poll(() => position(page)).toBeLessThan(at + 60);
    // Taking hold of the slider ends it there.
    await setSlider(page, '#cycle', 200);
    await page.waitForTimeout(200);
    expect(await position(page)).toBe(200);
    await page.locator('#restore').click();
    expect(await position(page)).toBe(at);
    await expect(card(page).locator('.then')).toHaveText('');
  });

  test('a turn whose last frames fall a rounding error short of the end still counts as done', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'turn');
    await settled(page);
    const { at, turn } = lesson.steps[index('turn')];
    await page.evaluate(() => {
      const { lesson, playback } = window.explorer;
      lesson.run();
      playback.turn.seconds = 0.8;
      const now = performance.now();
      for (let i = 1; i < 10; i++) playback.step(now + 1000 * i); // a tenth of a second each, and eight of those add up to 0.7999999999999999
    });
    expect(await position(page)).toBe((at + turn.by) % period);
    await expect(card(page).locator('.then')).toHaveText(turn.then);
  });

  test('the answer plays by itself when the step is reached, and lights the plug', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'watch');
    const { at, turn } = lesson.steps[index('watch')];
    await expect.poll(() => position(page)).toBeGreaterThan(at);
    await settled(page);
    expect(await position(page)).toBe(at + turn.by);
    expect(await glows(page)).toEqual({ 'plug.6': expect.objectContaining({ strength: 1 }) });
    // Going back to it from later on does not start it again.
    await button(page, 'Next').click();
    await button(page, 'Back').click();
    await page.waitForTimeout(900);
    expect(await position(page)).toBe(at);
  });

  test('flipping between the two turns changes only the valves', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'two-tops');
    const heights = () => page.evaluate(() => {
      const { model } = window.explorer;
      model.root.updateMatrixWorld(true);
      return Object.fromEntries(['piston', 'valve_exhaust'].map((id) => [id, model.part(id).copies.filter((c) => ['1', '6'].includes(c.set)).map((c) => c.node.matrixWorld.elements.slice(12, 15).map((v) => Number(v.toFixed(5))))]));
    });
    await button(page, '660°').click();
    await expect(button(page, '660°')).toHaveAttribute('aria-pressed', 'true');
    const second = await heights();
    await button(page, '300°').click();
    await expect(button(page, '660°')).toHaveAttribute('aria-pressed', 'false');
    const first = await heights();
    expect(second.piston).toEqual(first.piston);
    for (const i of [0, 1]) expect(second.valve_exhaust[i]).not.toEqual(first.valve_exhaust[i]);
    await expect(page.locator('#restore')).toBeHidden();
  });

  for (const lesson of packed.lessons) test(`ending from any step puts back a view changed in every way: ${lesson.id}`, async ({ page }) => {
    await skipDrawing(page);
    await setSlider(page, '#cycle', 123);
    await pickSet(page, setName('4'));
    await setOuter(page, 'clear');
    await setSlider(page, '#explode', 40);
    await page.locator('#speed').selectOption('2');
    await page.locator('#by-confidence').check();
    for (const id of ['piston', 'cam']) await page.getByRole('checkbox', { name: `Show ${info.parts.find((p) => p.id === id).label}`, exact: true }).uncheck();
    await page.evaluate(() => (window.explorer.controls.enableDamping = false)); // so the view is final once let go
    await page.mouse.move(400, 250);
    await page.mouse.down();
    await page.mouse.move(520, 300, { steps: 4 });
    await page.mouse.up();
    await page.mouse.wheel(0, -240);
    const before = await everything(page);
    expect(before.hidden).toEqual(['cam', 'piston']);
    for (let last = 0; last < lesson.steps.length; last++) {
      await begin(page, lesson.title);
      for (let i = 0; i < last; i++) await button(page, 'Next').click();
      expect((await everything(page)).picture).not.toEqual(before.picture);
      await button(page, 'End lesson').click();
      expect(await everything(page), `after step ${last + 1}`).toEqual(before);
      await expect(card(page).getByRole('button', { name: lesson.title })).toBeFocused();
    }
  });

  test('ending carries on playing if it was, and Finish and pausing put things back too', async ({ page }) => {
    await skipDrawing(page);
    await setSlider(page, '#cycle', 40);
    await page.locator('#play').click();
    await begin(page);
    await expect(page.locator('#play')).toHaveText('Play');
    await button(page, 'End lesson').click();
    await expect(page.locator('#play')).toHaveText('Pause');
    await page.locator('#play').click();
    const before = await everything(page);

    await goTo(page, lesson.steps.at(-1).id);
    await button(page, 'Start again').click();
    await expect(card(page).locator('h2')).toHaveText(lesson.steps[0].title);
    for (let i = 1; i < lesson.steps.length; i++) await button(page, 'Next').click();
    await button(page, 'Finish').click();
    expect(await everything(page)).toEqual(before);

    await goTo(page, 'watch'); // left while the crank is turning
    await tab(page, 'Parts');
    await page.locator('#end').click();
    await expect(page.locator('#paused')).toBeHidden();
    await expect(page.locator('#side-tabs [value=list]')).toBeFocused();
    expect(await everything(page)).toEqual(before);
  });

  test('a paused lesson gives every control back and resumes where it was', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'predict');
    await settled(page);
    const scene = await everything(page);
    await tab(page, 'Parts');
    for (const id of ['sets', 'explode', 'charts', 'readouts', 'fit', 'outer']) await expect(page.locator(`#${id}`)).toBeVisible();
    await expect(page.locator('#labels span')).toHaveCount(0);
    await expect(page.locator('#paused')).toBeVisible();
    await expect(page.locator('#set-buttons [aria-pressed=true]')).toHaveText(['1', '6']);
    await settled(page);
    expect((await offscreen(page)).filter((name) => !name.startsWith('crank'))).toEqual([]);
    // Change nearly everything, and turn past the answer without being asked.
    await page.locator('#set-buttons').getByRole('button', { name: 'All' }).click();
    await setOuter(page, 'solid');
    await setSlider(page, '#explode', 60);
    await setSlider(page, '#cycle', 500);
    await page.locator('#resume').click();
    await settled(page);
    expect(await everything(page)).toEqual(scene);
    await expect(card(page).locator('.reply')).toHaveText(''); // still a question
    // The Learn tab resumes as well.
    await tab(page, 'Parts');
    await tab(page, 'Learn');
    await expect(card(page).locator('h2')).toHaveText(lesson.steps[index('predict')].title);
  });

  test('exploring from the last step keeps the picture', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'pattern');
    await setSlider(page, '#cycle', 660);
    await card(page).getByRole('button', { name: `${setName('8')} and ${setName('5')}` }).click();
    const seen = await visibleCopies(page);
    await button(page, 'Explore from here').click();
    await expect(page.locator('#side-list')).toBeVisible();
    await expect(page.locator('#side-tabs [value=list]')).toBeFocused();
    await expect(page.locator('#paused')).toBeHidden();
    await expect(page.locator('#sets')).toBeVisible();
    await settled(page);
    expect(await position(page)).toBe(660);
    expect(await visibleCopies(page)).toEqual(seen);
    expect((await everything(page)).picture).toMatchObject({ lit: null, litSets: null, marks: null, quiet: false, focus: '8' });
    expect(await page.evaluate(() => window.explorer.camera.fov)).toBe(35);
    // The next lesson starts from this view, not the one before it.
    const before = await everything(page);
    await begin(page);
    await button(page, 'End lesson').click();
    expect(await everything(page)).toEqual(before);
  });

  for (const lesson of packed.lessons) test(`going back and forth twice gives the same scenes: ${lesson.id}`, async ({ page }) => {
    await skipDrawing(page);
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await begin(page, lesson.title);
    await expect(button(page, 'Back')).toBeDisabled();
    const seen = new Map();
    const { length } = lesson.steps;
    const there = [...Array(length).keys()];
    for (const i of [...there, ...there.slice(0, -1).reverse(), ...there.slice(1), ...there.slice(0, -1).reverse()]) {
      const now = Number((await card(page).locator('.steps span').innerText()).split(' ')[0]) - 1;
      if (i !== now) await button(page, i > now ? 'Next' : 'Back').click();
      const scene = await everything(page);
      expect(scene, `step ${i + 1}`).toEqual(seen.get(i) ?? scene);
      seen.set(i, scene);
      await setSlider(page, '#cycle', 77); // left untidy each time
    }
    expect(seen.size).toBe(length);
  });

  test('looking around is always possible, and Restore view goes back', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'predict');
    // Straight away, while the camera is still on its way.
    await page.mouse.move(400, 250);
    await page.mouse.down();
    expect(await page.evaluate(() => window.explorer.stage.flight)).toBeNull();
    await page.mouse.move(500, 300, { steps: 4 });
    await page.mouse.up();
    await expect(page.locator('#restore')).toBeVisible();
    await page.locator('#restore').click();
    await expect(card(page).locator('h2')).toBeFocused();
    await settled(page);
    await expect(page.locator('#restore')).toBeHidden();
    await setSlider(page, '#cycle', 310);
    await expect(page.locator('#restore')).toBeVisible();
    await setSlider(page, '#cycle', 300);
    await expect(page.locator('#restore')).toBeHidden();
    await expect(card(page).locator('.reply')).toHaveText('');
  });

  test('a part opens its card in a lesson and leads back to it', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'predict');
    await settled(page);
    const { x, y } = await pointOn(page, 'piston.6');
    await page.mouse.click(x, y);
    await expect(page.locator('#side-detail')).toContainText(`${info.parts.find((p) => p.id === 'piston').label}${setName('6')}`);
    await page.getByRole('button', { name: '‹ Back to lesson' }).click();
    await expect(card(page).locator('h2')).toBeFocused();
    await expect(page.locator('#restore')).toBeHidden();
    await expect(card(page).locator('.reply')).toHaveText('');
  });

  test('a whole lesson works from the keyboard', async ({ page }) => {
    await skipDrawing(page);
    await tab(page, 'Learn');
    await expect(card(page).getByRole('button')).toHaveCount(packed.lessons.length);
    const press = async (name) => {
      for (let i = 0; i < 12; i++) {
        await page.keyboard.press('Tab');
        const text = await page.evaluate(() => document.activeElement.textContent);
        if (text === name || (name === lesson.title && text.startsWith(name))) return page.keyboard.press('Enter');
      }
      throw new Error(`could not reach ${name}`);
    };
    await press(lesson.title);
    await press('Next');
    await press('Side by side');
    expect(await page.evaluate(() => window.explorer.stage.panes)).toEqual(['1', '6']);
    await press(lesson.steps[1].ask.choices[1].say);
    await expect(card(page).locator('.reply')).toHaveText(lesson.steps[1].ask.choices[1].reply);
    await press('Next');
    await page.keyboard.press('Space'); // the focus is on the heading, so this pauses the turn
    await expect(page.locator('#play')).toHaveText('Play');
    await press('Next');
    await press(lesson.steps[3].turn.say);
    await press('Next');
    await press('Go deeper');
    await expect(card(page).locator('details p').first()).toBeVisible();
    await press('Next');
    await press('Next');
    await press(lesson.steps[6].next.say);
    await settled(page);
    await expect(card(page).locator('.slots li').first()).toHaveText('1');
    await press('Next');
    await press('16'); // the first pair, one above the other
    await expect(card(page).locator('.pairs [aria-pressed=true]')).toHaveText('16');
    await press('Finish');
    await expect(card(page).getByRole('button', { name: lesson.title })).toBeFocused();
  });

  test('with reduced motion nothing moves until asked', async ({ page }) => {
    await skipDrawing(page);
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await goTo(page, 'watch');
    expect(await page.evaluate(() => window.explorer.stage.flight)).toBeNull();
    await page.waitForTimeout(900);
    expect(await position(page)).toBe(300);
    await button(page, 'Watch it happen').click();
    await settled(page);
    expect(await position(page)).toBe(360);
  });

  for (const lesson of packed.lessons) for (const [width, height] of [[1366, 768], [1440, 900], [1920, 1080]]) {
    test(`every step fits a ${width} by ${height} window: ${lesson.id}`, async ({ page }) => {
      await skipDrawing(page);
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await page.setViewportSize({ width, height });
      const explore = await page.locator('#stage').evaluate((e) => e.clientHeight);
      await begin(page, lesson.title);
      const high = await page.locator('#stage').evaluate((e) => e.clientHeight);
      expect(high).toBeGreaterThan(explore * 1.1); // the view gets the room
      for (const [i, step] of lesson.steps.entries()) {
        await doAll(page, step);
        const look = { ...step, ...step.layers?.at(-1), ...step.ask?.after };
        const named = step.pairs ? 2 : step.places && step.names ? 1 : (look.labels?.length ?? 0) + (look.column ? [lesson.column.label].flat().length : 0);
        const fits = await page.evaluate(async () => {
          await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))); // drawn at least once
          const boxes = [...document.querySelectorAll('#labels span')].map((e) => e.getBoundingClientRect());
          const [side, panel, view] = ['side', 'panel', 'stage'].map((id) => document.getElementById(id));
          const room = view.getBoundingClientRect();
          const title = document.getElementById('subtitle').getBoundingClientRect();
          const meet = (a, b) => a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom;
          return {
            card: side.scrollHeight <= side.clientHeight, controls: panel.scrollHeight <= panel.clientHeight,
            labels: boxes.length, inside: boxes.every((b) => b.left >= room.left && b.right <= room.right && b.top >= room.top && b.bottom <= room.bottom),
            apart: boxes.every((a, i) => !meet(a, title) && boxes.every((b, k) => i === k || !meet(a, b))),
          };
        });
        expect(fits, step.id).toEqual({ card: true, controls: true, labels: named, inside: true, apart: true });
        expect(await page.locator('#stage').evaluate((e) => e.clientHeight)).toBe(high); // and never jumps
        // Nothing is cut off, or under a label, wherever the crank is. The crank itself may run off the
        // bottom, and can take the lower end of a rod with it.
        // Side by side, the rod always runs down out of the view, behind the name.
        for (const [apart, at] of [false, true].flatMap((apart) => [step.at, 360, 480, 540, 660].map((at) => [apart, at]))) {
          if (apart && !step.beside) continue;
          if (step.beside) await button(page, apart ? 'Side by side' : 'In the engine').click();
          await setSlider(page, '#cycle', at);
          const loose = [...(at === step.at && !apart ? ['crank'] : ['crank', 'rod']), ...(step.outer === 'clear' ? outer : [])]; // seen through, they are only a backdrop
          // Close up, whatever is around the subject runs off the sides: the rest of the chain, or the engine the pump is in.
          const inFrame = step.slice ? [step.slice.part, step.slice.around] : lesson === oil ? look.view.frame : null;
          expect((await offscreen(page)).filter((name) => !loose.includes(name.split('.')[0]) && (inFrame?.includes(name.split('.')[0]) ?? true)), `${step.id} at ${at}`).toEqual([]);
          expect((await underLabels(page)).filter((id) => !(apart && id === 'rod') && (lesson !== oil || inFrame.includes(id))), `under a label, ${step.id} at ${at}`).toEqual([]);
        }
        if (i < lesson.steps.length - 1) await button(page, 'Next').click();
      }
    });
  }

  test('labels point the way their parts are going', async ({ page }) => {
    await skipDrawing(page);
    for (const id of ['together', 'two-tops']) { // in the engine, then side by side
      await goTo(page, id);
      for (const [at, arrow] of [[300, '↑'], [420, '↓'], [660, '↑'], [60, '↓'], [360, '']]) {
        await setSlider(page, '#cycle', at);
        await expect(page.locator('#labels i'), `${id} at ${at}`).toHaveText([arrow, arrow]);
      }
      await button(page, 'End lesson').click();
    }
  });

  // ---------------------------------------------------------- side by side

  /** Where the named copies are drawn within a pane, from -1 to 1 each way. */
  const inPane = (page, ids) => page.evaluate((ids) => {
    const { stage, model, camera } = window.explorer;
    camera.updateMatrixWorld();
    return Object.fromEntries(stage.panes.map((set) => [set, model.alone(set, stage.panes[0], () => {
      const drawn = model.parts.flatMap((p) => p.copies.filter((c) => c.offsetNode.visible).map((c) => c.set));
      const at = ids.map((id) => camera.position.clone().setFromMatrixPosition(model.part(id).copies.find((c) => c.set === set).node.matrixWorld).project(camera).toArray().map((v) => Number(v.toFixed(4))));
      return { sets: [...new Set(drawn)], at };
    })]));
  }, ids);

  test('side by side shows one cylinder in each half, from the same angle', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'predict');
    await expect(button(page, 'In the engine')).toHaveAttribute('aria-pressed', 'true');
    await expect(card(page).getByText(lesson.views.note)).toBeHidden();
    await button(page, 'Side by side').click();
    await expect(button(page, 'Side by side')).toHaveAttribute('aria-pressed', 'true');
    await expect(card(page).getByText(lesson.views.note)).toBeVisible();
    const look = () => inPane(page, ['piston', 'plug', 'valve_intake', 'valve_exhaust']);
    const check = ({ 1: one, 6: six }) => {
      expect([one.sets, six.sets]).toEqual([['1'], ['6']]);
      expect(six.at.slice(0, 3)).toEqual(one.at.slice(0, 3)); // the same picture, except for
      expect(one.at[3][1]).toBeLessThan(six.at[3][1] - 0.01); // cylinder 1's open exhaust valve
      return one.at;
    };
    await settled(page);
    const first = check(await look());
    // It still gives nothing away in words, and still counts as looking around.
    await expect(card(page).locator('.reply')).toHaveText('');
    await expect(page.locator('#data')).toContainText(lesson.steps[index('predict')].ask.hidden);
    await expect(page.locator('#restore')).toBeHidden();
    // Turning the view turns both.
    await page.mouse.move(250, 250);
    await page.mouse.down();
    await page.mouse.move(330, 280, { steps: 4 });
    await page.mouse.up();
    expect(check(await look())).not.toEqual(first);
    await page.locator('#restore').click();
    await settled(page);
    expect(check(await look())).toEqual(first); // still side by side
    await button(page, 'In the engine').click();
    expect(await page.evaluate(() => window.explorer.stage.panes)).toBeNull();
    await expect(page.locator('#restore')).toBeHidden();
  });

  test('a click side by side picks the cylinder in that half', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'two-tops');
    await settled(page);
    const { width } = page.viewportSize();
    const half = (width - 340) / 2;
    for (const set of ['1', '6']) for (const id of ['valve_exhaust', 'piston']) {
      const { x, y } = await pointOn(page, `${id}.${set}`);
      expect(x < half ? '1' : '6').toBe(set);
      await page.mouse.click(x, y);
      await expect(page.locator('#side-detail')).toContainText(`${info.parts.find((p) => p.id === id).label}${setName(set)}`);
      // The other half shows the same part of its own cylinder at the same spot.
      const other = await page.evaluate(([x, y]) => window.explorer.partAt(x, y), [x < half ? x + half : x - half, y]);
      expect(other?.set).toBe(set === '1' ? '6' : '1');
      await page.getByRole('button', { name: '‹ Back to lesson' }).click();
    }
  });

  test('both halves are drawn, each lit the same way', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'two-tops');
    await settled(page);
    await drawAgain(page);
    const same = await page.evaluate(async () => {
      const { stage, renderer, partAt } = window.explorer;
      await new Promise((done) => { stage.afterDraw = done; stage.draw(); });
      const gl = renderer.getContext();
      const [w, h] = [gl.drawingBufferWidth, gl.drawingBufferHeight];
      const pixels = new Uint8Array(w * h * 4);
      gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
      const half = w / 2;
      const box = document.getElementById('view').getBoundingClientRect();
      const scale = w / box.width;
      const color = (x, y) => [...pixels.slice(4 * ((h - 1 - y) * w + x), 4 * ((h - 1 - y) * w + x) + 3)];
      const found = { points: 0, apart: 0, bright: 0 };
      for (let y = 5; y < h; y += 10) for (let x = 5; x < half; x += 10) { // the pistons, which are at one height
        if (![x, x + half].every((x) => partAt(box.left + (x + 0.5) / scale, box.top + (y + 0.5) / scale)?.id === 'piston')) continue;
        const [a, b] = [color(x, y), color(x + half, y)];
        found.points += 1;
        found.apart = Math.max(found.apart, ...a.map((v, i) => Math.abs(v - b[i])));
        found.bright = Math.max(found.bright, ...a);
      }
      return found;
    });
    expect(same.points).toBeGreaterThan(30);
    expect(same.bright).toBeGreaterThan(60); // there is something there to compare
    expect(same.apart).toBeLessThan(6);
  });

  test('leaving side by side any way gives back one whole picture', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'turn');
    const whole = () => page.evaluate(() => {
      const { stage, camera, model } = window.explorer;
      return { panes: stage.panes, shape: camera.aspect === stage.wide / stage.high, root: [...model.root.position.toArray(), ...model.root.quaternion.toArray()] };
    });
    const one = { panes: null, shape: true, root: [0, 0, 0, 0, 0, 0, 1] };
    await button(page, lesson.steps[index('turn')].turn.say).click();
    await expect.poll(() => position(page)).toBeGreaterThan(310);
    await button(page, 'In the engine').click(); // and the crank keeps turning
    expect(await whole()).toEqual(one);
    await expect(page.locator('#speed')).toBeDisabled();
    await button(page, 'Side by side').click();
    await tab(page, 'Parts');
    expect(await whole()).toEqual(one);
    await settled(page);
    expect((await offscreen(page)).filter((name) => !name.startsWith('crank'))).toEqual([]);
    await page.locator('#resume').click();
    expect(await page.evaluate(() => window.explorer.stage.panes)).toEqual(['1', '6']);
    await button(page, 'End lesson').click();
    expect(await whole()).toEqual(one);
  });

  // ------------------------------------------------------------ chalk marks

  for (const [of, id] of [[lesson, 'memory'], [cam, 'drive']]) test(`the chalk marks turn with their sprockets, one comes back and the other is opposite: ${of.id}`, async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, id, of);
    const { marks, turn } = of.steps.find((s) => s.id === id);
    await settled(page); // the engine may be tipping back from the step before
    /** Which way each mark points from the middle of its part, in degrees, and how it lies on it. */
    const look = () => page.evaluate((ids) => {
      const { model } = window.explorer;
      model.root.updateMatrixWorld(true);
      return ids.map((id) => {
        const [{ node, meshes }] = model.part(id).copies;
        const [mark] = node.children.filter((c) => c.isMesh && !meshes.includes(c));
        const at = mark.geometry.attributes.position;
        const [p, middle] = [node.position.clone(), node.position.clone().setFromMatrixPosition(node.matrixWorld)];
        const out = [];
        for (const i of mark.geometry.index.array) out.push(p.fromBufferAttribute(at, i).applyMatrix4(mark.matrixWorld).sub(middle).toArray());
        const mean = [0, 1].map((k) => out.reduce((sum, v) => sum + v[k], 0) / out.length);
        return { way: (Math.atan2(mean[1], mean[0]) * 180) / Math.PI, pieces: mark.geometry.index.count / 6, depth: Math.max(...out.map((v) => v[2])) - Math.min(...out.map((v) => v[2])) };
      });
    }, marks.map((m) => m.part));
    const apart = (a, b) => Math.abs(((((b - a) % 360) + 540) % 360) - 180);
    const before = await look();
    for (const { pieces, depth } of before) {
      expect(pieces).toBe(16); // none of it missed
      expect(depth).toBeLessThan(0.001); // it lies flat on the face
    }
    await button(page, turn.say).click();
    await settled(page);
    const after = await look();
    expect(marks.map((m) => m.part)).toEqual(['crank_sprocket', 'cam_sprocket']);
    expect(apart(before[0].way, after[0].way)).toBeLessThan(0.5);
    expect(apart(before[1].way, after[1].way)).toBeGreaterThan(179.5);
    await expect(card(page).locator('.then')).toHaveText([turn.then].flat()[0]);
    // They are rubbed off again afterward.
    await button(page, 'Next').click();
    const left = () => page.evaluate((ids) => ids.map((id) => window.explorer.model.part(id).copies[0]).filter(({ node, meshes }) => node.children.some((c) => c.isMesh && !meshes.includes(c))).length, marks.map((m) => m.part));
    expect(await left()).toBe(0);
    await button(page, 'Back').click();
    expect(await left()).toBe(2);
    await button(page, 'End lesson').click();
    expect(await left()).toBe(0);
  });

  // ---------------------------------------------------------- next to fire

  const ORDER = info.dims['layout.firing_order'].value.split('-');
  const slots = (page) => card(page).locator('.slots li');
  const full = ORDER.map((set, i) => (i ? `${set}+90°` : set));

  test('Next to fire eight times gives the published order, 90 degrees apart', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'all-eight');
    const { next } = lesson.steps[index('all-eight')];
    await page.evaluate(() => {
      const { playback } = window.explorer;
      const { turnTo } = playback;
      playback.turnTo = (to) => turnTo.call(playback, to, 0.15); // the same, only sooner
    });
    await expect(page.locator('#charts')).toBeHidden();
    await expect(page.locator('#data')).toContainText(next.hidden);
    for (const [i, set] of ORDER.entries()) {
      await button(page, next.say).click();
      await settled(page);
      await expect(slots(page)).toHaveText([...full.slice(0, i + 1), ...Array(7 - i).fill('')]);
      expect(await position(page)).toBe(i * 90);
      expect(Object.keys(await glows(page))).toEqual(expect.arrayContaining([`plug.${set}`]));
      expect((await glows(page))[`plug.${set}`].strength).toBe(1);
      expect(await page.evaluate(() => window.explorer.model.litSets)).toEqual([set]);
      await expect(page.locator('#labels span')).toHaveText(new RegExp(`^${setName(set)}`));
      await expect(card(page).locator('.slots + p')).toHaveText(i ? `${setName(set)}, 90° after ${setName(ORDER[i - 1])}.` : `${setName(set)} is first.`);
    }
    await expect(card(page).locator('.then')).toHaveText(next.then);
    await expect(page.locator('#charts .strips')).toBeVisible();
    await expect(page.locator('#charts .lines')).toBeHidden();
    await expect(page.locator('#restore')).toBeHidden();
    await button(page, 'Start over').click();
    await expect(slots(page)).toHaveText(Array(8).fill(''));
    expect(await position(page)).toBe(lesson.steps[index('all-eight')].at);
    await expect(page.locator('#charts')).toBeHidden();
    await button(page, 'Show me').click();
    await expect(slots(page)).toHaveText(full);
    await expect(page.locator('#charts .strips')).toBeVisible();
  });

  test('pressing Next to fire quickly never skips or repeats one', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'all-eight');
    const press = button(page, 'Next to fire');
    await page.evaluate(() => {
      const press = [...document.querySelectorAll('#side-learn button')].find((b) => b.textContent === 'Next to fire');
      for (let i = 0; i < 5; i++) press.click();
    });
    await expect(slots(page)).toHaveText([...full.slice(0, 4), '', '', '', '']); // the fifth is still on its way
    await settled(page);
    await expect(slots(page)).toHaveText([...full.slice(0, 5), '', '', '']);
    // Paused on the way, the button carries on.
    await press.click();
    await page.locator('#play').click();
    await press.click();
    await settled(page);
    await expect(slots(page)).toHaveText([...full.slice(0, 6), '', '']);
    // From somewhere else entirely, it goes on from the last one found.
    await setSlider(page, '#cycle', 200);
    await press.click();
    await settled(page);
    expect(await position(page)).toBe(6 * 90);
    await expect(slots(page)).toHaveText([...full.slice(0, 7), '']);
    await press.click();
    await settled(page);
    await expect(slots(page)).toHaveText(full);
  });

  test('turning the crank by hand fills in the order too, but only forward', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'all-eight');
    await setSlider(page, '#cycle', 600);
    await setSlider(page, '#cycle', 500);
    await expect(slots(page)).toHaveText(Array(8).fill(''));
    await setSlider(page, '#cycle', 700);
    await setSlider(page, '#cycle', 720); // the slider's own end, which is cylinder 1's start
    await expect(slots(page)).toHaveText([...full.slice(0, 1), ...Array(7).fill('')]);
    await setSlider(page, '#cycle', 200); // past two at once
    await expect(slots(page)).toHaveText([...full.slice(0, 3), ...Array(5).fill('')]);
    await setSlider(page, '#cycle', 100);
    await setSlider(page, '#cycle', 265);
    await expect(slots(page)).toHaveText([...full.slice(0, 3), ...Array(5).fill('')]);
    await setSlider(page, '#cycle', 275);
    await expect(slots(page)).toHaveText([...full.slice(0, 4), ...Array(4).fill('')]);
  });

  test('each column is a pair that moves together, and picking one lights it', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'pattern');
    const { pairs } = lesson.steps[index('pattern')];
    const columns = card(page).locator('.pairs button');
    await expect(columns).toHaveText([0, 1, 2, 3].map((i) => ORDER[i] + ORDER[i + 4]));
    await expect(card(page).locator('.pairs > div')).toHaveText(pairs.rows.join(''));
    const height = info.channels.find((c) => c.id === 'piston_from_deck');
    for (const i of [2, 0]) {
      const pair = [ORDER[i], ORDER[i + 4]];
      await columns.nth(i).click();
      await expect(columns.nth(i)).toHaveAttribute('aria-pressed', 'true');
      await expect(card(page).locator('.then')).toHaveText(pairs.then);
      await expect(page.locator('#labels span')).toHaveCount(2);
      await expect(page.locator('#charts .mine')).toHaveCount(2);
      await expect(page.locator('#charts .strips .focus')).toHaveText(pair);
      const bright = await page.evaluate(() => {
        const { model } = window.explorer;
        return model.part('piston').copies.filter((c) => c.material.color.equals(c.material.userData.own)).map((c) => c.set);
      });
      expect(bright.sort()).toEqual([...pair].sort());
      for (let at = 0; at < period; at++) expect(height.values[own(pair[0], at)]).toBe(height.values[own(pair[1], at)]);
    }
    await page.locator('#play').click(); // free to run
    await expect.poll(() => position(page)).toBeGreaterThan(5);
    await page.locator('#play').click();
    await expect(page.locator('#restore')).toBeHidden();
    await columns.nth(0).click(); // again to let go
    await expect(card(page).locator('.pairs [aria-pressed=true]')).toHaveCount(0);
    await expect(page.locator('#labels span')).toHaveCount(0);
    expect(await page.evaluate(() => window.explorer.model.litSets)).toBeNull();
    await expect(card(page).getByRole('link', { includeHidden: true })).toHaveAttribute('href', lesson.steps[index('pattern')].source.url);
  });

  // ------------------------------------------------- how a four-stroke works

  const stepOf = (id) => four.steps.find((s) => s.id === id);
  /** The way cylinder 1's piston travels, in the scene, and how far the engine is tipped, in degrees. */
  const stands = (page) => page.evaluate(() => {
    const { model, stage } = window.explorer;
    model.root.updateMatrixWorld(true);
    const { node } = model.part('piston').copies.find((c) => c.set === '1');
    const way = node.position.clone().setFromMatrixColumn(node.matrixWorld, 1).normalize();
    return { up: way.toArray().map((v) => Number(v.toFixed(4)) + 0), tipped: (2 * Math.acos(Math.min(model.root.quaternion.w, 1)) * 180) / Math.PI, tipping: Boolean(stage.tipping) };
  });
  const straight = [0, 1, 0];
  const leaning = [0.7071, 0.7071, 0];

  test('the engine comes apart in layers, down to one cylinder standing upright', async ({ page }) => {
    await skipDrawing(page);
    await begin(page, four.title);
    const { layers } = four.steps[0];
    const style = () => page.evaluate(() => window.explorer.model.style);
    expect(await visibleCopies(page)).toHaveLength(copies.length);
    expect(await style()).toBe('solid');
    await button(page, layers[0].say).click();
    await expect(card(page).locator('.then')).toHaveText(layers[0].then);
    expect(await visibleCopies(page)).toHaveLength(copies.length);
    expect(await style()).toBe('clear');
    await button(page, layers[1].say).click();
    expect((await visibleCopies(page)).sort()).toEqual(copies.filter(([id]) => !outer.includes(id)).map(([id, set]) => nameOf(id, set)).sort());
    expect((await stands(page)).up).toEqual(leaning);
    // Letting go of the picture part of the way leaves the camera there, but the engine still ends upright.
    await button(page, layers[2].say).click();
    await expect.poll(async () => (await stands(page)).tipped).toBeGreaterThan(1);
    await page.mouse.move(400, 250);
    await page.mouse.down();
    await page.mouse.move(420, 250, { steps: 2 });
    await page.mouse.up();
    expect((await stands(page)).tipped).toBeLessThan(45);
    await settled(page);
    expect(await stands(page)).toEqual({ up: straight, tipped: expect.closeTo(45, 3), tipping: false });
    expect([...new Set((await visibleCopies(page)).map((name) => name.split('.')[1]).filter(Boolean))]).toEqual(['1']);
    await expect(button(page, layers[2].say)).toHaveCount(0);
    // Paused, it leans as it does in the car, and it comes back as it was left.
    await tab(page, 'Parts');
    await settled(page);
    expect(await stands(page)).toEqual({ up: leaning, tipped: 0, tipping: false });
    await page.locator('#resume').click();
    await settled(page);
    expect((await stands(page)).up).toEqual(straight);
    await expect(card(page).locator('.then')).toHaveText(layers[2].then);
    // Exploring from the end keeps the view, the right way up.
    for (let i = 1; i < four.steps.length; i++) await button(page, 'Next').click();
    await button(page, 'Explore from here').click();
    await settled(page);
    expect((await stands(page)).up).toEqual(leaning);
    expect((await offscreen(page)).filter((name) => !name.startsWith('crank'))).toEqual([]);
  });

  test('the top and bottom can be found by hand or with the button', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'up-and-down', four);
    const { places } = stepOf('up-and-down');
    const found = card(page).locator('.places .reached');
    await setSlider(page, '#cycle', 170);
    await setSlider(page, '#cycle', 400); // a jump, which could not have been seen
    await setSlider(page, '#cycle', 300);
    await expect(found).toHaveCount(0);
    for (const at of [330, 350, 370]) await setSlider(page, '#cycle', at); // past the top, without stopping on it
    await expect(found).toHaveText([places.items[0].say]);
    await expect(card(page).locator('.places + p')).toHaveText(places.items[0].then);
    await expect(page.locator('#labels span')).toHaveCount(0); // it is not at the top now
    await setSlider(page, '#cycle', 361);
    await expect(page.locator('#labels span')).toHaveText(places.items[0].say);
    await expect(card(page).locator('.then')).toHaveText('');
    await button(page, places.say).click();
    await settled(page);
    expect(await position(page)).toBe(540);
    await expect(found).toHaveCount(2);
    await expect(page.locator('#labels span')).toHaveText(places.items[1].say);
    await expect(card(page).locator('.then')).toHaveText(places.then);
    expect(places.then).toContain(`${info.dims['crank.stroke'].value} in`);
    await expect(page.locator('#restore')).toBeHidden();
    // Backward counts too.
    await button(page, 'Next').click();
    await button(page, 'Back').click();
    await expect(found).toHaveCount(0);
    for (const at of [40, 20, 5]) await setSlider(page, '#cycle', at);
    await setSlider(page, '#cycle', 700); // round the end of the slider
    await expect(found).toHaveText([places.items[0].say]);
  });

  test('one turn brings back the piston, and two bring back everything', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'repeat', four);
    const { at, ask, turn } = stepOf('repeat');
    const where = () => page.evaluate(() => {
      const { model } = window.explorer;
      model.root.updateMatrixWorld(true);
      return Object.fromEntries(['piston', 'valve_intake', 'valve_exhaust'].map((id) => [id, model.part(id).copies.find((c) => c.set === '1').node.matrixWorld.elements.slice(12, 15).map((v) => Number(v.toFixed(5)))]));
    });
    await settled(page);
    const start = await where();
    await button(page, turn.say).click();
    await settled(page);
    expect(await position(page)).toBe(at + 360);
    const once = await where();
    expect(once.piston).toEqual(start.piston);
    expect(once.valve_intake).not.toEqual(start.valve_intake);
    await expect(card(page).locator('.then')).toHaveText(turn.then[0]);
    await expect(card(page).locator('.reply')).toHaveText(''); // still a question
    await expect(page.locator('#data')).toContainText(ask.hidden);
    await button(page, turn.again).click();
    await settled(page);
    expect(await position(page)).toBe(at);
    expect(await where()).toEqual(start);
    await expect(card(page).locator('.then')).toHaveText(turn.then[1]);
    await expect(card(page).locator('.reply')).toHaveText(ask.found);
    await expect(page.locator('#data')).not.toContainText(ask.hidden);
    await expect(page.locator('#restore')).toBeHidden();
    await button(page, 'Replay').click();
    await expect.poll(() => position(page)).toBeGreaterThan(at);
    await expect(card(page).locator('.then')).toHaveText('');
  });

  test('no question gives its answer away', async ({ page }) => {
    await skipDrawing(page);
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await begin(page, four.title);
    const secrets = [...phases.map((p) => p.label), ...info.channels.filter((c) => c.chart).map((c) => c.label)];
    let asked = 0;
    for (const step of four.steps) {
      if (step.ask?.hidden) {
        asked += 1;
        for (const at of [step.at, (step.at + 7) % period]) {
          await setSlider(page, '#cycle', at);
          const text = await page.evaluate(() => { // but for the answers to pick from, and what the parts are called
            const page = document.body.cloneNode(true);
            for (const e of page.querySelectorAll('.choices, #labels, [hidden], #groups, #charts, #readouts, script')) e.remove();
            return page.textContent;
          });
          expect(secrets.filter((s) => text.toLowerCase().includes(s.toLowerCase())), step.id).toEqual([]);
          expect(await page.evaluate(() => window.explorer.model.columnMesh), step.id).toBeNull(); // its color would tell
          await expect(page.locator('#charts')).toBeHidden();
          expect(await glows(page)).toEqual({});
        }
      }
      if (step !== four.steps.at(-1)) await button(page, 'Next').click();
    }
    expect(asked).toBe(4);
  });

  test('clicking the part answers a question about parts', async ({ page }) => {
    await skipDrawing(page);
    const reply = card(page).locator('.reply');
    const { choices } = stepOf('intake').ask;
    const ask = async () => {
      await goTo(page, 'intake', four);
      await settled(page);
      await expect(reply).toHaveText('');
    };
    await ask();
    // Something else opens its card, as ever, and leads back to the question.
    const piston = await pointOn(page, 'piston.1');
    await page.mouse.click(piston.x, piston.y);
    await page.getByRole('button', { name: '‹ Back to lesson' }).click();
    await expect(reply).toHaveText('');
    const exhaust = await pointOn(page, 'spring_exhaust.1');
    await page.mouse.click(exhaust.x, exhaust.y);
    await expect(reply).toHaveText(choices[1].reply);
    // Once it is answered, a click opens the card.
    await page.mouse.click(exhaust.x, exhaust.y);
    await expect(page.locator('#side-detail')).toContainText(info.parts.find((p) => p.id === 'spring_exhaust').label);
    await page.getByRole('button', { name: '‹ Back to lesson' }).click();
    await button(page, 'End lesson').click();
    // Just beside the thin stem counts too. So does the part's name.
    await ask();
    const beside = await page.evaluate(() => {
      const box = document.getElementById('view').getBoundingClientRect();
      const id = (x, y) => window.explorer.partAt(x, y)?.id;
      for (let y = box.top; y < box.bottom; y += 4) for (let x = box.left; x < box.right; x += 2) {
        if (id(x, y) === 'valve_intake' && !id(x - 9, y) && !id(x - 14, y)) return { x: x - 9, y };
      }
      return null;
    });
    await page.mouse.click(beside.x, beside.y);
    await expect(reply).toHaveText(choices[0].reply);
    await button(page, 'End lesson').click();
    await ask();
    await page.locator('#labels span', { hasText: 'Exhaust valve' }).evaluate((e) => e.getBoundingClientRect().toJSON()).then(({ x, y }) => page.mouse.click(x + 8, y + 8));
    await expect(reply).toHaveText(choices[1].reply);
  });

  test('the gas is the size the published dimensions say, and can be left out', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'intake', four);
    await settled(page);
    await button(page, 'Intake valve').click();
    const inch = 0.0254;
    const [stroke, bore, ratio] = ['crank.stroke', 'block.bore', 'head.compression_ratio'].map((k) => info.dims[k].value);
    /** Its ends along the way the piston travels, its width, both in inches, and its color. */
    const gas = () => page.evaluate((inch) => {
      const { model } = window.explorer;
      model.root.updateMatrixWorld(true);
      const mesh = model.columnMesh;
      if (!mesh) return null;
      const { node, meshes } = model.part('piston').copies.find((c) => c.set === '1');
      const p = node.position.clone();
      const span = (m, k) => {
        const { position } = m.geometry.attributes;
        const all = Array.from({ length: position.count }, (_, i) => p.fromBufferAttribute(position, i).applyMatrix4(m.matrixWorld).getComponent(k) / inch);
        return [Math.min(...all), Math.max(...all)];
      };
      const [low, high] = span(mesh, 1);
      const side = span(mesh, 2);
      return { low, high, wide: side[1] - side[0], crown: Math.max(...meshes.map((m) => span(m, 1)[1])), color: `#${mesh.material.color.getHexString()}` };
    }, inch);
    const at = {};
    for (const angle of [360, 450, 539, 180, 0]) {
      await setSlider(page, '#cycle', angle);
      const now = (at[angle] = await gas());
      expect(now.low).toBeCloseTo(now.crown, 3); // it stands on the piston
      expect(now.wide).toBeCloseTo(bore, 2);
      expect(now.color).toBe(phases.find((p) => angle >= p.from && angle < p.to).color);
    }
    const tall = ({ low, high }) => high - low;
    expect(tall(at[180]) - tall(at[0])).toBeCloseTo(stroke, 2);
    expect(tall(at[180]) / tall(at[0])).toBeCloseTo(ratio, 1);
    for (const { high } of Object.values(at)) expect(high).toBeCloseTo(at[0].high, 3); // only the piston's end moves
    // It says what it is, and nothing can be clicked on it.
    await setSlider(page, '#cycle', 450);
    const name = page.locator('#labels .drawn');
    await expect(name).toContainText('illustration');
    await expect(card(page).locator('.drawn')).toContainText('not a simulation');
    await settled(page); // answering moved the camera
    expect(await page.evaluate(() => {
      const mesh = window.explorer.model.columnMesh;
      const box = document.getElementById('view').getBoundingClientRect();
      const p = mesh.position.clone().set(0, 0.5, 0).applyMatrix4(mesh.matrixWorld).project(window.explorer.camera);
      return window.explorer.partAt(box.left + ((p.x + 1) / 2) * box.width, box.top + ((1 - p.y) / 2) * box.height);
    })).toBeNull();
    // Turned off, it stays off until it is wanted again.
    const show = card(page).getByRole('checkbox', { name: four.column.say });
    await show.uncheck();
    expect(await gas()).toBeNull();
    await expect(name).toHaveCount(0);
    await button(page, 'Next').click();
    expect(await gas()).toBeNull();
    await expect(show).not.toBeChecked();
    await show.check();
    expect(await gas()).not.toBeNull();
    await expect(name).toHaveCount(1);
    // It is only ever part of a lesson.
    await tab(page, 'Parts');
    expect(await gas()).toBeNull();
    await page.locator('#resume').click();
    expect(await gas()).not.toBeNull();
    await button(page, 'End lesson').click();
    expect(await gas()).toBeNull();
    expect(await page.evaluate(() => { let n = 0; window.explorer.model.root.traverse((o) => (n += o.type === 'LineSegments')); return n; })).toBe(0);
  });

  test('the piston alone cannot say which stroke it is, and then the valves do', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'check', four);
    const { ask } = stepOf('check');
    const seen = async () => [...new Set((await visibleCopies(page)).map((name) => name.split('.')[0]))].sort();
    expect((await seen()).filter((id) => id.startsWith('valve'))).toEqual([]);
    await button(page, 'Show me').click();
    await expect(card(page).locator('.reply')).toHaveText(ask.choices.find((c) => c.right).reply);
    expect(await seen()).toEqual([...ask.after.parts].sort());
    await settled(page);
    await expect(page.locator('#restore')).toBeHidden();
    expect(await offscreen(page)).toEqual([]);
  });

  test('Next valve event stops at each one in turn, and the next lesson follows', async ({ page }) => {
    await skipDrawing(page);
    await setSlider(page, '#cycle', 40);
    const before = await everything(page);
    await goTo(page, 'early-and-late', four);
    const { places } = stepOf('early-and-late');
    for (const { at, then } of places.items) {
      await button(page, places.say).click();
      await settled(page);
      expect(await position(page)).toBe(at[0]);
      await expect(card(page).locator('.places + p')).toHaveText(then);
      expect(then).toContain(`${at[0]}°`);
    }
    await expect(card(page).locator('.places .reached')).toHaveCount(4);
    await expect(card(page).locator('.then')).toHaveText(places.then);
    // Paused on the way, the same button carries on.
    await button(page, places.say).click();
    await expect.poll(() => position(page)).toBeGreaterThan(110);
    await page.locator('#play').click();
    await button(page, places.say).click();
    await settled(page);
    expect(await position(page)).toBe(places.items[0].at[0]);
    await button(page, `Next lesson: ${lesson.title}`).click();
    await expect(card(page).locator('h2')).toHaveText(lesson.steps[0].title);
    await settled(page);
    expect((await stands(page)).tipped).toBe(0);
    await button(page, 'End lesson').click();
    expect(await everything(page)).toEqual(before); // the view from before both
  });

  // ------------------------------------------ how the camshaft opens a valve

  const camStep = (id) => cam.steps.find((s) => s.id === id);
  const lines = (page) => page.locator('#charts .lines .name');
  const label = (id) => info.channels.find((c) => c.id === id).label;
  /** What the drawn picture has at each point of a grid, beside what a click there would find. Points near an edge are left out. */
  const seen = (page) => page.evaluate(async () => {
    const { stage, renderer, partAt } = window.explorer;
    const { afterDraw } = stage;
    await new Promise((done) => { stage.afterDraw = done; stage.draw(); });
    const gl = renderer.getContext();
    const [w, h] = [gl.drawingBufferWidth, gl.drawingBufferHeight];
    const pixels = new Uint8Array(w * h * 4);
    gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, pixels);
    stage.afterDraw = afterDraw;
    const box = document.getElementById('view').getBoundingClientRect();
    const scale = w / box.width;
    const color = (x, y) => [...pixels.slice(4 * ((h - 1 - y) * w + x), 4 * ((h - 1 - y) * w + x) + 3)];
    const at = (x, y) => partAt(box.left + (x + 0.5) / scale, box.top + (y + 0.5) / scale)?.id ?? null;
    const back = color(3, h - 3);
    const out = [];
    for (let y = 60; y < h - 8; y += 14) for (let x = 8; x < w - 8; x += 14) {
      const id = at(x, y);
      if ([[-4, 0], [4, 0], [0, -4], [0, 4]].some(([a, b]) => at(x + a, y + b) !== id)) continue;
      out.push({ id, empty: color(x, y).every((v, i) => Math.abs(v - back[i]) < 3) });
    }
    return out;
  });

  test('the push is followed back one part at a time, while the engine carries on turning', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'down', cam);
    const { layers, parts, lines: kept } = camStep('down');
    await expect(lines(page)).toHaveText(kept.map(label)); // only the curve of the valve in question
    await page.locator('#play').click();
    await expect.poll(() => position(page)).toBeGreaterThan(430);
    let before = await position(page);
    for (const layer of layers) {
      await button(page, layer.say).click();
      const now = await position(page);
      expect((now - before + period) % period).toBeLessThan(200); // it carried on from there, not from the start of the step
      before = now;
      await expect(page.locator('#play')).toHaveText('Pause');
      await expect(card(page).locator('.then')).toHaveText(layer.then);
      await expect(page.locator('#restore')).toBeHidden();
      expect((await visibleCopies(page)).map((name) => name.split('.')[0]).sort()).toEqual([...layer.parts].sort());
      expect(await page.evaluate(() => window.explorer.model.lit)).toEqual(layer.lit);
      await expect(page.locator('#labels span')).toHaveCount(layer.labels.length);
    }
    await page.locator('#play').click();
    await expect(page.locator('#restore')).toBeHidden(); // this step is at home at any angle
    // Coming back to it starts the trail again.
    await button(page, 'Back').click();
    await button(page, 'Next').click();
    expect((await visibleCopies(page)).map((name) => name.split('.')[0]).sort()).toEqual([...parts].sort());
    await expect(button(page, layers[0].say)).toBeVisible();
    await button(page, 'End lesson').click();
    await expect(lines(page)).toHaveText(info.channels.filter((c) => c.chart).map((c) => c.label).reverse()); // both curves, by where they peak
  });

  test('how far the valve goes and how far the camshaft turns stay hidden until answered', async ({ page }) => {
    await skipDrawing(page);
    for (const [id, secrets] of [['rocker', [label('intake_lift'), info.dims['rocker.ratio'].value + ' times', 'rocker ratio']], ['drive', [label('cam_angle')]]]) {
      await goTo(page, id, cam);
      const { ask, at, turn, sets } = camStep(id);
      for (const angle of [at, (at + turn.by / 2) % period]) {
        await setSlider(page, '#cycle', angle);
        const text = await page.evaluate(() => [...document.querySelectorAll('body *')].filter((e) => e.checkVisibility() && !e.closest('details')).flatMap((e) => [...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.data)).join(' '));
        expect(secrets.filter((s) => text.toLowerCase().includes(s.toLowerCase())), `${id} at ${angle}`).toEqual([]);
        await expect(page.locator('#data')).toContainText(ask.hidden);
      }
      await button(page, turn.say).click();
      await settled(page);
      if (turn.times) { // halfway there, so still a question
        await expect(card(page).locator('.reply')).toHaveText('');
        await button(page, 'Show me').click();
      }
      await expect(card(page).locator('.reply')).toHaveText(turn.times ? ask.choices.find((c) => c.right).reply : ask.found);
      await expect(page.locator('#data')).not.toContainText(ask.hidden);
      const after = ask.after.compare.map((c) => info.channels.find((x) => x.id === c));
      await expect(page.locator('#data tbody tr')).toHaveText(after.map((c) => c.label + shown(c, sets[0], (at + turn.by) % period)));
      await expect(page.locator('#data thead th')).toHaveText(id === 'drive' ? [] : [setName('1')]); // the camshaft is nobody's
      await button(page, 'End lesson').click();
    }
  });

  test('a slice of the camshaft shows the one lobe, and nothing else of it can be seen or clicked', async ({ page }) => {
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await goTo(page, 'lobe', cam);
    const { wide, unit } = camStep('lobe').slice;
    const from = (way) => page.evaluate((way) => {
      const { stage, lesson } = window.explorer;
      stage.view({ ...lesson.step.view, from: way }, { fly: false });
    }, way);
    for (const way of [camStep('lobe').view.from, [0.7, 0.35, 1], [-0.5, 0.4, -1], [1, 0.1, 0]]) { // from the front, the side and behind
      await from(way);
      const grid = await seen(page);
      const cams = grid.filter((p) => p.id === 'cam');
      expect(cams.length, String(way)).toBeGreaterThan(20);
      expect(grid.filter((p) => p.id && p.empty), String(way)).toEqual([]); // whatever can be clicked is drawn
      expect(grid.filter((p) => !p.id && !p.empty), String(way)).toEqual([]); // and the other way round
    }
    // From the side, the slice is as thick as a lobe.
    const across = await page.evaluate(() => {
      const { model } = window.explorer;
      const part = model.part('cam').copies[0];
      const z = model.corners('visible').filter((p) => p.y < model.middle(part).y).map((p) => p.z);
      return [Math.min(...z), Math.max(...z), model.middle(part).z, model.part('lifter_intake').copies.find((c) => c.set === '1').node.getWorldPosition(part.node.position.clone()).z];
    });
    expect(across[1] - across[0]).toBeCloseTo(wide * unit * 1.02, 5);
    expect(across[2]).toBeCloseTo(across[3], 5);
    // The whole shaft is back in the next step, and in Explore.
    const cuts = () => page.evaluate(() => window.explorer.model.part('cam').copies[0].meshes.map((m) => [m.material.clippingPlanes?.length ?? 0, m.children.length]).filter(([a, b]) => a || b).length);
    expect(await cuts()).toBeGreaterThan(0);
    await tab(page, 'Parts');
    expect(await cuts()).toBe(0);
    await page.locator('#resume').click();
    expect(await cuts()).toBeGreaterThan(0);
    await button(page, 'Next').click();
    expect(await cuts()).toBe(0);
  });

  test('the lobe step stops where the valve opens, peaks and shuts', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'lobe', cam);
    const { places } = camStep('lobe');
    for (const { at, then } of places.items) {
      await button(page, places.say).click();
      await settled(page);
      expect(await position(page)).toBe(at[0]);
      await expect(card(page).locator('.places + p')).toHaveText(then);
    }
    await expect(card(page).locator('.then')).toHaveText(places.then);
    await expect(page.locator('#restore')).toBeHidden();
  });

  test('clicking what shuts the valve answers, and then it shuts', async ({ page }) => {
    await skipDrawing(page);
    const { ask, at, turn } = camStep('shut');
    const reply = card(page).locator('.reply');
    for (const [part, choice] of [['cam', 2], ['rocker_intake', 1], ['spring_intake', 0]]) {
      await goTo(page, 'shut', cam);
      await settled(page);
      const { x, y } = await pointOn(page, part === 'cam' ? part : `${part}.1`);
      await page.mouse.click(x, y);
      await expect(reply).toHaveText(ask.choices[choice].reply);
      if (choice) await button(page, 'End lesson').click();
    }
    expect(await page.evaluate(() => window.explorer.model.lit)).toEqual(ask.after.lit);
    await button(page, turn.say).click();
    await settled(page);
    expect(await position(page)).toBe(at + turn.by);
    await expect(card(page).locator('.then')).toHaveText(turn.then);
  });

  test('the whole chain runs forward, then all sixteen valves, and exploring carries on from there', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'forward', cam);
    const { layers } = camStep('forward');
    await page.locator('#play').click();
    for (const layer of layers) {
      await button(page, layer.say).click();
      await expect(card(page).locator('.then')).toHaveText(layer.then);
      expect(await page.evaluate(() => window.explorer.model.lit)).toEqual(layer.lit);
    }
    await expect(page.locator('#play')).toHaveText('Pause');
    const all = await visibleCopies(page);
    expect(all.filter((name) => name.startsWith('valve_'))).toHaveLength(16);
    await button(page, 'Explore from here').click();
    await settled(page);
    await expect(page.locator('#side-list')).toBeVisible();
    expect(await visibleCopies(page)).toEqual(all);
  });

  // ----------------------------------------------------------------- links

  test('the oil shows in two colors between the gears once it is asked about, and can be left out', async ({ page }) => {
    await skipDrawing(page);
    await page.emulateMedia({ reducedMotion: 'reduce' });
    /** Where the two halves and the gears are, in inches from the middle of the crank. Null while there is no oil. */
    const halves = () => page.evaluate(() => {
      const { model } = window.explorer;
      if (!model.columnMesh) return null;
      model.root.updateMatrixWorld(true);
      const points = (mesh) => {
        const { position } = mesh.geometry.attributes;
        return Array.from({ length: position.count }, (_, i) => mesh.position.clone().fromBufferAttribute(position, i).applyMatrix4(mesh.matrixWorld).divideScalar(0.0254).toArray());
      };
      const gears = ['pump_inner', 'pump_ring'].map((id) => points(model.part(id).copies[0].meshes[0]));
      return { gears, oil: [model.columnMesh, ...model.columnMesh.children].map((m) => ({ color: `#${m.material.color.getHexString()}`, at: points(m) })) };
    });
    const names = page.locator('#labels .drawn');
    await goTo(page, 'inlet', oil);
    const ask = oil.steps.find((s) => s.id === 'inlet').ask;
    expect(await halves()).toBeNull(); // it would give the answer away
    await expect(names).toHaveCount(0);
    await button(page, ask.choices[1].say).click();
    await expect(card(page).locator('.reply')).toHaveText(ask.choices[1].reply);
    await expect(names).toHaveText(oil.column.label);
    await expect(names.locator('.key')).toHaveCount(2);
    const before = await halves();
    expect(before.oil.map((h) => h.color)).toEqual(oil.column.colors);
    const [inner, ring] = before.gears;
    const ends = (points, k) => [Math.min(...points.map((p) => p[k])), Math.max(...points.map((p) => p[k]))];
    for (const [i, { at }] of before.oil.entries()) {
      // Flat, halfway through the gears, so the metal hides it everywhere but in the spaces.
      const [back, front] = ends(at, 2);
      expect(front - back).toBeLessThan(1e-4);
      for (const gear of [inner, ring]) expect(front).toBeCloseTo((ends(gear, 2)[0] + ends(gear, 2)[1]) / 2, 2);
      // One half on the side facing the lower left, the other facing away.
      const across = at.map(([x, y]) => (x + y) * (i ? 1 : -1));
      expect(Math.min(...across)).toBeGreaterThan(-0.12); // the gears' centers are that far apart at most
      expect(Math.max(...across)).toBeGreaterThan(2);
    }
    // The gears turn and the two sides stay where they are.
    await setSlider(page, '#cycle', 300);
    const after = await halves();
    expect(after.gears).not.toEqual(before.gears);
    for (const [i, half] of after.oil.entries()) half.at.flat().forEach((v, k) => expect(v).toBeCloseTo(before.oil[i].at.flat()[k], 4));
    // Left out from the keyboard, it stays out on the next step until it is wanted again.
    const show = card(page).getByRole('checkbox', { name: oil.column.say });
    await expect(card(page).locator('.drawn')).toContainText('not a simulation');
    await show.focus();
    await page.keyboard.press('Space');
    expect(await halves()).toBeNull();
    await expect(names).toHaveCount(0);
    await button(page, 'Next').click();
    expect(await halves()).toBeNull();
    await expect(show).not.toBeChecked();
    await show.check();
    expect(await halves()).not.toBeNull();
    await expect(names).toHaveText(oil.column.label);
    // It is only ever part of a lesson, and leaves nothing behind.
    await button(page, 'End lesson').click();
    expect(await halves()).toBeNull();
    await expect(names).toHaveCount(0);
  });

  test('in the gears, each label touches the part it names', async ({ page }) => {
    await skipDrawing(page);
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await begin(page, oil.title);
    const check = async (labels) => {
      await settled(page);
      for (const { part, off } of labels) {
        expect(await page.evaluate(({ part, off }) => {
          const { model, camera } = window.explorer;
          model.root.updateMatrixWorld(true);
          const p = model.middle(model.part(part).copies[0], { off }).project(camera);
          const box = document.getElementById('view').getBoundingClientRect();
          return window.explorer.partAt(box.left + ((p.x + 1) / 2) * box.width, box.top + ((1 - p.y) / 2) * box.height)?.id;
        }, { part, off }), `${part} ${off}`).toBe(part);
      }
    };
    for (const { say, labels } of oil.steps[0].layers) {
      await button(page, say).click();
      await check(labels ?? []);
    }
    for (const step of oil.steps.slice(1, 3)) {
      await button(page, 'Next').click();
      await check(step.labels);
    }
  });

  test('each oil label ends on oil of its own color whenever the gears stand still', async ({ page }) => {
    await skipDrawing(page);
    await page.emulateMedia({ reducedMotion: 'reduce' });
    /** The color under the end of each label's line, or the part that is in the way there. */
    const ends = async () => {
      await settled(page);
      return page.evaluate(async () => {
        await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
        const { model, camera } = window.explorer;
        const view = document.getElementById('view').getBoundingClientRect();
        const first = model.columnMesh;
        return [...document.querySelectorAll('#labels circle')].map((dot) => {
          const { x, y, width, height } = dot.getBoundingClientRect();
          // All of the dot, not only its middle.
          const spots = [[0.5, 0.5], [0, 0.5], [1, 0.5], [0.5, 0], [0.5, 1]].map(([a, b]) => [x + a * width, y + b * height]);
          const part = spots.map(([a, b]) => window.explorer.partAt(a, b)?.id).find(Boolean);
          if (part) return part;
          const at = [((spots[0][0] - view.left) / view.width) * 2 - 1, 1 - ((spots[0][1] - view.top) / view.height) * 2];
          const near = camera.position.clone().set(...at, -1).unproject(camera);
          const far = camera.position.clone().set(...at, 1).unproject(camera);
          // Where that line of sight goes through the flat band.
          const [a, b] = [near, far].map((p) => first.worldToLocal(p));
          const on = a.lerp(b, a.z / (a.z - b.z));
          const inside = ({ geometry }) => {
            const { position } = geometry.attributes;
            const corner = (i) => [position.getX(geometry.index.getX(i)), position.getY(geometry.index.getX(i))];
            for (let i = 0; i < geometry.index.count; i += 3) {
              const [p, q, r] = [corner(i), corner(i + 1), corner(i + 2)];
              const turn = ([ax, ay], [bx, by]) => Math.sign((bx - ax) * (on.y - ay) - (by - ay) * (on.x - ax));
              if (Math.abs(turn(p, q) + turn(q, r) + turn(r, p)) === 3) return true;
            }
            return false;
          };
          const half = [first, ...first.children].find(inside);
          return half ? `#${half.material.color.getHexString()}` : 'nothing';
        });
      });
    };
    await goTo(page, 'inlet', oil);
    const { ask } = oil.steps.find((s) => s.id === 'inlet');
    await button(page, ask.choices.find((c) => c.right).say).click();
    expect(await ends()).toEqual(oil.column.colors);
    for (const turning of ['inlet', 'sealed']) {
      const { turn } = oil.steps.find((s) => s.id === turning);
      await button(page, turn.say).click();
      await page.evaluate(() => window.explorer.playback.finish());
      expect(await ends(), `${turning}, turned`).toEqual(oil.column.colors);
      if (turning === 'inlet') await button(page, 'Next').click();
      expect(await ends(), `after ${turning}`).toEqual(oil.column.colors);
    }
  });

  test('the address follows a lesson, and typing one in opens it', async ({ page }) => {
    await skipDrawing(page);
    const hash = () => page.evaluate(() => location.hash);
    const past = await page.evaluate(() => history.length);
    expect(await hash()).toBe('');
    const before = await everything(page);
    await begin(page);
    expect(await hash()).toBe(`#learn/${lesson.id}`);
    await button(page, 'Next').click();
    await tab(page, 'Parts'); // paused, it is still the lesson
    expect(await hash()).toBe(`#learn/${lesson.id}`);
    await page.locator('#end').click();
    expect(await hash()).toBe('');
    expect(await everything(page)).toEqual(before);
    expect(await page.evaluate(() => history.length)).toBe(past); // Back still leaves the page
    // Typed into a page that is already open.
    await page.evaluate((id) => (location.hash = `learn/${id}`), lesson.id);
    await expect(card(page).locator('h2')).toHaveText(lesson.steps[0].title);
    await button(page, 'End lesson').click();
    for (const other of ['#learn', '#learn/no-such-lesson']) {
      await page.evaluate((h) => (location.hash = h), other);
      await expect(card(page).getByRole('button', { name: lesson.title })).toBeVisible();
    }
    await page.evaluate(() => (location.hash = 'something-else'));
    await expect(card(page).locator('h2')).toHaveCount(0);
  });

  test('resizing keeps the view, and the lesson carries on in a narrow window', async ({ page }) => {
    await skipDrawing(page);
    await setSlider(page, '#explode', 25);
    const before = await everything(page);
    await goTo(page, 'predict');
    await settled(page);
    await page.setViewportSize({ width: 1000, height: 640 });
    await expect(page.locator('#restore')).toBeHidden();
    expect((await offscreen(page)).filter((name) => !name.startsWith('crank'))).toEqual([]);
    await page.setViewportSize({ width: 800, height: 900 });
    await expect(page.locator('#sets')).toBeHidden();
    await expect(card(page).locator('h2')).toBeInViewport();
    await expect(page.locator('#play')).toBeInViewport();
    expect((await offscreen(page)).filter((name) => !name.startsWith('crank'))).toEqual([]);
    await page.setViewportSize({ width: 1280, height: 720 });
    await expect(card(page).locator('h2')).toHaveText(lesson.steps[index('predict')].title);
    await button(page, 'End lesson').click();
    expect(await everything(page)).toEqual(before);
  });

  test('a lesson for another model is never shown, and a failed one can be tried again', async ({ page }) => {
    await page.route('**/ls6.lessons.json', (r) => r.fulfill({ status: 503, body: '' }));
    await tab(page, 'Learn');
    await expect(card(page)).toContainText('could not be loaded');
    expect(page.problems.splice(0)).not.toEqual([]); // the failure is on the console, as it should be
    await page.route('**/ls6.lessons.json', (r) => r.fulfill({ json: { ...packed, sourceHash: 'older' } }));
    await button(page, 'Try again').click();
    await expect(card(page)).toContainText('Reload');
    await expect(card(page).getByRole('button')).toHaveCount(0);
  });

  test("a part's card opens the step that shows it at work, and ending it comes back to the card", async ({ page }) => {
    await skipDrawing(page);
    await setSlider(page, '#cycle', 77);
    await setSlider(page, '#explode', 20);
    await pickSet(page, setName('4'));
    for (const { parts: [part], lesson: link } of packed.notes) {
      await pick(page, part);
      await detail(page).getByText('How it works').click();
      await expect(detail(page).locator('dl')).toBeVisible();
      if (!link) {
        await expect(detail(page).locator('.follow')).toHaveCount(0);
        continue;
      }
      const before = await everything(page);
      await detail(page).getByRole('button', { name: link.say }).click();
      const { title, steps } = packed.lessons.find((l) => l.id === link.id);
      const step = steps.find((s) => s.id === link.step);
      await expect(card(page).locator('h2')).toHaveText(step.title);
      await expect(card(page).locator('h2')).toBeFocused();
      await expect(card(page).locator('.lesson-top')).toContainText(title);
      expect(await position(page)).toBe(step.at); // waiting to be used, however far in it is
      await button(page, 'End lesson').click();
      await expect(detail(page).locator('h2')).toHaveText(info.parts.find((p) => p.id === part).label);
      await expect(detail(page).locator('.back')).toBeFocused();
      expect(await everything(page), part).toEqual(before);
      await detail(page).getByRole('button', { name: '‹ Parts' }).click();
    }
  });

  test('a card opened during a lesson keeps its note but not the way into another step', async ({ page }) => {
    await skipDrawing(page);
    await setSlider(page, '#cycle', 77);
    const before = await everything(page);
    await goTo(page, 'rocker', cam);
    await page.evaluate(() => { // as a click on it does
      const { model } = window.explorer;
      model.select({ id: 'rocker_intake', set: '1' });
    });
    await tab(page, 'Learn');
    await detail(page).getByText('How it works').click();
    await expect(detail(page).locator('dl')).toBeVisible();
    await expect(detail(page).locator('.follow')).toHaveCount(0);
    await detail(page).getByRole('button', { name: '‹ Back to lesson' }).click();
    // While it is paused the way is open, and the view from before either lesson is the one that returns.
    await tab(page, 'Parts');
    await pick(page, 'crank');
    await detail(page).getByText('How it works').click();
    await detail(page).locator('.follow').click();
    await expect(card(page).locator('h2')).toHaveText(four.steps.find((s) => s.id === 'up-and-down').title);
    await button(page, 'End lesson').click();
    expect(await everything(page)).toEqual(before);
    await expect(page.locator('#side-list')).toBeVisible();
  });

  test('a note that fails to load can be tried again, and one for another model is never shown', async ({ page }) => {
    await skipDrawing(page);
    await page.route('**/ls6.lessons.json', (r) => r.fulfill({ status: 503, body: '' }));
    await pick(page, 'crank');
    const row = detail(page).locator('.note');
    await row.locator('summary').click();
    await expect(row).toContainText('could not be loaded');
    expect(page.problems.splice(0)).not.toEqual([]);
    await page.unroute('**/ls6.lessons.json');
    await row.getByRole('button', { name: 'Try again' }).click();
    await expect(row.locator('dl')).toBeVisible();
    await page.route('**/ls6.lessons.json', (r) => r.fulfill({ json: { ...packed, sourceHash: 'older' } }));
    await page.reload();
    await page.waitForFunction(() => window.explorer);
    await skipDrawing(page);
    await pick(page, 'crank');
    await row.locator('summary').click();
    await expect(row).toContainText('Reload');
    await expect(row.locator('dl')).toHaveCount(0);
  });
});

test('the notes stay shut, and unfetched, until one is opened', async ({ page, baseURL }, testInfo) => {
  const problems = watch(page, baseURL);
  const asked = [];
  page.on('request', (r) => r.url().includes('lessons') && asked.push(r.url()));
  await open(page);
  await skipDrawing(page);
  const wide = testInfo.project.name === 'desktop-chromium';
  if (!wide) await page.getByRole('button', { name: 'Parts', exact: true }).click();
  const noted = new Set(packed.notes.flatMap((n) => n.parts));
  for (const p of info.parts) {
    await pick(page, p.id);
    expect((await selected(page)).id).toBe(p.id);
    await expect(detail(page).locator('.note'), p.id).toHaveCount(noted.has(p.id) ? 1 : 0);
  }
  expect(asked).toEqual([]);
  for (const { parts, lines, sources, lesson: link } of packed.notes) for (const part of parts) {
    await pick(page, part);
    const row = detail(page).locator('.note');
    await expect(row.locator('dl')).toHaveCount(0);
    await row.locator('summary').click();
    await expect(row.locator('dt')).toHaveText(lines.map(([heading]) => heading));
    await expect(row.locator('dd')).toHaveText(lines.map(([, text]) => text));
    expect(await row.locator('a').evaluateAll((all) => all.map((a) => ({ title: a.textContent, url: a.getAttribute('href') })))).toEqual(sources);
    await expect(row.locator('.follow').filter({ visible: true })).toHaveCount(link ? 1 : 0);
    expect(await page.locator('#side').evaluate((e) => e.scrollWidth - e.clientWidth), part).toBe(0);
    await expect(row.locator('dl')).toBeInViewport();
  }
  expect(asked).toHaveLength(1);
  expect(problems).toEqual([]);
});

test('a link opens the page on the first step of its lesson', async ({ page, baseURL }) => {
  const problems = watch(page, baseURL);
  await open(page, `./#learn/${lesson.id}`);
  await skipDrawing(page);
  await expect(card(page).locator('h2')).toHaveText(lesson.steps[0].title);
  await settled(page);
  expect(await position(page)).toBe(lesson.steps[0].at);
  await button(page, 'End lesson').click();
  expect(await page.evaluate(() => location.hash)).toBe('');
  // What comes back is the page as it opens for anyone else.
  const after = await everything(page);
  expect(after).toMatchObject({ hidden: [], picture: { shownSets: null, only: null, selected: null, style: 'solid', lit: null, litSets: null, marks: null, quiet: false } });
  expect(await position(page)).toBe(0);
  await page.getByRole('button', { name: 'Fit view' }).click();
  expect(await everything(page)).toEqual(after);
  expect(problems).toEqual([]);
});

for (const { id, title, steps } of packed.lessons) {
  test(`${id} fits a phone at every step`, async ({ page, baseURL }, testInfo) => {
    test.skip(testInfo.project.name === 'desktop-chromium', 'phones only');
    const problems = watch(page, baseURL);
    await open(page, `./#learn/${id}`);
    await skipDrawing(page);
    const upright = testInfo.project.name === 'iphone-webkit';
    const heights = new Set();
    /** Readings too wide for their column, or a table or note too tall for its place. */
    const cut = () => page.locator('#data').evaluate((data) => [
      ...[...data.querySelectorAll('th, td')].filter((c) => c.scrollWidth > c.clientWidth).map((c) => c.textContent),
      ...(data.scrollHeight > data.clientHeight ? ['too tall'] : []),
    ]);
    for (const [i, step] of steps.entries()) {
      await test.step(step.title, async () => {
        await expect(card(page).locator('h2')).toHaveText(step.title);
        await expect(card(page).locator('h2')).toBeInViewport({ ratio: 1 });
        const reach = async () => {
          for (const control of [button(page, 'Back'), button(page, i < steps.length - 1 ? 'Next' : 'Finish'), page.locator('#play'), page.locator('#cycle'), button(page, 'End lesson')]) await expect(control).toBeInViewport({ ratio: 1 });
          expect(await page.locator('#side').evaluate((e) => e.scrollWidth - e.clientWidth)).toBe(0);
          expect(await cut()).toEqual([]);
          heights.add(await page.locator('#stage').evaluate((e) => e.clientHeight));
        };
        await reach();
        await doAll(page, step);
        await reach();
        await settled(page);
        const { frame = [] } = { ...step, ...step.ask?.after }.view;
        // An answer can bring in names and a new view together, and the view has to leave room for them.
        if (id === 'oil-pump' && !step.layers) expect((await underLabels(page)).filter((part) => frame.includes(part)), 'what the step is about, under a label').toEqual([]);
        const said = card(page).locator('.reply, .then').filter({ hasText: /./ });
        if (await said.count()) await expect(said.last()).toBeInViewport({ ratio: 0.9 });
        // A lesson with nothing to read keeps no room for it.
        if (id === 'oil-pump') expect(await page.locator('#data').evaluate((e) => e.clientHeight)).toBe(0);
        else expect(await page.locator('#data, #charts.one').evaluateAll((all) => Math.max(...all.map((e) => e.clientHeight)))).toBeGreaterThan(60);
        const chart = page.locator('#charts .wanted .plot');
        if (step.chart) expect(await chart.evaluate((e) => e.clientHeight)).toBeGreaterThan(55);
      });
      if (i < steps.length - 1) await button(page, 'Next').click();
    }
    // One height all the way through, or the engine would jump from step to step.
    expect(heights.size).toBe(1);
    const share = [...heights][0] / page.viewportSize().height;
    expect(share).toBeGreaterThan(upright ? 0.38 : 0.99);
    expect(problems).toEqual([]);
  });
}

test('a phone can leave a lesson, come back, and get its own view back', async ({ page, baseURL }, testInfo) => {
  test.skip(testInfo.project.name === 'desktop-chromium', 'phones only');
  const problems = watch(page, baseURL);
  await open(page);
  await skipDrawing(page);
  await setSlider(page, '#cycle', 123);
  await setSlider(page, '#explode', 30);
  const before = await everything(page);
  await page.getByRole('button', { name: 'Parts', exact: true }).click();
  await begin(page);
  await button(page, 'Next').click();
  await settled(page);
  await expect(page.locator('#open-parts')).toBeHidden();
  // Looking around brings up Restore view, clear of the buttons on either side of it.
  await page.evaluate(() => {
    const { camera, controls, stage } = window.explorer;
    camera.position.applyAxisAngle(camera.up, 0.7);
    controls.update();
    stage.draw();
  });
  const [tabs, restore, end] = await Promise.all([page.locator('#side-tabs'), page.locator('#restore'), button(page, 'End lesson')].map((b) => b.boundingBox()));
  expect(tabs.x + tabs.width).toBeLessThan(restore.x);
  expect(restore.x + restore.width).toBeLessThan(end.x);
  await page.locator('#restore').click();
  await expect(page.locator('#restore')).toBeHidden();
  // A part's card takes the place of the step, and leads back to it.
  await pick(page, 'piston');
  await expect(detail(page)).toBeVisible();
  await expect(detail(page).locator('.close')).toBeHidden();
  await detail(page).getByRole('button', { name: 'Back to lesson' }).click();
  await expect(card(page).locator('h2')).toHaveText(lesson.steps[1].title);
  // Pausing gives the explorer back, with the parts in their sheet.
  await tab(page, 'Parts');
  await expect(page.locator('#paused')).toBeVisible();
  await page.getByRole('button', { name: 'Close parts' }).click();
  await expect(page.locator('#sets')).toBeVisible();
  await page.locator('#open-parts').click();
  await page.locator('#resume').click();
  await expect(card(page).locator('h2')).toHaveText(lesson.steps[1].title);
  await button(page, 'End lesson').click();
  await page.getByRole('button', { name: 'Close parts' }).click();
  expect(await everything(page)).toEqual(before);
  expect(problems).toEqual([]);
});

test('runs a made-up lesson on a made-up assembly', async ({ page, baseURL }, testInfo) => {
  test.skip(testInfo.project.name !== 'desktop-chromium', 'once is enough');
  const problems = watch(page, baseURL);
  await page.route('**/models/index.json', (r) => r.fulfill({ json: { default: 'rig', models: [{ id: 'rig', file: 'rig.glb', lessons: 'rig.lessons.json', notes: ['base'] }] } }));
  await page.route('**/models/rig.glb', (r) => r.fulfill({ body: rig.glb({ sets: true }), contentType: 'model/gltf-binary' }));
  await page.route('**/models/rig.lessons.json', (r) => r.fulfill({ json: { lessons: [rig.lesson], notes: [rig.note] } }));
  await open(page);
  await page.locator('#groups .name', { hasText: 'Base plate' }).click();
  await detail(page).getByText('How it works').click();
  await expect(detail(page).locator('.note dl')).toHaveText('PurposeHolds <b>still</b>.');
  await detail(page).getByRole('button', { name: 'See it thin' }).click();
  await expect(card(page).locator('h2')).toHaveText('Thin');
  await button(page, 'End lesson').click();
  await detail(page).getByRole('button', { name: '‹ Parts' }).click();
  await begin(page, rig.lesson.title);
  expect((await visibleCopies(page)).sort()).toEqual(['slider.east', 'slider.west']);
  await expect(page.locator('#data tbody tr')).toHaveText(['Travel2.4 mm0.6 mm']);
  expect(await glows(page)).toEqual({}); // the second lane would be lit here, which would give it away
  await button(page, 'Lane east').click();
  await expect(page.locator('#data tbody tr').first()).toHaveText('LegBackOut');
  // A turn past the end of the cycle lands on its start, where the first lane lights up.
  await button(page, 'Next').click();
  await button(page, 'Go on').click();
  await settled(page);
  expect(await position(page)).toBe(0);
  await expect(card(page).locator('.then')).toHaveText('Back at the start.');
  expect(Object.keys(await glows(page))).toEqual(['slider.east']);
  // The whole cycle, back to where it began.
  await button(page, 'Next').click();
  await expect(card(page).locator('.then')).toHaveText('');
  await button(page, 'All the way').click();
  await expect.poll(() => position(page)).toBeGreaterThan(30);
  await settled(page);
  expect(await position(page)).toBe(10);
  await expect(card(page).locator('.then')).toHaveText('Once round.');
  // Side by side, the second lane is turned round to stand where the first does.
  await button(page, 'Next').click();
  const stands = await page.evaluate(() => {
    const { stage, model } = window.explorer;
    return stage.panes.map((set) => model.alone(set, stage.panes[0], () => model.part('slider').copies.find((c) => c.set === set).node.parent.parent.matrixWorld.toArray().map((v) => Math.round(v * 1e6) / 1e6 + 0)));
  });
  expect(stands[1]).toEqual(stands[0]);
  await button(page, 'Mixed').click();
  expect(await page.evaluate(() => window.explorer.stage.panes)).toBeNull();
  // A mark on a face of the plate, then each lane starting in turn.
  expect(await page.evaluate(() => window.explorer.model.part('base').copies[0].node.children.length)).toBe(1);
  await button(page, 'Next').click();
  for (const words of ['Lane east is first.', 'Lane west, 50 % after Lane east.']) {
    await button(page, 'On').click();
    await settled(page);
    await expect(card(page).locator('.slots + p')).toHaveText(words);
  }
  await expect(card(page).locator('.then')).toHaveText('Both.');
  // Another way up, one part fewer, a place to find, and then a block drawn over the slider. All of it answers the question.
  await button(page, 'Next').click();
  const under = () => page.evaluate(() => {
    const { model } = window.explorer;
    model.root.updateMatrixWorld(true);
    const mesh = model.columnMesh;
    return {
      up: model.root.position.clone().set(0, 0, 1).applyQuaternion(model.root.quaternion).toArray().map((v) => Number(v.toFixed(4)) + 0),
      filling: mesh && [mesh.scale.y, mesh.position.y - model.part('slider').copies[0].node.position.y].map((v) => Number(v.toFixed(3))),
    };
  });
  expect(await under()).toEqual({ up: [0, 0, 1], filling: null });
  await button(page, 'Plate off').click();
  await settled(page);
  expect(await under()).toEqual({ up: [0, 1, 0], filling: null });
  expect(await visibleCopies(page)).toEqual(['slider.east']);
  await expect(page.locator('#data')).toContainText('Hidden for now.');
  await button(page, 'Go there').click();
  await settled(page);
  expect(await position(page)).toBe(50);
  await expect(card(page).locator('.reply')).toHaveText('There it is.');
  await expect(page.locator('#labels span')).toHaveText(['Far end', 'Filling (drawn)']);
  expect(await under()).toEqual({ up: [0, 1, 0], filling: [0.5, 0.4] }); // from the top of the slider, and as short as it gets
  await setSlider(page, '#cycle', 0);
  expect((await under()).filling).toEqual([3.5, 0.4]);
  await button(page, 'Next').click();
  await settled(page);
  expect(await under()).toEqual({ up: [0, 0, 1], filling: null });
  // A slice of the plate: how far across it still reaches, and how much metal shows on each cut, which is a square.
  const thin = () => page.evaluate(() => {
    const { model } = window.explorer;
    const { node, meshes } = model.part('base').copies[0];
    const across = model.corners(['base']).map((p) => Number(p.x.toFixed(4)));
    const faces = node.children.filter((c) => c.isMesh && !meshes.includes(c)).map(({ geometry }) => {
      const { position } = geometry.attributes;
      const [a, b, c] = [0, 1, 2].map(() => node.position.clone());
      let area = 0;
      for (let i = 0; i < position.count; i += 3) {
        [a, b, c].forEach((p, k) => p.fromBufferAttribute(position, i + k));
        area += b.sub(a).cross(c.sub(a)).length() / 2;
      }
      return Number(area.toFixed(4));
    });
    return { reach: [Math.min(...across), Math.max(...across)], faces };
  });
  expect(await thin()).toEqual({ reach: [-0.204, 0.204], faces: [0.64, 0.64] });
  await button(page, 'Next').click();
  await settled(page);
  expect(await thin()).toEqual({ reach: [-0.4, 0.4], faces: [] });
  await card(page).getByRole('button', { name: 'Lane east and Lane west' }).click();
  await expect(page.locator('#labels span')).toHaveCount(2);
  await button(page, 'Finish').click();
  expect(await position(page)).toBe(0);
  expect(problems).toEqual([]);
});

test('the offline file runs a lesson with no network', async ({ page, context }, testInfo) => {
  test.skip(testInfo.project.name !== 'desktop-chromium', 'once is enough');
  const file = pathToFileURL(join(ROOT, 'dist/offline.html')).href;
  const problems = watch(page, file);
  await context.setOffline(true);
  await open(page, `${file}#learn/${lesson.id}`); // links work from a file too
  await expect(card(page).locator('h2')).toHaveText(lesson.steps[0].title);
  await settled(page);
  await skipDrawing(page);
  await button(page, 'Next').click();
  await button(page, 'Side by side').click();
  await button(page, 'Cylinder 6').click();
  await expect(page.locator('#data')).toContainText('Compression');
  await button(page, 'End lesson').click();
  await expect(page.locator('#sets')).toBeVisible();
  await begin(page); // and so does starting from the list
  await expect(card(page).locator('h2')).toHaveText(lesson.steps[0].title);
  await button(page, 'End lesson').click();
  await tab(page, 'Parts');
  await pick(page, 'crank');
  await detail(page).getByText('How it works').click();
  await expect(detail(page).locator('dl')).toBeVisible();
  expect(problems).toEqual([]);
});
