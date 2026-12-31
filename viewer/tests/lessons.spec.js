import { expect, test } from '@playwright/test';
import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { copies, drawAgain, glows, info, nameOf, offscreen, open, pickSet, pointOn, setOuter, setSlider, skipDrawing, visibleCopies, watch } from './helpers.js';
import * as rig from './two-parts.js';

const ROOT = fileURLToPath(new URL('../../', import.meta.url));
const packed = JSON.parse(readFileSync(join(ROOT, 'viewer/public/models/ls6.lessons.json'), 'utf8'));
const [lesson] = packed.lessons;
const { period, phases } = info.cycle;
const index = (id) => lesson.steps.findIndex((s) => s.id === id);
const setName = (set) => `${info.sets.label} ${set}`;
const own = (set, at) => (at - info.sets.items.find((s) => s.id === set).shift + period) % period;
const phaseOf = (set, at) => phases.find((p) => own(set, at) >= p.from && own(set, at) < p.to).label;
const shown = (channel, set, at) => `${channel.values[channel.shared ? at : own(set, at)].toFixed(channel.decimals).replace(/^-(0(\.0+)?)$/, '$1')}${channel.unit === '°' ? '°' : ` ${channel.unit}`}`;

const card = (page) => page.locator('#side-learn');
const button = (page, name) => card(page).getByRole('button', { name, exact: true });
const position = (page) => page.evaluate(() => window.explorer.model.position);
const tab = (page, name) => page.locator('#side-tabs').getByRole('button', { name }).click();

async function begin(page, title = lesson.title) {
  await tab(page, 'Learn');
  await card(page).getByRole('button', { name: title }).click();
}
async function goTo(page, id) {
  await begin(page);
  for (let i = 0; i < index(id); i++) await button(page, 'Next').click();
  await expect(card(page).locator('h2')).toHaveText(lesson.steps[index(id)].title);
}
/** Wait until neither the camera nor the crank is moving by itself. */
const settled = (page) => page.waitForFunction(() => !window.explorer.stage.flight && !window.explorer.playback.playing);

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
    size: [stage.wide, stage.high],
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
    test.skip(testInfo.project.name !== 'desktop-chromium', 'lessons need a wide screen');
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

  test('every step shows its own scene, values and labels', async ({ page }) => {
    await skipDrawing(page);
    await page.emulateMedia({ reducedMotion: 'reduce' }); // so nothing turns by itself
    await begin(page);
    for (const [i, step] of lesson.steps.entries()) {
      await expect(card(page).locator('h2')).toHaveText(step.title);
      await expect(card(page).locator('h2')).toBeFocused();
      await expect(card(page)).toContainText(step.text);
      await expect(card(page)).toContainText(`${i + 1} of ${lesson.steps.length}`);
      expect(await position(page)).toBe(step.at);
      const want = copies.filter(([id, set]) => step.parts.includes(id) && (!set || step.sets.includes(set)));
      expect((await visibleCopies(page)).sort()).toEqual(want.map(([id, set]) => nameOf(id, set)).sort());
      const { compare = [], labels = [] } = step;
      const rows = compare.map((id) => {
        const channel = info.channels.find((c) => c.id === id);
        const sets = channel?.shared ? [null] : step.sets; // one value for both
        return [channel?.label ?? lesson.phase, ...sets.map((set) => (channel ? shown(channel, set, step.at) : phaseOf(set, step.at)))].join('');
      });
      await expect(page.locator('#data thead th')).toHaveText(rows.length ? step.sets.map(setName) : []);
      await expect(page.locator('#data tbody tr')).toHaveText(rows);
      await expect(page.locator('#labels span')).toHaveText(labels.map((l) => new RegExp(`^${l.say ?? setName(l.set)}.?$`)));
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

  test('ending from any step puts back a view changed in every way', async ({ page }) => {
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
      await begin(page);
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

  test('going back and forth twice gives the same scenes', async ({ page }) => {
    await skipDrawing(page);
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await begin(page);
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

  for (const [width, height] of [[1366, 768], [1440, 900], [1920, 1080]]) {
    test(`every step fits a ${width} by ${height} window`, async ({ page }) => {
      await skipDrawing(page);
      await page.emulateMedia({ reducedMotion: 'reduce' });
      await page.setViewportSize({ width, height });
      const explore = await page.locator('#stage').evaluate((e) => e.clientHeight);
      await begin(page);
      const high = await page.locator('#stage').evaluate((e) => e.clientHeight);
      expect(high).toBeGreaterThan(explore * 1.1); // the view gets the room
      for (const [i, step] of lesson.steps.entries()) {
        // The longest the card gets.
        if (step.ask) await button(page, step.ask.choices[0].say).click();
        if (step.next) await button(page, 'Show me').click();
        if (step.pairs) await card(page).locator('.pairs button').first().click();
        const named = step.pairs ? 2 : (step.labels?.length ?? 0);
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
          const loose = at === step.at && !apart ? ['crank'] : ['crank', 'rod'];
          expect((await offscreen(page)).filter((name) => !loose.includes(name.split('.')[0])), `${step.id} at ${at}`).toEqual([]);
          const under = await page.evaluate(async () => {
            await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)));
            const hits = [];
            for (const box of document.querySelectorAll('#labels span')) {
              const { left, right, top, bottom } = box.getBoundingClientRect();
              for (let x = left; x <= right; x += (right - left) / 12) for (const y of [top, (top + bottom) / 2, bottom]) hits.push(window.explorer.partAt(x, y)?.id);
            }
            return [...new Set(hits.filter(Boolean))];
          });
          expect(under.filter((id) => !(apart && id === 'rod')), `under a label, ${step.id} at ${at}`).toEqual([]);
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

  test('the chalk marks turn with their sprockets: one comes back, the other is opposite', async ({ page }) => {
    await skipDrawing(page);
    await goTo(page, 'memory');
    const { marks, turn } = lesson.steps[index('memory')];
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
    await expect(card(page).locator('.then')).toHaveText(turn.then);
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

  // ----------------------------------------------------------------- links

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

  test('resizing keeps the view, and a window too narrow for the lesson pauses it', async ({ page }) => {
    await skipDrawing(page);
    await setSlider(page, '#explode', 25);
    const before = await everything(page);
    await goTo(page, 'predict');
    await settled(page);
    await page.setViewportSize({ width: 1000, height: 640 });
    await expect(page.locator('#restore')).toBeHidden();
    expect((await offscreen(page)).filter((name) => !name.startsWith('crank'))).toEqual([]);
    await page.setViewportSize({ width: 800, height: 900 });
    await expect(page.locator('#sets')).toBeVisible();
    await expect(page.locator('#labels span')).toHaveCount(0);
    await page.setViewportSize({ width: 1280, height: 720 });
    await page.locator('#resume').click();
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
});

test('a link opens the page on the first step of its lesson', async ({ page, baseURL }, testInfo) => {
  test.skip(testInfo.project.name !== 'desktop-chromium', 'lessons need a wide screen');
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

test('phones say what lessons need, and keep the explorer', async ({ page, baseURL }, testInfo) => {
  test.skip(testInfo.project.name === 'desktop-chromium', 'phones only');
  const problems = watch(page, baseURL);
  await open(page);
  await page.getByRole('button', { name: 'Parts', exact: true }).click();
  await tab(page, 'Learn');
  await expect(card(page)).toContainText('wider screen');
  await expect(card(page)).toContainText(lesson.title);
  await expect(card(page).getByRole('button')).toHaveCount(0);
  await tab(page, 'Parts');
  await expect(page.locator('#groups')).toBeVisible();
  // A shared link leads to the same line, not to a page that seems to ignore it.
  await page.goto(`./#learn/${lesson.id}`);
  await page.reload();
  await page.waitForFunction(() => window.explorer);
  await expect(card(page)).toContainText('wider screen');
  await expect(card(page)).toBeInViewport();
  expect(await page.evaluate(() => window.explorer.lesson.now)).toBeNull();
  expect(problems).toEqual([]);
});

test('runs a made-up lesson on a made-up assembly', async ({ page, baseURL }, testInfo) => {
  test.skip(testInfo.project.name !== 'desktop-chromium', 'once is enough');
  const problems = watch(page, baseURL);
  await page.route('**/models/index.json', (r) => r.fulfill({ json: { default: 'rig', models: [{ id: 'rig', file: 'rig.glb', lessons: 'rig.lessons.json' }] } }));
  await page.route('**/models/rig.glb', (r) => r.fulfill({ body: rig.glb({ sets: true }), contentType: 'model/gltf-binary' }));
  await page.route('**/models/rig.lessons.json', (r) => r.fulfill({ json: { lessons: [rig.lesson] } }));
  await open(page);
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
  await button(page, 'Next').click();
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
  expect(problems).toEqual([]);
});
