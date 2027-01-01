// Uses the built site in Chrome the way a reader does, and fails when navigation does not work:
//   links   every link on every page, including those scripts create, leads to a page and section that exist
//           and can be clicked (nothing covers it); every in-page link brings its section into view
//   clicks  real mouse clicks on phase cards, start buttons, breadcrumbs, previous/next and topic-list links
//   bars    the tab bar and step bar stay inside the page card at rest and line up with it while stuck
//   focus   the stuck bars' mask still lines up with the card after Focus is switched on and off, with no window resize
//   icons   every page's site icons load and have their declared size
//   math    formulas are visible, powers are raised, fractions are stacked and nothing leaves the text column
// Usage: node check_navigation.mjs <puppeteer dir> <dist dir> [result.json]
// It serves the site itself, under its real base path, and makes no external requests.
import { createRequire } from 'module';
import fs from 'fs';
import http from 'http';
import path from 'path';
import zlib from 'zlib';

const [, , pptr, distDir, resultFile] = process.argv;
const puppeteer = createRequire(path.join(pptr, 'package.json'))(pptr);
const dist = path.resolve(distDir);
const WORKERS = Number(process.env.NAVIGATION_WORKERS || 6);
const wait = ms => new Promise(r => setTimeout(r, ms));

// --- The site, served as GitHub Pages serves it ----------------------------------------------------
const files = fs.readdirSync(dist, { recursive: true }).filter(f => f.endsWith('index.html')).sort();
const base = /data-base="([^"]*)"/.exec(fs.readFileSync(path.join(dist, 'kotlin/index.html'), 'utf8'))[1];
const catalog = JSON.parse(fs.readFileSync(path.join(dist, 'nav-data.js'), 'utf8').split('=').slice(1).join('=').trim().replace(/;$/, ''));
const routes = files.map(f => base + f.replace(/index\.html$/, '').split(path.sep).join('/'));
const types = { '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.js': 'text/javascript', '.json': 'application/json', '.svg': 'image/svg+xml', '.png': 'image/png', '.woff2': 'font/woff2' };
const isDir = f => fs.existsSync(f) && fs.statSync(f).isDirectory();
function fileFor(pathname) {
  if (!pathname.startsWith(base)) return null;
  let file = path.resolve(dist, decodeURIComponent(pathname.slice(base.length)));
  if (file !== dist && !file.startsWith(dist + path.sep)) return null;
  if (isDir(file)) file = path.join(file, 'index.html');
  return fs.existsSync(file) ? file : null;
}
const server = http.createServer((request, response) => {
  const file = fileFor(new URL(request.url, 'http://site').pathname);
  if (!file) { response.writeHead(404); response.end(); return; }
  response.writeHead(200, { 'content-type': types[path.extname(file)] || 'application/octet-stream' });
  fs.createReadStream(file).pipe(response);
});
await new Promise(r => server.listen(0, '127.0.0.1', r));
const origin = `http://127.0.0.1:${server.address().port}`;

// --- Results ----------------------------------------------------------------------------------------
const counts = { pages: 0, links: 0, reachable: 0, inPageLinks: 0, clicks: 0, barChecks: 0, focusChecks: 0, icons: 0, formulas: 0 };
const problems = [];
const problem = (kind, where, detail) => problems.push({ kind, where, detail });
const rendered = new Map();   // route -> { ids, links }

async function open(page, route, { width = 1280, height = 900, theme = 'light' } = {}) {
  await page.setViewport({ width, height });
  await page.evaluate(t => { try { localStorage.setItem('playbook-reader-v1', JSON.stringify({ theme: t })); } catch { } }, theme).catch(() => { });
  const response = await page.goto(origin + route, { waitUntil: 'load' });
  await page.evaluate(() => document.fonts.ready.then(() => { }));
  return response;
}

// --- links ------------------------------------------------------------------------------------------
async function links(page, route, width = 1280) {
  const errors = [];
  const onError = e => errors.push(e.message);
  const onResponse = r => { if (r.status() >= 400) errors.push(`${r.status()} ${r.url().replace(origin, '')}`); };
  page.on('pageerror', onError); page.on('response', onResponse);
  await open(page, route, { width });
  const result = await page.evaluate(async () => {
    const frame = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
    const name = a => `${a.getAttribute('href')} "${a.textContent.trim().replace(/\s+/g, ' ').slice(0, 50)}"`;
    const all = () => [...document.querySelectorAll('a[href]')];
    const out = { ids: [...document.querySelectorAll('[id]')].map(e => e.id), links: [...new Set(all().map(a => a.href))], count: all().length, reachable: 0, covered: [], dead: [], inPage: 0 };
    document.querySelectorAll('details:not(.mobile-outline)').forEach(d => { d.open = true; });
    const tested = new Set(), shown = new Map();
    const test = (area = document) => {
      for (const a of area.querySelectorAll('a[href]')) {
        if (tested.has(a) || !a.checkVisibility({ visibilityProperty: true })) continue;
        if (a.matches('.skip')) a.focus({ preventScroll: true });   // shown only while focused
        a.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
        const box = [...a.getClientRects()].sort((x, y) => y.width * y.height - x.width * x.height)[0];
        if (box.width < 1 || box.height < 1) continue;
        const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
        tested.add(a); a.blur();
        if (hit && (a.contains(hit) || hit.contains(a) && hit.closest('a') === a)) out.reachable++;
        else out.covered.push(`${name(a)} is covered by ${hit ? hit.tagName.toLowerCase() + '.' + (hit.getAttribute('class') || '') : 'nothing'}`);
        if (a.hash && a.pathname === location.pathname && !shown.has(a.hash)) shown.set(a.hash, a);
      }
    };
    test();
    // The phone outline is a menu over the page, so it is opened only to test its own links.
    const menu = document.querySelector('.mobile-outline');
    if (menu) { menu.open = true; await frame(); test(menu); menu.open = false; await frame(); }
    for (const tab of document.querySelectorAll('.lesson-tabs [role=tab]')) { tab.click(); await frame(); test(); }
    document.querySelector('.lesson-tabs [role=tab]')?.click();
    // Following an in-page link must bring its target into view, below the bars stuck to the top.
    const inView = target => {
      if (!target?.checkVisibility({ visibilityProperty: true })) return false;
      const bars = [...document.querySelectorAll('.topbar,.lesson-tabs,.wt-progress')].filter(e => ['sticky', 'fixed'].includes(getComputedStyle(e).position))
        .filter(e => !e.contains(target) && e.getBoundingClientRect().top <= parseFloat(getComputedStyle(e).top) + 1).map(e => e.getBoundingClientRect().bottom);
      const box = target.getBoundingClientRect(), top = Math.max(0, ...bars);
      // A long section may begin above the fold only when it still fills the view.
      return box.top < innerHeight && box.bottom > top && (box.top >= top - 1 || target.id === 'main' || box.top >= -1 && !target.matches('h1,h2,h3,h4,h5,h6'));
    };
    for (const a of all()) if (a.hash && a.pathname === location.pathname && !shown.has(a.hash)) shown.set(a.hash, a);
    for (const [hash, a] of shown) {
      out.inPage++;
      const target = document.getElementById(decodeURIComponent(hash.slice(1)));
      if (!target) { out.dead.push(`${name(a)} has no target`); continue; }
      a.click();
      let ok = false;
      for (let i = 0; i < 30 && !(ok = inView(target)); i++) await frame();
      if (!ok) out.dead.push(`${name(a)} does not bring its section into view (top ${Math.round(target.getBoundingClientRect().top)})`);
    }
    return out;
  });
  page.off('pageerror', onError); page.off('response', onResponse);
  for (const e of new Set(errors)) problem('page error', route, e);
  for (const c of result.covered) problem('cannot be clicked', `${route} at ${width}px`, c);
  for (const d of result.dead) problem('dead in-page link', `${route} at ${width}px`, d);
  if (width === 1280) { rendered.set(route, { ids: new Set(result.ids), links: result.links }); counts.pages++; counts.links += result.count; }
  counts.reachable += result.reachable; counts.inPageLinks += result.inPage;
}

function destinations() {
  const broken = new Map();
  for (const [route, page] of rendered) for (const link of page.links) {
    const url = new URL(link);
    if (url.origin !== origin) continue;
    let why = null;
    if (!fileFor(url.pathname)) why = 'no such page';
    else if (url.hash && rendered.has(url.pathname) && !rendered.get(url.pathname).ids.has(decodeURIComponent(url.hash.slice(1)))) why = 'no such section';
    if (why) broken.set(`${url.pathname}${url.hash}: ${why}`, [...(broken.get(`${url.pathname}${url.hash}: ${why}`) || []), route]);
  }
  for (const [link, pages] of broken) problem('broken link', pages.slice(0, 3).join(', ') + (pages.length > 3 ? ` and ${pages.length - 3} more` : ''), link);
}

// --- clicks -----------------------------------------------------------------------------------------
const plain = text => text.replace(/^Phase \d+\s*[—–-]\s*/, '').replace(/\s+/g, ' ').trim();
async function clicks(page, route, selector) {
  await open(page, route);
  const total = await page.$$eval(selector, all => all.length);
  if (!total) { problem('nothing to click', route, selector); return; }
  for (let i = 0; i < total; i++) {
    if (i) await open(page, route);
    const link = (await page.$$(selector))[i];
    const want = await link.evaluate(a => ({ href: a.href, external: a.origin !== location.origin, samePage: a.pathname === location.pathname && !!a.hash, hash: decodeURIComponent(a.hash.slice(1)), label: a.querySelector('strong')?.textContent || '', card: !!a.closest('.path-phase-grid') }));
    if (want.external) continue;
    counts.clicks++;
    const fail = detail => problem('click does nothing useful', route, `${selector} ${i + 1} "${want.label || want.href.replace(origin, '')}": ${detail}`);
    await page.evaluate(() => { window.__before = true; });
    await link.click();
    const landed = await page.waitForFunction((w) => {
      if (!w.samePage) return !window.__before && document.readyState === 'complete' && location.href.split('#')[0] === w.href.split('#')[0] && !!document.querySelector('h1');
      const target = document.getElementById(w.hash), box = target?.getBoundingClientRect();
      return !!box && target.getClientRects().length > 0 && box.top >= -1 && box.top < innerHeight;
    }, { timeout: 4000, polling: 50 }, want).then(() => true, () => false);
    if (!landed) { fail('the destination never appears'); continue; }
    if (!want.card) continue;
    // A phase card must lead to its own phase: that phase's heading, or its first chapter.
    const arrived = want.samePage ? await page.evaluate(h => document.getElementById(h).textContent, want.hash)
      : (() => { const at = new URL(want.href).pathname.slice(base.length).replace(/\/$/, '.md'); for (const t of catalog) { const c = t.chapters.find(x => x.path === at); if (c) return t.chapters.find(x => x.section === c.section) === c ? c.section : `${c.section} (not its first chapter)`; } return 'an unlisted page'; })();
    if (plain(arrived) !== plain(want.label)) fail(`leads to "${plain(arrived)}"`);
  }
}

async function topicList(page, route) {
  await open(page, route, { width: 375, height: 800 });
  await page.click('#menu-toggle');
  const href = await page.evaluate(() => { const a = [...document.querySelectorAll('#topic-nav a')].find(x => x.pathname !== location.pathname); if (!a) return null; for (let d = a.closest('details'); d; d = d.parentElement.closest('details')) d.open = true; a.id = 'check-this-link'; return a.href; });
  if (!href) { problem('nothing to click', route, 'topic list'); return; }
  counts.clicks++;
  await Promise.all([page.waitForNavigation({ timeout: 4000 }).catch(() => { }), page.click('#check-this-link')]);
  if (page.url() !== href) problem('click does nothing useful', `${route} at 375px`, `topic list link to ${href.replace(origin, '')}`);
}

// --- bars -------------------------------------------------------------------------------------------
function pixels(png) {
  let at = 8, width, height, channels; const data = [];
  while (at < png.length) {
    const size = png.readUInt32BE(at), type = png.toString('latin1', at + 4, at + 8), body = png.subarray(at + 8, at + 8 + size);
    if (type === 'IHDR') { width = body.readUInt32BE(0); height = body.readUInt32BE(4); channels = body[9] === 6 ? 4 : 3; if (body[8] !== 8 || body[12]) throw Error('Unsupported screenshot format'); }
    if (type === 'IDAT') data.push(body);
    at += size + 12;
  }
  const raw = zlib.inflateSync(Buffer.concat(data)), stride = width * channels, out = Buffer.alloc(stride * height);
  for (let y = 0; y < height; y++) {
    const filter = raw[y * (stride + 1)];
    for (let x = 0; x < stride; x++) {
      const left = x >= channels ? out[y * stride + x - channels] : 0, up = y ? out[(y - 1) * stride + x] : 0, corner = y && x >= channels ? out[(y - 1) * stride + x - channels] : 0;
      const p = left + up - corner, a = Math.abs(p - left), b = Math.abs(p - up), c = Math.abs(p - corner);
      const predicted = [0, left, up, (left + up) >> 1, a <= b && a <= c ? left : b <= c ? up : corner][filter];
      out[y * stride + x] = raw[y * (stride + 1) + 1 + x] + predicted;
    }
  }
  return (x, y) => { const i = Math.round(y) * stride + Math.round(x) * channels; return [out[i], out[i + 1], out[i + 2]]; };
}
const near = (a, b, by) => a.every((v, i) => Math.abs(v - b[i]) <= by);

async function bars(page, route, width, theme) {
  await open(page, route, { width, theme });
  const read = selector => page.evaluate(s => {
    const bar = document.querySelector(s), box = bar.getBoundingClientRect(), card = document.querySelector('main').getBoundingClientRect(), style = getComputedStyle(bar);
    const colour = e => getComputedStyle(e).backgroundColor.match(/[\d.]+/g).slice(0, 3).map(Number);
    return { sticky: style.position === 'sticky' && box.top <= parseFloat(style.top) + 1, canStick: style.position === 'sticky', top: box.top, bottom: box.bottom, left: card.left, right: card.right, canvas: colour(document.body), sheet: colour(document.querySelector('main')) };
  }, selector);
  const shoot = async () => pixels(Buffer.from(await page.screenshot({ captureBeyondViewport: false })));
  // A few pixels either side of both card edges, at three heights of the bar.
  const sample = (at, s, offset, y) => [[Math.floor(s.left) - offset, 'left'], [Math.ceil(s.right) + offset - 1, 'right']].filter(([x]) => x >= 0 && x < width).map(([x, side]) => ({ side, got: at(x, y), x }));
  for (const selector of ['.lesson-tabs', '.wt-progress']) {
    if (!await page.$(selector) || !await page.$eval(selector, e => e.getClientRects().length)) continue;
    const where = `${route} ${selector} ${width}px ${theme}`;
    // At rest the bar must leave the page beside the card exactly as it is a little higher up.
    await page.evaluate(s => { scrollTo({ top: 0, behavior: 'instant' }); scrollTo({ top: Math.max(0, document.querySelector(s).getBoundingClientRect().top - innerHeight * 0.6), behavior: 'instant' }); }, selector);
    await wait(150);
    let s = await read(selector), at = await shoot(), bad = [];
    if (s.sticky) problem('bar check could not run', where, 'bar is stuck before scrolling');
    for (const y of [s.top + 3, (s.top + s.bottom) / 2, s.bottom - 4]) for (const offset of [4, 12]) for (const point of sample(at, s, offset, y)) {
      const above = at(point.x, s.top - 12); counts.barChecks++;
      if (!near(point.got, above, 4)) bad.push(`${point.side} ${offset}px outside the card: ${point.got} instead of ${above}`);
    }
    if (bad.length) problem('bar sticks out of the card', where, bad[0] + ` (${bad.length} points)`);
    if (!s.canStick || width < 641) continue;
    // Stuck over the widest figure, it must be card colour up to the card's edges and page colour beside them.
    await page.evaluate(sel => {
      const card = document.querySelector('main').getBoundingClientRect(), bar = document.querySelector(sel);
      const wide = [...document.querySelectorAll('.reading-content :is(.fm-figure,.pb-figure,.stepper,.source-diagram,.content-bleed)')].find(e => e.getClientRects().length && e.getBoundingClientRect().left < card.left - 4 && e.getBoundingClientRect().height > 300);
      scrollTo({ top: wide ? scrollY + wide.getBoundingClientRect().top - bar.getBoundingClientRect().height : 2500, behavior: 'instant' });
    }, selector);
    for (let attempt = 0; attempt < 8; attempt++) {
      await wait(attempt ? 200 : 100);
      s = await read(selector); at = await shoot(); bad = s.sticky ? [] : ['bar is not stuck'];
      for (const y of [s.top + 3, (s.top + s.bottom) / 2, s.bottom - 4]) {
        for (const point of sample(at, s, -3, y)) if (!near(point.got, s.sheet, 2)) bad.push(`${point.side} 3px inside the card: ${point.got} instead of card colour ${s.sheet}`);
        if (s.left > 17) for (const offset of [4, 12]) for (const point of sample(at, s, offset, y)) if (!near(point.got, s.canvas, 2)) bad.push(`${point.side} ${offset}px outside the card: ${point.got} instead of page colour ${s.canvas}`);
      }
      if (!bad.length) break;
    }
    counts.barChecks += s.left > 17 ? 18 : 6;
    if (bad.length) problem('stuck bar does not match the card', where, bad[0] + ` (${bad.length} points)`);
  }
}

// --- focus ------------------------------------------------------------------------------------------
// The card's width limit is narrower than its column today, so Focus alone does not resize it. The case with a
// wider limit does resize it, and keeps this check able to fail if the mask stops following the card.
async function focus(page, route, width, limit) {
  await open(page, route, { width });
  if (limit) await page.addStyleTag({ content: `:root{--measure-wide:${limit}!important}` });
  await page.evaluate(() => { window.__resized = 0; addEventListener('resize', () => window.__resized++); scrollTo({ top: 2500, behavior: 'instant' }); });
  const where = `${route} ${width}px${limit ? ` with a ${limit} card limit` : ''}`, widths = [];
  for (const [step, on] of [['before Focus', false], ['Focus on', true], ['Focus off', false]]) {
    if (step !== 'before Focus') await page.click('#focus-toggle');
    let state;
    for (let attempt = 0; attempt < 8; attempt++) {
      await wait(100);
      state = await page.evaluate(() => {
        const card = document.querySelector('main').getBoundingClientRect(), bad = [];
        const bars = [...document.querySelectorAll('.lesson-tabs,.wt-progress')].filter(e => e.getClientRects().length);
        for (const bar of bars) {
          const box = bar.getBoundingClientRect(), mask = parseFloat(getComputedStyle(bar, '::after').width), left = box.left + (box.width - mask) / 2;
          if (!bar.classList.contains('is-stuck')) bad.push(`${bar.className} is not stuck`);
          else if (!(Math.abs(left - card.left) <= 1 && Math.abs(left + mask - card.right) <= 1)) bad.push(`${bar.className.split(' ')[0]} mask is ${mask}px wide on a ${card.width}px card`);
        }
        return { bad, bars: bars.length, width: card.width, on: document.body.classList.contains('focus-mode'), resized: window.__resized };
      });
      if (!state.bad.length) break;
    }
    counts.focusChecks += state.bars; widths.push(state.width);
    if (!state.bars || state.on !== on || state.resized) problem('focus check could not run', where, `${step}: ${state.bars} bars, Focus ${state.on ? 'on' : 'off'}, ${state.resized} window resizes`);
    for (const b of state.bad) problem('mask does not follow the card', where, `${step}: ${b}`);
  }
  if (limit && widths[0] === widths[1]) problem('focus check could not run', where, 'Focus did not resize the card');
}

// --- icons ------------------------------------------------------------------------------------------
async function icons(page) {
  const wanted = new Map();
  for (const file of files) {
    const html = fs.readFileSync(path.join(dist, file), 'utf8'), tags = [...html.matchAll(/<link\b[^>]*\brel="(?:icon|apple-touch-icon)"[^>]*>/g)].map(m => m[0]);
    if (!tags.some(t => t.includes('rel="icon"')) || !tags.some(t => t.includes('apple-touch-icon'))) { problem('no site icon', base + file.replace(/index\.html$/, ''), 'icon links are missing'); continue; }
    for (const tag of tags) wanted.set(/href="([^"]+)"/.exec(tag)[1], /sizes="(\d+)x/.exec(tag)?.[1] || null);
  }
  await open(page, base);
  for (const [href, size] of wanted) {
    counts.icons++;
    const got = await page.evaluate(async h => { const r = await fetch(h); if (!r.ok) return { status: r.status }; const i = new Image(); i.src = h; try { await i.decode(); } catch { return { status: 'not an image' }; } return { status: 200, width: i.naturalWidth, height: i.naturalHeight }; }, href);
    if (got.status !== 200 || size && (got.width !== Number(size) || got.height !== Number(size))) problem('icon does not load', href, JSON.stringify(got));
  }
}

// --- math -------------------------------------------------------------------------------------------
async function math(page, route, width) {
  await open(page, route, { width });
  const result = await page.evaluate(async () => {
    const out = { count: 0, bad: [] }, tabs = [...document.querySelectorAll('.lesson-tabs [role=tab]')];
    const seen = new Set();
    for (const tab of tabs.length ? tabs : [null]) {
      tab?.click(); await new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
      document.querySelectorAll('details:not(.mobile-outline)').forEach(d => { d.open = true; });
      for (const f of document.querySelectorAll('[role=math]')) {
        if (seen.has(f) || !f.checkVisibility({ visibilityProperty: true })) continue;
        seen.add(f); out.count++;
        const fail = why => out.bad.push(`${f.dataset.tex}: ${why}`), box = f.getBoundingClientRect(), column = f.closest('[role=tabpanel],main').getBoundingClientRect();
        if (!box.width || !box.height) fail('has no size');
        let scroller = f.parentElement; while (scroller && !['auto', 'scroll'].includes(getComputedStyle(scroller).overflowX)) scroller = scroller.parentElement;
        if (!scroller && (box.left < column.left - 1 || box.right > column.right + 1)) fail('leaves the text column');
        for (const s of f.querySelectorAll('sup')) {
          const range = document.createRange(); range.selectNode(s.previousSibling);
          const base = range.getBoundingClientRect(), power = s.getBoundingClientRect();
          if (!(power.bottom < base.bottom && parseFloat(getComputedStyle(s).fontSize) < parseFloat(getComputedStyle(f).fontSize))) fail('power is not raised and smaller');
        }
        for (const s of f.querySelectorAll('.formula-fraction')) {
          const [top, bottom] = [...s.children].map(e => e.getBoundingClientRect());
          if (!(top.bottom <= bottom.top + 1) || getComputedStyle(s.firstElementChild).borderBottomStyle !== 'solid') fail('fraction is not stacked');
        }
      }
    }
    return { ...out, total: document.querySelectorAll('[role=math]').length };
  });
  counts.formulas += result.count;
  if (result.count !== result.total) problem('formula not shown', `${route} at ${width}px`, `${result.count} of ${result.total} can be seen`);
  for (const b of new Set(result.bad)) problem('formula is not drawn correctly', `${route} at ${width}px`, b);
}

// --- Run --------------------------------------------------------------------------------------------
const trees = catalog.filter(t => t.chapters.some(c => c.rendered)).map(t => ({ index: `${base}${t.slug}/`, lessons: t.chapters.filter(c => c.rendered).map(c => base + c.path.replace(/\.md$/, '/')) }));
const tasks = [];
for (const [route, widths] of [['android/architecture/activity/', [700, 1024, 1181, 1280, 1440, 1920, 375]], ['mobile-system-design/push-notifications/', [1024, 1181, 1280, 1440, 1920]]]) {
  for (const width of widths) tasks.push([bars, base + route, width, 'light']);
  for (const theme of ['dark', 'sepia', 'contrast']) tasks.push([bars, base + route, 1280, theme]);
}
for (const route of ['android/architecture/activity/', 'mobile-system-design/push-notifications/']) for (const width of [1280, 1440, 1920]) tasks.push([focus, base + route, width, null]);
for (const route of ['android/architecture/activity/', 'mobile-system-design/push-notifications/']) tasks.push([focus, base + route, 1440, '1300px']);
tasks.push([icons]);
routes.forEach((route, i) => { if (fs.readFileSync(path.join(dist, files[i]), 'utf8').includes('role="math"')) for (const width of [1280, 375]) tasks.push([math, route, width]); });
for (const t of trees) {
  const lesson = t.lessons[Math.floor(t.lessons.length / 2)];
  tasks.push([clicks, t.index, '.path-phase-grid a'], [clicks, t.index, '.path-actions a'], [clicks, lesson, '.breadcrumbs a,.chapter-navigation a'], [topicList, lesson], [links, t.index, 375], [links, lesson, 375]);
}
tasks.push([clicks, base, 'a']);
for (const route of routes) tasks.push([links, route]);

const started = Date.now();
async function worker() {
  const browser = await puppeteer.launch({ headless: true, args: ['--no-sandbox'] });
  try {
    const page = await browser.newPage();
    await page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }]);
    await page.goto(origin + base, { waitUntil: 'load' });
    while (tasks.length) {
      const [task, ...args] = tasks.shift();
      try { await task(page, ...args); } catch (error) { problem('check failed', args.join(' '), `${task.name}: ${error.message}`); }
    }
  } finally { await browser.close(); }
}
await Promise.all(Array.from({ length: WORKERS }, worker));
destinations();
server.close();
if (counts.pages !== routes.length) problem('check incomplete', 'all pages', `${counts.pages} of ${routes.length} pages checked`);
problems.sort((a, b) => (a.kind + a.where + a.detail).localeCompare(b.kind + b.where + b.detail));
const result = { done: true, ok: !problems.length, base, ...counts, themes: 4, problems };
if (resultFile) { fs.mkdirSync(path.dirname(resultFile), { recursive: true }); fs.writeFileSync(resultFile, JSON.stringify(result, null, 2) + '\n'); }
const kinds = {}; for (const p of problems) kinds[p.kind] = (kinds[p.kind] || 0) + 1;
for (const p of problems.slice(0, Number(process.env.NAVIGATION_SHOW || 12))) console.log(`${p.kind}: ${p.where}: ${p.detail}`);
console.log(JSON.stringify({ ok: result.ok, seconds: Math.round((Date.now() - started) / 1000), ...counts, kinds }));
process.exitCode = result.ok ? 0 : 1;
