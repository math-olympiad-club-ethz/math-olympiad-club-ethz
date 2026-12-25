// End-to-end test, in headless Chromium (mobile emulation for the phone), of what the sticky header and row of
// filters, the bubbles and a phone ask of the site; then the home page (seal, committee, riddle of the day), the
// riddles page and the Events page.  The trackpad pinch: pinch.mjs.
// Needs a built site (python3 build.py --preview) and the engine bundle in site/static/busytex/.
//   node tests/e2e/phone-and-chrome.mjs
import { chromium, devices } from 'playwright';
import { spawnSync } from 'node:child_process';
import { existsSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { startServer } from '../lib/static-server.mjs';
import { pageData } from '../lib/page-data.mjs';

const ROOT = resolve(new URL('../../', import.meta.url).pathname);
const SITE = join(ROOT, 'site');
const CHECK_PDF = join(ROOT, 'tests', 'e2e', 'check_pdf.py');
if (!existsSync(join(SITE, 'static', 'busytex', 'manifest.json')) || !existsSync(join(SITE, 'problems.html'))) {
  console.log('The site or its engine bundle is missing. Build it once with:  python3 build.py --preview');
  process.exit(2);
}
// The problems of this build, from the index the page carries: never fixed numbers (on main, bank/leave_out.py may
// have left broken ones out)
const IDS = pageData(join(SITE, 'problems.html'), 'bank-data').index.problems.map(p => p.id);
const failures = [];
const check = (cond, msg) => { if (!cond) { failures.push(msg); console.log('  ✗ ' + msg); } else console.log('  ✓ ' + msg); };

const server = await startServer(SITE);
const base = `http://127.0.0.1:${server.port}`;
const browser = await chromium.launch();
const errors = [];
const watch = (page) => {
  page.on('pageerror', e => errors.push('pageerror: ' + e.message));
  page.on('console', m => { if (m.type() === 'error') errors.push(m.text()); });
  return page;
};
const engineFiles = /\/static\/busytex\/(busytex|club)/;
const phone = () => browser.newContext({ ...devices['iPhone 14'] });      // touch, a coarse pointer, 390 px wide
const ROWS = '#bank-results > li:not([hidden])';
const showAll = async (p) => { await p.waitForSelector('html[data-ready]'); if (!(await p.locator(ROWS).count())) await p.locator('#bank-tree-topics .tt-name[data-slug=""]').click(); await p.waitForSelector(ROWS); };
const longTag = 'arithmetic-functions';
const innerHeightOf = p => p.viewportSize().height;
const lose = r => r.abort();                                  // a route: the file does not come
// the page has stopped moving: 40 frames at the same place
const atRest = p => p.evaluate(() => new Promise(done => {
  let y = scrollY, still = 0;
  (function look() { if (scrollY === y) still++; else { y = scrollY; still = 0; } if (still > 40) done(); else requestAnimationFrame(look); })();
}));

try {
  console.log('1. the engine is downloaded only when asked for');
  {
    const c = await phone();
    const p = watch(await c.newPage());
    const asked = [];
    p.on('request', r => { if (engineFiles.test(r.url())) asked.push(r.url()); });
    await p.goto(`${base}/problems.html`);
    await showAll(p);
    await p.locator('#bank-results > li:not([hidden]) .bank-check').first().check();
    await p.waitForTimeout(800);
    check(asked.length === 0, `on a phone, a tick starts no download of the engine (${asked.length} requests)`);
    // the Propose page needs the engine to send (the PDF), so its sheet follows the text on a phone too: only a
    // visitor who saves data waits for "Show it typeset"
    const saving = watch(await c.newPage());
    await saving.addInitScript(() => Object.defineProperty(Navigator.prototype, 'connection', { get: () => ({ saveData: true, effectiveType: '4g' }) }));
    saving.on('request', r => { if (engineFiles.test(r.url())) asked.push(r.url()); });
    await saving.goto(`${base}/propose.html`);
    await saving.waitForFunction(() => document.documentElement.hasAttribute('data-ready'));
    await saving.waitForTimeout(100);
    await saving.fill('#pp-statement', 'A statement.');
    await saving.waitForTimeout(1200);
    check(asked.length === 0 && await saving.locator('#pp-typeset').isVisible(),
      `on a phone that saves data, typing starts no download (${asked.length} requests): the sheet offers "Show it typeset"`);
    await saving.close();

    // Create downloads the engine; on the next visit a tick starts the stored one
    await p.goto(`${base}/problems.html?sel=${IDS[0]}`);
    await p.waitForFunction(() => document.documentElement.hasAttribute('data-ready'));
    await p.click('#bank-create');
    await p.waitForSelector('#bank-out a[download$=".pdf"]', { timeout: 240000 });
    await p.waitForTimeout(1500);                               // the last engine file is stored while the PDF is shown
    await p.goto(`${base}/problems.html`);
    await showAll(p);
    const before = asked.length;
    await p.locator('#bank-results > li:not([hidden]) .bank-check').first().check();
    await p.waitForFunction(() => !!window.bank.C._state.worker, null, { timeout: 5000 }).catch(() => {});
    check(await p.evaluate(() => !!window.bank.C._state.worker) && asked.length === before, 'on a phone, a tick starts an engine already stored here, with no download');
    // the finished PDF comes to the screen, past a long list whose rows have not been drawn yet
    for (const [width, height] of [[390, 664], [360, 640]]) {
      await p.setViewportSize({ width, height });
      await p.goto(`${base}/problems.html?a=*&sel=${IDS[0]}-${IDS[2]}`);
      await p.waitForSelector(ROWS);
      await p.click('#bank-create');
      await p.waitForSelector('#bank-out a[download$=".pdf"]', { timeout: 240000 });
      await atRest(p);
      const at = await p.evaluate(() => ({ top: document.getElementById('bank-out').getBoundingClientRect().top, head: document.querySelector('.site-head').getBoundingClientRect().bottom, list: document.getElementById('bank-results').offsetHeight }));
      check(at.top >= at.head && at.top < height / 2, `on a phone of ${width} x ${height}, Create brings the PDF to the screen, past a list ${at.list} px long (its card at ${Math.round(at.top)})`);
    }
    await c.close();

    const d = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const q = watch(await d.newPage());
    const askedD = [];
    q.on('request', r => { if (engineFiles.test(r.url())) askedD.push(r.url()); });
    await q.goto(`${base}/problems.html`);
    await showAll(q);
    await q.hover('#bank-create', { force: true });
    await q.waitForTimeout(500);
    check(askedD.length === 0, `the pointer on a disabled Create starts no download (${askedD.length} requests)`);
    await d.close();
  }

  console.log('2. the bubbles');
  {
    const c = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const p = watch(await c.newPage());
    await p.goto(`${base}/problems.html?a=analysis&s=full`);
    await p.waitForSelector('.bank-filter-x[data-filter="solved"]');
    await p.locator('.bank-filter-x[data-filter="solved"]').click();
    await p.mouse.move(640, 700);
    await p.waitForTimeout(250);
    check(!(await p.locator('.tip').isVisible().catch(() => false)) && !(await p.locator('.bank-filter.is-on').count()), 'clearing a filter with its × opens no bubble');
    const chip = p.locator('#bank-results > li:not([hidden]) .bank-chip-unrated').first();
    if (await chip.count()) {
      await chip.click();
      check(await p.locator('.tip').isVisible(), 'a click on a plain tag opens its bubble');
      await p.fill('#bank-search', 'zzzzzzzz');
      await p.waitForTimeout(150);
      const r = await p.evaluate(() => { const t = document.querySelector('.tip'); return t && !t.hidden ? t.getBoundingClientRect().top : null; });
      check(r === null, 'a bubble whose row is filtered away by typing goes at once');
    } else check(true, 'no unrated problem in Analysis (the bubble of a plain tag not tested)');

    // the bubble under a tag covers the next title: a mouse on its way there goes through it
    await p.goto(`${base}/problems.html?a=*`);
    await p.waitForSelector(ROWS);
    let spot = null;
    for (let k = 0; k < 12 && !spot; k++) {
      const tag = p.locator(ROWS).nth(k).locator('[data-tip]:not([data-tip=""])').first();
      if (!(await tag.count())) continue;
      await tag.hover();
      await p.waitForSelector('.tip:not([hidden])');
      spot = await p.evaluate(([rows, k]) => {
        const next = document.querySelectorAll(rows)[k + 1].querySelector('.bank-row-title'), t = next.querySelector('.bank-title').getBoundingClientRect(), b = document.querySelector('.tip').getBoundingClientRect();
        const left = Math.max(t.left, b.left), right = Math.min(t.right, b.right), top = Math.max(t.top, b.top), bottom = Math.min(t.bottom, b.bottom);
        return right - left > 4 && bottom - top > 4 ? { x: (left + right) / 2, y: (top + bottom) / 2, k: k + 1 } : null;
      }, [ROWS, k]);
    }
    if (spot) {
      await p.mouse.move(spot.x, spot.y);
      await p.mouse.down(); await p.mouse.up();
      const opened = await p.locator(ROWS).nth(spot.k).locator('.bank-row-title').getAttribute('aria-expanded');
      check(opened === 'true' && !(await p.locator('.tip').isVisible()), 'a title under the bubble of the tag above it takes the click: its statement opens, the bubble goes');
    } else check(false, 'no bubble covers the next title in the first 12 rows: the click through a bubble is not tested');
    await c.close();
  }

  console.log('3. what is stuck hides nothing');
  {
    const c = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const p = watch(await c.newPage());
    await p.goto(`${base}/problems.html?sel=${IDS[0]}-${IDS[4]}`);
    await showAll(p);
    // the whole tree unfolded makes the page long enough to scroll
    for (let i = 0; i < 4; i++) await p.evaluate(() => document.querySelectorAll('#bank-tree-topics .tt-tg[aria-expanded="false"]').forEach(b => b.click()));
    await p.waitForTimeout(350);
    await p.evaluate(() => window.scrollTo(0, 1200));          // well inside the tree: at the very end of the page the list leaves with it
    await p.waitForFunction(() => document.getElementById('bank-tools').classList.contains('is-stuck'), null, { timeout: 3000 }).catch(() => {});
    const stuck = await p.evaluate(() => {
      const b = document.getElementById('bank-tools').getBoundingClientRect(), h = document.querySelector('.site-head').getBoundingClientRect();
      const panel = document.getElementById('bank-tree-panel').getBoundingClientRect();
      return { barTop: b.top, barBottom: b.bottom, headBottom: h.bottom, cls: document.getElementById('bank-tools').className, panelTop: panel.top, scrolled: scrollY };
    });
    check(stuck.scrolled > 500 && Math.abs(stuck.barTop - stuck.headBottom) < 1 && /is-stuck/.test(stuck.cls), 'scrolled down, the row of filters sticks right under the header, and knows it');
    check(stuck.panelTop >= stuck.barBottom - 1 && stuck.panelTop < innerHeightOf(p), `and the list stays in sight under it (its top at ${Math.round(stuck.panelTop)}, the row ends at ${Math.round(stuck.barBottom)})`);
    await p.click('#bank-order-btn');
    await p.waitForFunction(() => { const t = document.getElementById('bank-order').getBoundingClientRect().top; return t >= 0 && t < innerHeight; }, null, { timeout: 3000 }).catch(() => {});
    const order = await p.evaluate(() => { const r = document.getElementById('bank-order').getBoundingClientRect(); return { top: r.top, bottom: r.bottom, h: innerHeight }; });
    check(order.top >= 0 && order.top < order.h, `PDF order pressed in the stuck row brings its panel into view (top ${Math.round(order.top)})`);
    await p.click('#bank-order-btn');

    // the texts are held back, so that a PDF is on its way for a while
    await c.route(/bodies\.json/, async r => { await new Promise(res => setTimeout(res, 2500)); await r.continue(); });
    await p.setViewportSize({ width: 1000, height: 800 });
    await p.evaluate(() => window.scrollTo(0, 2000));
    await p.waitForTimeout(100);
    await p.click('#bank-create');
    await p.waitForFunction(() => document.getElementById('bank-status').textContent.length > 0);
    await p.evaluate(() => window.scrollBy(0, 400));
    await p.waitForTimeout(300);
    const seen = await p.evaluate(() => {
      const s = document.getElementById('bank-status'), r = s.getBoundingClientRect();
      const hit = document.elementFromPoint(r.left + 20, r.top + r.height / 2);
      return { text: s.textContent, onTop: !!hit && (hit === s || s.contains(hit)) };
    });
    check(seen.onTop, `the status can be read under the row while a PDF is made ("${seen.text}")`);
    await p.click('#bank-cancel');
    await p.waitForFunction(() => document.getElementById('bank-status').textContent === 'Cancelled.', null, { timeout: 1000 }).catch(() => {});
    check(await p.evaluate(() => document.getElementById('bank-status').textContent === 'Cancelled.'), 'Cancel works at once, even while the texts are loading');
    await c.close();

    const land = await browser.newContext({ ...devices['iPhone 14 landscape'] });
    const l = watch(await land.newPage());
    await land.route(/bodies\.json/, async r => { await new Promise(res => setTimeout(res, 2500)); await r.continue(); });
    await l.goto(`${base}/problems.html?sel=${IDS[0]}-${IDS[1]}`);
    await showAll(l);
    await l.evaluate(() => window.scrollTo(0, 1500));
    await l.click('#bank-create');
    await l.waitForFunction(() => document.getElementById('bank-status').textContent.length > 0);
    await l.waitForTimeout(400);
    const prog = await l.evaluate(() => {
      const s = document.getElementById('bank-status'), r = s.getBoundingClientRect();
      const hit = document.elementFromPoint(r.left + 20, r.top + r.height / 2);
      return { top: r.top, h: innerHeight, onTop: !!hit && (hit === s || s.contains(hit)) };
    });
    check(prog.top >= 0 && prog.top < prog.h && prog.onTop, `a phone in landscape: the progress of a PDF stays on screen (at ${Math.round(prog.top)} of ${prog.h})`);
    await land.close();

    for (const [what, options] of [['a phone in landscape', devices['iPhone 14 landscape']], ['a page zoomed to 200 %', { viewport: { width: 640, height: 400 } }], ['a window 500 px high', { viewport: { width: 844, height: 500 } }]]) {
      const low = await browser.newContext(options);
      const m = watch(await low.newPage());
      await m.goto(`${base}/problems.html?a=*&sel=${IDS[0]}-${IDS[1]}`);
      await m.waitForSelector(ROWS);
      const cut = [], words = await m.evaluate(() => [...document.querySelectorAll('.bank-filter-word')].map(w => w.dataset.filter));
      for (const word of words) {
        await m.evaluate(() => window.scrollTo({ top: 0, behavior: 'instant' }));
        await m.click(`.bank-filter-word[data-filter="${word}"]`);
        await atRest(m);
        const seen = await m.evaluate(() => {
          const bar = document.getElementById('bank-actions'), menu = document.getElementById('bank-menu'), r = menu.getBoundingClientRect(), f = document.activeElement.getBoundingClientRect();
          const top = document.querySelector('.site-head').getBoundingClientRect().bottom, bottom = getComputedStyle(bar).position === 'fixed' ? bar.getBoundingClientRect().top : innerHeight;
          return { ok: r.top >= top && r.bottom <= bottom && menu.contains(document.activeElement) && f.top >= r.top && f.bottom <= r.bottom, at: `${Math.round(r.top)} to ${Math.round(r.bottom)}, screen ${Math.round(top)} to ${Math.round(bottom)}` };
        });
        if (!seen.ok) cut.push(`${word} (${seen.at})`);
        await m.keyboard.press('Escape');
      }
      check(words.length > 4 && !cut.length, `${what}: every filter opens its menu on the screen, the keyboard in it${cut.length ? ': not ' + cut.join('; ') : ''}`);
      await low.close();
    }

    const small = await browser.newContext({ viewport: { width: 1280, height: 560 } });
    const q = watch(await small.newPage());
    await q.goto(`${base}/problems.html`);
    await showAll(q);
    await q.waitForTimeout(150);
    const blocked = await q.evaluate(() => {
      const box = document.getElementById('bank-search'), r = box.getBoundingClientRect();
      const hit = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
      return { covered: r.top > 0 && r.bottom < innerHeight && hit !== box, stuck: document.getElementById('bank-tools').classList.contains('is-stuck') };
    });
    check(!blocked.covered && !blocked.stuck, 'a row that has not stuck yet covers nothing above it: the search bar can be clicked');
    await small.close();
  }

  console.log('4. a phone');
  {
    const c = await phone();
    const p = watch(await c.newPage());
    await p.goto(`${base}/problems.html?a=${longTag}`);
    await p.waitForSelector('#bank-topicline:not([hidden])');
    const w = await p.evaluate(() => {
      const x = document.getElementById('bank-topicline').getBoundingClientRect();
      return { sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, xRight: x.right, win: innerWidth, tree: document.getElementById('bank-tree-topics').hidden, rows: document.querySelectorAll('#bank-results > li:not([hidden])').length };
    });
    check(w.sw <= w.cw && w.xRight <= w.win && w.tree && w.rows > 0, `a link to a topic with a long name: the tree is folded into one line that wraps, its list under it, and the page stays ${w.cw} px wide`);
    await p.goto(`${base}/propose.html`);
    const sizes = await p.evaluate(() => [...document.querySelectorAll('input:not([type=checkbox]):not([type=radio]):not([type=range]), select, textarea')].filter(e => e.offsetParent && parseFloat(getComputedStyle(e).fontSize) < 16).map(e => e.id));
    check(sizes.length === 0, `no field under 16 px, which would make an iPhone zoom${sizes.length ? ': ' + sizes.join(', ') : ''}`);
    // a finger's 44 px around the middle of a target, drawn or not, are that target's and no other's
    const small = [];
    let fingers = 0;
    for (const [path, there, targets] of [['index.html', '#riddle[data-riddle]', '.fold > summary'], ['riddles.html#june', '#june [data-loaded="yes"]', '.riddle-months a, .fold > summary'],
      ['events.html', 'html[data-ready]', '.event-make, .carousel-btn']]) {
      await p.goto(`${base}/${path}`);
      await p.waitForSelector(there);
      const seen = await p.evaluate(targets => [...document.querySelectorAll(targets)].filter(t => t.checkVisibility()).map(t => {
        t.scrollIntoView({ block: 'center', behavior: 'instant' });
        const r = t.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
        return { name: t.innerText.trim() || t.ariaLabel, mine: [[0, -21], [0, 21], [-21, 0], [21, 0]].every(([a, b]) => t.contains(document.elementFromPoint(x + a, y + b))) };
      }), targets);
      fingers += seen.length;
      small.push(...new Set(seen.filter(t => !t.mine).map(t => t.name)));
    }
    check(fingers > 20 && !small.length, `a finger gets 44 px of its own for each month, fold and arrow, for Paper and for Solutions (${fingers} targets${small.length ? '; not for ' + small.join(', ') : ''})`);
    await c.close();

    for (const width of [320, 345, 374, 375, 390]) {
      const n = await browser.newContext({ ...devices['iPhone 14'], viewport: { width, height: 700 } });
      const q = watch(await n.newPage());
      await q.goto(`${base}/index.html`);
      const m = await q.evaluate(() => {
        const s = document.querySelector('.brand').getBoundingClientRect(), u = document.querySelector('.site-nav ul').getBoundingClientRect();
        const w = document.querySelector('.seal-word'), scale = w.getScreenCTM().a;
        return { overlap: !(s.right <= u.left || s.bottom <= u.top), wide: document.documentElement.scrollWidth - document.documentElement.clientWidth, head: getComputedStyle(document.querySelector('.site-head')).position,
          word: +(parseFloat(getComputedStyle(w).fontSize) * scale).toFixed(1) };
      });
      check(!m.overlap && m.wide <= 0 && m.head === 'fixed', `at ${width} px the header's words do not cover the seal, it stays on screen, and the page is no wider than the phone`);
      check(m.word >= 12, `at ${width} px "Exclusive sponsor" can be read in the seal (${m.word} px)`);
      await n.close();
    }
  }

  console.log('4b. nothing jumps on arrival');
  for (const [path, most] of [['problems.html', 0.02], ['problems.html?a=analysis', 0.05], ['index.html', 0.02], ['events.html', 0.02], ['riddles.html', 0.02], ['riddles.html#june', 0.05], ['propose.html', 0.02]]) {
    const c = await phone();
    const p = watch(await c.newPage());
    await p.route(/\/riddles\/months\//, async r => { await p.waitForFunction(() => performance.getEntriesByType('paint').length); await r.continue(); });     // seen without the month first
    // each shift with what moved (its id, class or tag, and from where to where), so that a failure names the element
    await p.addInitScript(() => {
      window.__cls = 0; window.__moved = [];
      const name = n => !n ? '?' : n.nodeType !== 1 ? `text in ${name(n.parentElement)}` : n.id ? '#' + n.id : n.className && typeof n.className === 'string' ? '.' + n.className.trim().split(/\s+/).join('.') : n.nodeName.toLowerCase();
      new PerformanceObserver(l => {
        for (const e of l.getEntries()) {
          window.__cls += e.value;
          window.__moved.push(`${e.value.toFixed(4)} at ${Math.round(e.startTime)} ms: ` + (e.sources || []).slice(0, 3)
            .map(s => `${name(s.node)} y ${Math.round(s.previousRect.y)}→${Math.round(s.currentRect.y)}, h ${Math.round(s.previousRect.height)}→${Math.round(s.currentRect.height)}`).join('; '));
        }
      }).observe({ type: 'layout-shift', buffered: true });
    });
    await p.goto(`${base}/${path}`);
    await p.waitForTimeout(1200);
    const { cls, moved } = await p.evaluate(() => ({ cls: window.__cls, moved: window.__moved }));
    check(cls < most, `${path} on a phone: layout shift ${cls.toFixed(4)} (under ${most})` + (cls < most ? '' : ` [${moved.join(' | ')}]`));
    await c.close();
  }

  {
    // the web fonts arrive late: the goals keep the lines they had in the fallback font, at the widths where the longest
    // just fits
    const c = await phone();
    const p = watch(await c.newPage());
    let go;
    const gate = new Promise(done => { go = done; });
    await p.route(/\.woff2/, async r => { await gate; await r.continue(); });
    await p.goto(`${base}/index.html`, { waitUntil: 'domcontentloaded' });
    const goals = async () => { const high = []; for (const width of [390, 393]) { await p.setViewportSize({ width, height: 700 }); high.push(await p.evaluate(() => document.querySelector('.goals').offsetHeight)); } return high.join(); };
    const local = await p.evaluate(() => Promise.all(['MOC Georgia', 'MOC Times', 'MOC Noto'].map(f => document.fonts.load(`18px "${f}"`).then(l => l.length > 0, () => false))));
    const before = await goals();
    go();
    await p.waitForFunction(() => [...document.fonts].some(f => /MOC Serif/.test(f.family) && f.status === 'loaded'));
    const after = await goals();
    if (local.some(Boolean)) check(before === after, `the goals of the home page take the same room before and after the web fonts, 390 and 393 px wide (${before} px high, then ${after})`);
    else check(true, 'no fallback font of the site is on this machine: the arrival of the web fonts is not tested');
    await c.close();
  }

  console.log('5. the theme fade');
  {
    const c = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const p = watch(await c.newPage());
    await p.goto(`${base}/index.html`);
    await p.click('#theme-toggle');
    await p.waitForTimeout(100);
    await p.mouse.click(...(await p.evaluate(() => { const r = document.querySelector('.site-nav a[href="problems.html"]').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })));
    await p.waitForURL(/problems\.html/, { timeout: 3000 }).catch(() => {});
    check(/problems\.html/.test(p.url()), 'a click during the theme fade is not lost: the link opens');
    await c.close();
  }

  console.log('6. the sheet of the propose page');
  {
    const c = await browser.newContext({ viewport: { width: 1280, height: 800 } });
    const p = watch(await c.newPage());
    await p.goto(`${base}/index.html`);
    await p.click('#site-nav a[href="propose.html"]');
    await p.waitForFunction(() => document.documentElement.hasAttribute('data-ready'));
    const length0 = await p.evaluate(() => history.length);
    const typeset = () => p.waitForFunction(() => window.propose.upToDate() && document.getElementById('pp-preview-status').dataset.state === 'ok', null, { timeout: 120000 });
    await p.fill('#pp-statement', 'First statement.');
    await typeset();
    await p.fill('#pp-statement', 'Second statement.');
    await typeset();
    await p.waitForTimeout(1500);
    check((await p.evaluate(() => history.length)) === length0 && await p.locator('#pp-pages canvas').count() >= 1, 'the sheet follows the text and adds nothing to the history of the tab: one Back leaves the page');
    await c.close();
  }

  console.log('7. the page for a wrong address');
  {
    const p = await browser.newPage(), wrong = `${base}/no/such/page.html`, lost = [];
    p.on('response', r => { if (!r.ok() && r.url() !== wrong) lost.push(r.url()); });
    const answer = await p.goto(wrong, { waitUntil: 'networkidle' });
    check(answer.status() === 404 && !lost.length && (await p.evaluate(() => getComputedStyle(document.querySelector('.site-head')).position)) === 'fixed',
      `at any depth it has its style and all its files${lost.length ? ': not ' + lost.join(', ') : ''}`);
    const links = await p.evaluate(() => [...new Set([...document.querySelectorAll('a[href]')].map(a => a.href).filter(h => h.startsWith(location.origin)))]);
    const dead = [];
    for (const u of links) if (!(await p.request.get(u)).ok()) dead.push(u);
    check(links.length >= 4 && !dead.length, `its ${links.length} links lead to pages${dead.length ? ': not ' + dead.join(', ') : ''}`);
    const picture = new URL(await p.getAttribute('meta[property="og:image"]', 'content'));
    check(picture.origin === 'https://ethmathclub.ch' && existsSync(join(SITE, picture.pathname)), `the picture of a link's preview is asked for where the site is, and is there (${picture})`);
    await p.close();
  }

  console.log('8. the home page: the seal and the committee');
  {
    const MOVING = ['.seal-orbit', '.seal-tri', '.seal-sq'];
    const seal = p => p.evaluate(sel => {
      const logo = document.querySelector('.sponsor-logo'), art = document.querySelector('.seal-art').getBoundingClientRect();
      return {
        turned: sel.map(s => getComputedStyle(document.querySelector(s)).transform),
        undrawn: [...document.querySelectorAll('.seal-art [pathLength]')].filter(e => parseFloat(getComputedStyle(e).strokeDashoffset) > 0).length,
        // lines, not a picture: sharp at any zoom; and after the lines of the seal in the page, so in front of them
        drawn: logo.matches('svg') && !!logo.querySelector('path') && !getComputedStyle(logo).backgroundImage.includes('url'),
        front: !!(document.querySelector('.seal-lines').compareDocumentPosition(logo) & Node.DOCUMENT_POSITION_FOLLOWING),
        sized: [...document.querySelectorAll('.seal-art svg')].every(s => { const r = s.getBoundingClientRect(); return r.width > 0 && r.left >= art.left - 1 && r.right <= art.right + 1 && r.top >= art.top - 1 && r.bottom <= art.bottom + 1; }),
        // the seal's upright line where it comes down onto the logo (it meets the n of "Jane"): a strip 5 px wide around it,
        // from 40 units of the seal above the middle (the seal is 644 across) down to the middle
        strip: { x: Math.round(art.left + art.width / 2) - 2, y: Math.floor(art.top + art.height / 2 - 40 * art.width / 644), width: 5, height: Math.ceil(40 * art.width / 644) },
        unit: art.width / 644,
      };
    }, MOVING);
    const SHARP = 3;                                  // device pixels for a px: the gap looked for is under 2 px
    const open = async options => {
      const c = await browser.newContext({ viewport: { width: 1280, height: 800 }, deviceScaleFactor: SHARP, ...options });
      const p = watch(await c.newPage());
      await p.goto(`${base}/index.html`);
      return { c, p };
    };
    // Down a strip of the page: the last row that has the amber of the seal's lines before the first row that has the
    // black of the logo, and how many rows of bare paper lie between the two (device pixels).
    const reader = await (await browser.newContext()).newPage();
    const reach = async (p, strip) => reader.evaluate(async shot => {
      const i = new Image(); i.src = 'data:image/png;base64,' + shot; await i.decode();
      const c = document.createElement('canvas'); c.width = i.width; c.height = i.height;
      const g = c.getContext('2d'); g.drawImage(i, 0, 0);
      const d = g.getImageData(0, 0, c.width, c.height).data;
      let line = -1, logo = -1;
      for (let y = 0; y < c.height && logo < 0; y++) for (let x = 0; x < c.width; x++) {
        const k = (y * c.width + x) * 4, [r, gr, b] = [d[k], d[k + 1], d[k + 2]];
        if (r < 90 && gr < 90 && b < 90) { logo = y; break; }
        if (r > 100 && r - b > 70) line = y;
      }
      return { line, logo, gap: logo - line - 1 };
    }, (await p.screenshot({ clip: strip })).toString('base64'));
    const { c, p } = await open({});
    await p.waitForTimeout(3200);                    // drawn in 2.75 s
    const a = await seal(p);
    await p.waitForTimeout(500);
    const b = await seal(p);
    check(a.undrawn === 0 && MOVING.every((_, i) => a.turned[i] !== 'none' && a.turned[i] !== b.turned[i]), `the seal is drawn, then moves: the circles go round, the triangle and the square turn (${a.undrawn} lines not drawn)`);
    check(a.drawn && a.front, 'the sponsor\'s logo is drawn in lines, so sharp however far the page is magnified, and it is in front of the seal');
    const met = await reach(p, a.strip), clear = met.gap / SHARP / a.unit;      // in units of the seal
    check(met.line >= 0 && met.logo > met.line && clear >= 1 && clear <= 6, `a line of the seal goes on until it nearly touches the logo, and stops: ${clear.toFixed(1)} units of bare paper between the upright line and the letter under it (1 to 6)`);
    check(a.sized, 'each picture of the seal has its place inside the seal (one with no place of its own would be drawn at the browser\'s size)');
    const word = await p.evaluate(() => {
      const box = s => document.querySelector(s).getBoundingClientRect(), ring = box('.seal-ring circle'), t = box('.seal-word'), hex = box('.seal-hex polygon');
      return { text: document.querySelector('.seal-word').textContent, inside: t.top > hex.bottom && t.bottom < ring.bottom && t.left > ring.left && t.right < ring.right,
        said: document.querySelector('.seal figcaption').textContent, mark: document.querySelector('.brand').getAttribute('aria-current') };
    });
    check(word.text === 'Exclusive sponsor' && word.inside && word.said === 'Exclusive sponsor', '"Exclusive sponsor" is written inside the circle, under the hexagon, as on a seal (and a screen reader is told it)');
    check(word.mark === 'page', 'on the home page the header\'s seal is marked as the page you are on, as a word of the header is on its own page');

    const team = () => p.evaluate(() => {
      const box = e => e.getBoundingClientRect(), mid = r => [r.left + r.width / 2, r.top + r.height / 2];
      const fig = document.querySelector('.team-fig'), posts = {};
      const people = [...fig.querySelectorAll('.team-dot')].map(d => ({ at: mid(box(d)), name: d.parentNode.querySelector('.team-name').textContent, alone: d.parentNode.querySelector('.team-post')?.textContent }));
      for (const ring of fig.querySelectorAll('.team-ring')) {            // whoever is on a circle holds its post
        const r = box(ring), [x, y] = mid(r);
        posts[ring.parentNode.querySelector(':scope > .team-post').textContent] = people.filter(q => Math.abs(Math.hypot(q.at[0] - x, q.at[1] - y) - r.width / 2) < 0.75).map(q => q.name).sort();
      }
      for (const shade of fig.querySelectorAll('.team-shade')) {          // whoever is at a corner of a shaded triangle holds its post
        const m = shade.getScreenCTM(), corners = [...shade.points].map(pt => [m.a * pt.x + m.c * pt.y + m.e, m.b * pt.x + m.d * pt.y + m.f]);
        posts[shade.parentNode.querySelector('.team-post').textContent] = people.filter(q => corners.some(([x, y]) => Math.hypot(q.at[0] - x, q.at[1] - y) < 0.75)).map(q => q.name).sort();
      }
      for (const q of people) if (q.alone) posts[q.alone] = [q.name];
      const list = {};
      for (const d of document.querySelectorAll('.team > div')) { const names = [...d.querySelectorAll('.nm')].map(n => n.textContent); list[d.querySelector('dt').textContent] = (names.length ? names : [d.querySelector('dd').textContent]).sort(); }
      const sorted = o => JSON.stringify(Object.keys(o).sort().map(k => [k, o[k]]));
      return { same: sorted(posts) === sorted(list), posts: sorted(posts), list: sorted(list), fig: box(fig).width, listWidth: box(document.querySelector('.team')).width, wide: document.documentElement.scrollWidth - innerWidth };
    });
    const folded = await p.evaluate(() => ({ more: document.querySelector('details.more').open, teams: document.querySelector('details.teams').open,
      shown: document.querySelector('.about .prose > p').textContent, hidden: !document.querySelector('details.more > p').checkVisibility() && !document.querySelector('.team-fig').checkVisibility() }));
    check(!folded.more && !folded.teams && folded.hidden && folded.shown.startsWith('We are a group'), 'the home page shows the essentials: one sentence of what we are, the four posts; the rest of the text and the teams wait behind a click');
    await p.click('details.teams > summary');
    const wide = await team();
    check(wide.same, 'the figure of the committee says what the list says: who is on a circle holds its post, and the two who hold both are where the circles meet' + (wide.same ? '' : ` [figure ${wide.posts} | list ${wide.list}]`));
    check(wide.fig > 700 && wide.listWidth <= 1 && wide.wide <= 0, `on a wide screen the figure is shown (${Math.round(wide.fig)} px) and the list is left to screen readers`);
    await p.setViewportSize({ width: 390, height: 800 });
    const narrow = await team();
    check(narrow.fig === 0 && narrow.listWidth > 200 && narrow.wide <= 0, `on a phone the list is shown (${Math.round(narrow.listWidth)} px wide), not the figure`);
    const lead = async () => p.evaluate(() => [...document.querySelectorAll('.officers > div')].filter(d => d.checkVisibility()).map(d => d.querySelector('dt').textContent + ': ' + d.querySelector('dd').textContent));
    const leadNarrow = await lead();
    await p.setViewportSize({ width: 1280, height: 800 });
    const leadWide = await lead();
    check(leadWide.length === 4 && leadNarrow.length === 4 && leadWide[0] === 'Co-founder & President: Antoine du Fresne' && leadWide[1] === 'Treasurer: Spas Dimitrov',
      `the four posts of one person each are shown first, in large, wide and on a phone (${leadWide.join('; ')})`);
    await c.close();

    const still = await open({ reducedMotion: 'reduce' });
    await still.p.waitForTimeout(300);
    const s = await seal(still.p);
    check(s.undrawn === 0 && s.turned.every(t => t === 'none'), 'for a visitor who asked for less motion the seal is whole at once, and still');
    await still.p.emulateMedia({ media: 'print' });
    const paper = await seal(still.p), printed = await reach(still.p, paper.strip), bare = printed.gap / SHARP / paper.unit;
    const ring = await still.p.evaluate(() => {      // inside the innermost ring of the logo's round sign, where a side of the triangle would show
      const r = document.querySelector('.sponsor-logo').getBoundingClientRect(), k = r.width / 1238;
      return { mask: getComputedStyle(document.querySelector('.seal-lines')).maskImage, middle: { x: r.left + 121 * k, y: r.top + 121 * k, width: 80 * k, height: 80 * k } };
    });
    check(ring.mask === 'none' && printed.line >= 0 && bare >= 1 && bare <= 6 && (await reach(still.p, ring.middle)).line < 0,
      `on paper, where browsers do not print a mask, the lines stop at the logo as on screen (${bare.toFixed(1)} units of bare paper), and none goes through its round sign`);
    await still.c.close();

    // The way home: on leaving by a link, the home page's seal folds into the header's, which unfolds it again.
    // __moved: what the page arrived at says of its transition (none, skipped, or the pictures the browser moved).
    const way = async options => {
      const c = await browser.newContext({ viewport: { width: 1280, height: 800 }, ...options });
      await c.addInitScript(() => addEventListener('pagereveal', e => {
        if (!e.viewTransition) { window.__moved = 'none'; return; }
        window.__moved = 'pending';
        e.viewTransition.ready.then(() => { window.__moved = [...new Set(document.getAnimations().map(a => a.effect && a.effect.pseudoElement).filter(Boolean))].sort().join(' '); },
          () => { window.__moved = 'skipped'; });
      }));
      return { c, p: watch(await c.newPage()) };
    };
    const moved = async q => { await q.waitForTimeout(900); return q.evaluate(() => window.__moved); };
    const SEAL = '::view-transition-group(home-seal) ::view-transition-new(home-seal) ::view-transition-old(home-seal)';
    const w = await way({});
    await w.p.goto(`${base}/index.html`);
    await w.p.waitForTimeout(3200);
    await w.p.click('.site-nav a[href$="problems.html"]');
    const fold = await moved(w.p);
    await w.p.click('.brand');
    await w.p.waitForFunction(() => window.__moved);       // the home page is shown: what it shows of its seal at once
    const whole = await w.p.evaluate(() => [...document.querySelectorAll('.seal-art [pathLength]')].filter(e => parseFloat(getComputedStyle(e).strokeDashoffset) > 0).length);
    const unfold = await moved(w.p);
    check(fold === SEAL && unfold === SEAL, `leaving the home page by a link, its seal folds into the header's, and the header's seal unfolds it again; nothing else moves [${fold} | ${unfold}]`);
    check(whole === 0, `coming home that way, the seal arrives whole, not drawn again (${whole} lines not drawn)`);
    await w.p.click('.site-nav a[href$="events.html"]');
    await moved(w.p);
    await w.p.click('.site-nav a[href$="problems.html"]');
    const between = await moved(w.p);
    await w.p.goBack();
    const back = await moved(w.p);
    await w.p.goto(`${base}/index.html`);
    await w.p.waitForTimeout(1000);
    await w.p.evaluate(() => scrollTo(0, 1400));
    await w.p.click('.site-nav a[href$="problems.html"]');
    const away = await moved(w.p);
    check(between === 'none' && back === 'none' && away === 'none', `any other change of page is at once: between two other pages (${between}), Back (${back}), the home page's seal off screen (${away})`);
    await w.c.close();
    const calm = await way({ reducedMotion: 'reduce' });
    await calm.p.goto(`${base}/index.html`);
    await calm.p.click('.site-nav a[href$="problems.html"]');
    const quiet = await moved(calm.p);
    check(quiet === 'none', `for a visitor who asked for less motion, pages change at once (${quiet})`);
    await calm.c.close();
    // a skipped transition breaks its promise `ready`: Safari logs an error of the page unless somebody listens to it
    const plain = await browser.newPage();
    await plain.goto(`${base}/events.html`);
    const uncaught = await plain.evaluate(async () => {
      const heard = [];
      addEventListener('unhandledrejection', e => heard.push(e.reason.message));
      for (const type of ['pageswap', 'pagereveal']) {
        const viewTransition = { ready: Promise.reject(new DOMException(type, 'AbortError')), finished: Promise.resolve(), skipTransition() {} };
        dispatchEvent(Object.assign(new Event(type), { viewTransition }));
      }
      await new Promise(r => setTimeout(r, 50));
      return heard;
    });
    check(!uncaught.length, `a page left or reached without the seal's journey logs no error${uncaught.length ? `: ${uncaught.join(', ')} left one uncaught` : ''}`);
    await plain.close();
  }

  console.log('9. Miscellaneous: the riddle of the day, and all of them');
  {
    // a visitor somewhere: what the home page's block shows once the day's riddle has arrived, and what was fetched for it
    const visit = async timezoneId => {
      const c = await browser.newContext({ viewport: { width: 1280, height: 800 }, timezoneId });
      const p = watch(await c.newPage());
      const asked = [];
      p.on('request', r => { if (/\/static\/riddles\//.test(r.url())) asked.push(r.url().replace(/.*\/static\/riddles\//, '')); });
      await p.goto(`${base}/index.html`);
      await p.waitForFunction(() => document.getElementById('riddle')?.dataset.riddle, null, { timeout: 5000 }).catch(() => {});
      const seen = await p.evaluate(() => {
        const box = document.getElementById('riddle'), answer = box.querySelector('.riddle-answer');
        return { id: box.dataset.riddle || '', count: +box.dataset.count, title: box.querySelector('h2').textContent, text: box.querySelector('.riddle-text').textContent.trim(),
          // there, its line to click in sight, and what it says not drawn (a closed <details> keeps its content out of sight)
          closed: !answer.open && !answer.hidden && answer.querySelector('summary').checkVisibility() && !answer.querySelector('.riddle-said').checkVisibility(),
          door: box.querySelector('h2 a')?.getAttribute('href'), plain: box.querySelector('h2 a') && getComputedStyle(box.querySelector('h2 a')).textDecorationLine === 'none' && !box.querySelector('a:not(h2 a)'),
          inHeader: document.querySelectorAll('#site-nav a[href="riddles.html"]').length };
      });
      return { c, p, asked, seen };
    };
    const { dayOf, placeOf } = await import('../../site/static/js/riddle.js');
    const here = await visit('Europe/Zurich');
    const today = placeOf(dayOf(new Date()), here.seen.count);
    check(here.seen.title === 'Miscellaneous' && here.seen.text.length > 20 && /^\d{4}-\d\d-(\d\d|d\d)$/.test(here.seen.id), `the home page shows a riddle under "Miscellaneous" (${here.seen.id}: "${here.seen.text.slice(0, 40)}…")`);
    check(here.asked.length === 1 && here.asked[0] === `${today}.json`, `it fetched that riddle alone, the one of today: ${here.asked.join(', ')} of ${here.seen.count}`);
    check(here.seen.closed, 'its answer is not shown until it is asked for');
    await here.p.click('#riddle .riddle-answer summary');
    const said = await here.p.evaluate(() => { const a = document.querySelector('#riddle .riddle-answer'), s = a.querySelector('.riddle-said'); return a.open && s.checkVisibility() ? s.textContent.trim() : ''; });
    check(said.length > 0, `a click on "Show the answer" shows it ("${said.slice(0, 30)}")`);
    const far = await visit('Pacific/Auckland'), west = await visit('America/Los_Angeles');
    check(far.seen.id === here.seen.id && west.seen.id === here.seen.id, 'a visitor in Auckland and one in Los Angeles have the same riddle at the same moment as one in Zurich');
    check(here.seen.door === 'riddles.html' && here.seen.plain && here.seen.inHeader === 0, 'all the riddles are behind the title of the block, a link that does not look like one, and nowhere else (not in the header)');
    await here.p.click('#riddle h2 a');
    await here.p.waitForURL(/riddles\.html/, { timeout: 3000 }).catch(() => {});
    await here.p.waitForTimeout(300);
    const shown = () => here.p.evaluate(() => [...document.querySelectorAll('.riddle-month')].filter(m => m.checkVisibility()).map(m => m.id));
    const first = await here.p.evaluate(() => ({ loaded: document.querySelectorAll('.riddles > li').length, months: [...document.querySelectorAll('.riddle-month')].map(m => m.id),
      wide: document.documentElement.scrollWidth - document.documentElement.clientWidth }));
    const folded = await shown();
    let total = 0, opened = 0;
    for (const id of first.months) {
      await here.p.click(`.riddle-months a[href="#${id}"]`);
      await here.p.waitForFunction(id => document.querySelector(`#${id} .riddles`).dataset.loaded === 'yes', id, { timeout: 5000 });
      const n = await here.p.evaluate(id => ({ li: document.querySelectorAll(`#${id} .riddles > li`).length, open: document.querySelectorAll(`#${id} .riddle-answer[open]`).length }), id);
      total += n.li; opened += n.open;
    }
    await here.p.click(`.riddle-months a[href="#${first.months.at(-1)}"]`);        // the last one closed again: all folded
    check(first.loaded === 0 && folded.length === 0 && total === here.seen.count && opened === 0 && first.wide <= 0,
      `that page arrives with every month folded and no riddle fetched; opened one by one, its ${first.months.length} months hold them all (${total}), every answer closed`);
    await here.p.click('.riddle-months a[href="#april"]');
    await here.p.waitForTimeout(200);
    const one = await shown(), still = await here.p.evaluate(() => ({ y: scrollY, hash: location.hash }));
    await here.p.click('.riddle-months a[href="#april"]');
    await here.p.waitForTimeout(200);
    const none = await shown();
    check(one.length === 1 && one[0] === 'april' && still.y === 0 && still.hash === '#april' && none.length === 0, `a month's name opens that month alone under the row, the page staying where it is, and closes it again (${one.join(', ')}; at ${still.y} px)`);
    const logged = errors.length;
    await here.p.goto(`${base}/riddles.html#%`);           // the address of the page changes, then a visit starts there
    await here.p.reload();
    await here.p.click('.riddle-months a[href="#may"]');
    await here.p.waitForSelector('#may .riddles > li', { timeout: 3000 }).catch(() => {});
    const odd = await shown();
    check(errors.length === logged && odd.join() === 'may', `an address that cannot be read (riddles.html#%) is no error, and the months open as ever (${[...errors.slice(logged), ...odd].join(', ')})`);
    for (const v of [here, far, west]) await v.c.close();

    // a riddle, or a month, that does not come: a sentence in its place
    const bad = await browser.newPage(), SAID = '[data-load-error]:not([hidden])';
    const sentence = place => bad.locator(`${place} ${SAID}`).textContent({ timeout: 3000 }).catch(() => 'nothing');
    await bad.route(/\/static\/riddles\//, lose);
    await bad.goto(`${base}/index.html`);
    const noRiddle = await sentence('#riddle .riddle-text');
    await bad.goto(`${base}/riddles.html`);
    await bad.click('.riddle-months a[href="#march"]');
    const noMonth = await sentence('#march');
    await bad.unroute(/\/static\/riddles\//, lose);
    await bad.click('.riddle-months a[href="#march"]');
    await bad.waitForSelector('#march .riddles > li', { timeout: 3000 }).catch(() => {});
    const march = await bad.evaluate(said => ({ riddles: [...document.querySelectorAll('#march .riddles > li')].filter(r => r.checkVisibility()).length, said: document.querySelectorAll(said).length }), SAID);
    check(noRiddle === 'The riddle could not load. Reload the page.' && noMonth === 'The riddles could not load. Reload the page.', `a riddle whose file does not come is not a blank: "${noRiddle}" on the home page, "${noMonth}" under a month`);
    check(march.riddles > 0 && !march.said, `the month pressed again tries again, and stays open (${march.riddles} riddles)`);
    await bad.close();
  }

  console.log('10. the Events page: our own competitions, their paper made at a click, then the competitions we prepare for, one at a time');
  {
    const c = await browser.newContext({ ...devices['iPhone 14'], reducedMotion: 'reduce' });
    const p = watch(await c.newPage());
    await p.goto(`${base}/events.html`);
    const place = () => p.evaluate(() => { const t = document.querySelector('.carousel-track'); return Math.round(t.scrollLeft / t.clientWidth); });
    const seen = [await place()];
    for (let k = 0; k < 3; k++) { await p.click('.carousel-next'); await p.waitForTimeout(150); seen.push(await place()); }
    await p.click('.carousel-prev'); await p.waitForTimeout(150); seen.push(await place());
    const m = await p.evaluate(() => ({ slides: document.querySelectorAll('.slide').length, links: [...document.querySelectorAll('.slide-name')].map(a => a.textContent),
      wide: document.documentElement.scrollWidth - document.documentElement.clientWidth }));
    check(m.slides === 3 && m.links.join() === 'IMC,ICMC,SMMC' && seen.join() === '0,1,2,0,2' && m.wide <= 0,
      `three competitions, one at a time: the arrows go on and back round, and the page stays as wide as a phone (places ${seen.join(', ')})`);
    // "Paper" and "Solutions" are made here, with the engine of the Problems page; a preview build shows every solution
    const own = await p.evaluate(() => ({ names: [...document.querySelectorAll('.event h2')].map(h => h.textContent),
      buttons: [...document.querySelectorAll('.event')].map(e => [...e.querySelectorAll('.event-make')].map(b => b.textContent).join('+')),
      links: document.querySelectorAll('.event-files a').length,
      first: !!(document.querySelector('.events').compareDocumentPosition(document.querySelector('.carousel')) & Node.DOCUMENT_POSITION_FOLLOWING) }));
    check(own.names.includes('Combinatorics Cup') && own.first && own.links === 0 && own.buttons.every(b => b === 'Paper' || b === 'Paper+Solutions'),
      `the club's own competitions come first, each with its paper to make, and its solutions when some are shown (${own.names.map((n, i) => `${n}: ${own.buttons[i]}`).join(' | ')})`);
    // the PDF is shown in a card as on the Problems page: its title, its ×, the problems and pages, the paper on top
    const CARD = v => `.event .event-out > .card[data-variant="${v}"]`;
    const shown = () => p.evaluate(() => [...document.querySelectorAll('.event .event-out > .card')].filter(c => !c.hidden).map(c => c.dataset.variant).join('+'));
    await p.evaluate(() => { const said = document.getElementById('event-announce'); window.__heard = []; new MutationObserver(() => window.__heard.push(said.textContent)).observe(said, { childList: true }); });
    await p.click('.event .event-make[data-variant="paper"]');                  // a fresh visit: the engine is downloaded, there is time to cancel
    await p.waitForSelector('.event .event-cancel:not([hidden])');
    const making = await p.evaluate(() => ({ body: document.querySelector('.event .event-out > .card[data-variant="paper"] .bank-out-body').textContent,
      x: document.querySelector('.event .event-out > .card[data-variant="paper"] .bank-out-x').hidden, made: [...document.querySelectorAll('.event .event-make')].every(b => b.disabled) }));
    await p.click('.event .event-cancel');
    await p.waitForFunction(() => document.querySelector('.event .event-status').textContent === 'Cancelled.');
    const cancelled = await p.evaluate(() => ({ cancel: document.querySelector('.event .event-cancel').hidden, made: [...document.querySelectorAll('.event .event-make')].some(b => b.disabled) }));
    check(making.body === 'Compiling…' && making.x && making.made && cancelled.cancel && !cancelled.made && await shown() === '',
      'while the paper is made its card says "Compiling…" and Cancel stands beside the buttons; Cancel stops it, says so, and takes the card away');
    const make = async variant => {
      await p.click(`.event .event-make[data-variant="${variant}"]`);
      await p.waitForSelector(`${CARD(variant)} a[download]`, { timeout: 180000 });
      return p.evaluate(async sel => {
        const card = document.querySelector(sel), a = card.querySelector('a[download]');
        const bytes = new Uint8Array(await (await fetch(a.href)).arrayBuffer());
        return { name: a.download, head: String.fromCharCode(...bytes.slice(0, 5)), bytes: bytes.length, pdf: Array.from(bytes), open: card.querySelector('a[target="_blank"]').textContent,
          title: card.querySelector('.card-header').firstChild.textContent, x: !card.querySelector('.bank-out-x').hidden, count: card.querySelector('.bank-out-body > .small').textContent,
          status: document.querySelector('.event-status').textContent, wide: document.documentElement.scrollWidth - document.documentElement.clientWidth };
      }, CARD(variant));
    };
    const named = ({ name, pdf }) => {      // its problems 1 to 5 too
      const f = join(mkdtempSync(join(tmpdir(), 'paper-e2e-')), name);
      writeFileSync(f, Buffer.from(pdf));
      const py = spawnSync('python3', [CHECK_PDF, '--title=Combinatorics Cup', f, '5'], { encoding: 'utf8' });
      check(py.status === 0, `${name} says its title, "Combinatorics Cup", and the club as its author in its properties${py.status ? ': ' + (py.stdout || py.stderr || String(py.error)).trim() : ''}`);
    };
    const paper = await make('paper');
    check(paper.head === '%PDF-' && paper.bytes > 20000 && paper.name === '2026-12-09-combinatorics-cup.pdf' && paper.open === 'Open PDF' && paper.status === '' && paper.wide <= 0
      && paper.title === 'Paper' && paper.x && /^5 problems(, \d+ pages?)?$/.test(paper.count),
      `a click on "Paper" makes the paper in the browser and shows it in its card, with its ×, Open PDF and Download PDF (${paper.name}, ${paper.bytes} bytes, ${paper.count})`);
    named(paper);
    if (own.buttons[own.names.indexOf('Combinatorics Cup')] === 'Paper+Solutions') {
      const solutions = await make('solutions');
      const above = await p.evaluate(([a, b]) => document.querySelector(a).getBoundingClientRect().bottom <= document.querySelector(b).getBoundingClientRect().top, [CARD('paper'), CARD('solutions')]);
      check(solutions.head === '%PDF-' && solutions.bytes > paper.bytes && solutions.name === '2026-12-09-combinatorics-cup-solutions.pdf' && solutions.title === 'Paper with solutions'
        && await shown() === 'paper+solutions' && above,
        `and a click on "Solutions" the paper with its solutions, in a second card under the paper (${solutions.name}, ${solutions.bytes} bytes)`);
      named(solutions);
      await p.click(`${CARD('paper')} .bank-out-x`);
      const focus = await p.evaluate(() => document.activeElement && document.activeElement.dataset.variant);
      check(await shown() === 'solutions' && focus === 'paper', `the paper's × takes its card away and leaves the other, the focus back on "Paper" (${await shown()}, focus ${focus})`);
    }
    const heard = [...new Set(await p.evaluate(() => window.__heard))];
    check(heard.includes('Loading the LaTeX engine…') && heard.includes('Cancelled.') && heard.includes('The paper is ready.') && heard.every(t => /[….]$/.test(t)), `a screen reader is told each step in whole words, without the counter seen on screen (${heard.map(t => `"${t}"`).join(', ')})`);

    // a slow or broken line, in the same browser: the engine and the PDFs are stored by now.  Not watched: events.js
    // logs what fails
    const q = await c.newPage(), PAPER = '.event .event-make[data-variant="paper"]';
    await q.addInitScript(() => { window.__pdfs = 0; const url = URL.createObjectURL; URL.createObjectURL = b => { if (b.type === 'application/pdf') window.__pdfs++; return url.call(URL, b); }; });
    const hold = async what => {              // what is asked for waits until it is let go
      let go;
      const gate = new Promise(done => { go = done; }), wait = async r => { await gate; await r.continue().catch(() => {}); };
      await q.route(what, wait);
      return () => { go(); return q.unroute(what, wait); };
    };
    const letGo = await hold(/\/js\/(events|bank-compile|bank-page)\.js/);
    await q.goto(`${base}/events.html`, { waitUntil: 'commit' });
    await q.tap(PAPER);
    await q.tap(PAPER);
    await letGo();
    await q.waitForSelector(`${CARD('paper')} a[download]`, { timeout: 5000 }).catch(() => {});
    const early = await q.evaluate(() => ({ pdfs: window.__pdfs, busy: document.querySelector('.event-make').disabled }));
    check(early.pdfs === 1 && !early.busy, `"Paper" pressed twice before the page's modules are there: they make it once they are, and once (${early.pdfs} PDFs)`);
    const TEXT = /\/competitions\/[^/]*combinatorics-cup\.json/;
    await q.route(TEXT, lose);
    await q.goto(`${base}/events.html`);
    await q.tap(PAPER);
    const said = await q.locator(`${CARD('paper')} .alert`).textContent({ timeout: 5000 });
    await q.unroute(TEXT, lose);
    check(/Could not download the paper's text/.test(said) && !/Reset/.test(said), `the paper's text does not come: the page says so and does not offer to reset the engine, which is sound ("${said}")`);
    const textGo = await hold(TEXT);
    await q.goto(`${base}/events.html`);
    await q.tap(PAPER);
    await q.tap('.event .event-cancel');
    const stopped = await q.waitForFunction(() => document.querySelector('.event-status').textContent === 'Cancelled.', null, { timeout: 1000 }).then(() => true, () => false);
    await textGo();
    await q.tap(PAPER);
    const later = await q.waitForSelector(`${CARD('paper')} a[download]`, { timeout: 5000 }).then(() => true, () => false);
    check(stopped && later, `Cancel answers at once while the paper's text is on its way (${stopped}), and "Paper" pressed again makes it (${later})`);
    const without = async file => {
      const t = await c.newPage();
      await t.route(`**/js/${file}*`, lose);
      await t.goto(`${base}/events.html`);
      await t.waitForSelector('html[data-ready], [data-load-error]:not([hidden])', { timeout: 3000 }).catch(() => {});
      const word = await t.evaluate(() => [...document.querySelectorAll('[data-load-error]:not([hidden])')].map(b => b.textContent).join());
      await t.close();
      return word;
    };
    const words = [await without('events.js'), await without('bank-compile.js'), await without('carousel.js')];
    check(words[0] === 'The papers could not load. Reload the page.' && words[1] === words[0] && words[2] === '', `a script of the papers that does not load: a message, as on the other pages; none for the carousel's, whose row slides without it (${words.map(w => `"${w}"`).join(', ')})`);
    await c.close();

    // with motion, two quick presses of an arrow or of a key: counted from where the row is going, not from where it is
    const dark = await browser.newContext({ colorScheme: 'dark' }), d = watch(await dark.newPage());
    await d.goto(`${base}/events.html`);
    const twice = async (press, from = 0) => {
      await d.evaluate(k => { const t = document.querySelector('.carousel-track'); t.scrollTo({ left: k * t.clientWidth, behavior: 'instant' }); }, from);
      await d.waitForTimeout(200);
      await press();
      await press();
      return d.evaluate(() => new Promise(done => {
        const t = document.querySelector('.carousel-track');
        let x = -1, still = 0;
        (function look() { if (t.scrollLeft === x) still++; else { x = t.scrollLeft; still = 0; } if (still > 20) done(+(x / t.clientWidth).toFixed(2)); else requestAnimationFrame(look); })();
      }));
    };
    const pressed = [await twice(() => d.click('.carousel-next')), await twice(() => d.click('.carousel-prev')),
      await twice(() => d.press('.carousel-track', 'ArrowRight')), await twice(() => d.press('.carousel-track', 'ArrowLeft'), 2), await twice(() => d.press('.carousel-track', 'ArrowRight'), 1)];
    check(pressed.join() === '2,1,2,0,2', `two quick presses move two places: the arrows on and back round, the keys on, back, and no further than the last (places ${pressed.join(', ')})`);

    // printed from the dark theme: the logos' copies for white paper, there before the page is printed
    const there = await d.evaluate(() => [...document.querySelectorAll('.slide-logo.theme-light')].every(i => i.complete && i.naturalWidth > 0));
    const logos = () => d.evaluate(() => [...document.querySelectorAll('.slide-logo')].filter(i => i.checkVisibility()).map(i => i.getAttribute('src').split('/').pop()).join());
    const onScreen = await logos();
    await d.emulateMedia({ media: 'print' });
    const onPaper = await logos();
    check(there && onScreen === 'imc.svg,icmc-dark.webp,smmc-dark.webp' && onPaper === 'imc.svg,icmc-light.webp,smmc-light.webp', `dark theme: the competitions' logos are printed in dark ink, not in the white letters of the screen (${onPaper}${there ? '' : ', not there yet'})`);
    await dark.close();
  }

  const real = errors.filter(e => !/Failed to load resource|net::ERR/.test(e));
  check(real.length === 0, 'no console error, and nothing refused by the Content-Security-Policy' + (real.length ? ': ' + real.slice(0, 3).join(' | ') : ''));
} catch (e) {
  failures.push('exception: ' + e.message);
  console.log('  ✗ exception: ' + e.stack);
} finally {
  await browser.close();
  await server.close();
}

console.log(failures.length ? `\n${failures.length} FAILURE(S)` : '\nall phone and sticky-parts checks passed');
process.exit(failures.length ? 1 : 0);
