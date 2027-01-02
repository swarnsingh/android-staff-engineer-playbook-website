// Clicks links in Chrome and compares where each click leads with the reviewed mapping, in two steps:
//   every link   each link on each page is clicked. Chrome says which address the click opens, after any script has
//                acted on it, and the move to another page is then stopped. One page load tests all of its links.
//   landings     a mouse click that really opens the page, for each distinct destination, each reviewed entry, every
//                ANR link and each kind of navigation link in each topic. The address, the page's own source name and
//                title, and the section in view must all match.
// DESTINATION_LANDINGS=all opens the page for every link (about 5 minutes).
// A link is found by its page, its place on the page and its label. Its address is never used to find it or to
// decide what to expect; those come from website/content/link-destinations.json through check_destinations.py --plan.
// Every run also proves that it can fail: ANR links are sent to a wrong but existing chapter in three ways, and the
// run fails if any of those clicks is accepted.
// Usage: node check_destinations.mjs <puppeteer dir> <dist dir> <plan.json> [result.json]
import { createRequire } from 'module';
import fs from 'fs';
import path from 'path';
import { serve } from './site_server.mjs';

const [, , pptr, distDir, planFile, resultFile] = process.argv;
const puppeteer = createRequire(path.join(pptr, 'package.json'))(pptr);
const plan = JSON.parse(fs.readFileSync(planFile, 'utf8'));
const WORKERS = Number(process.env.DESTINATION_WORKERS || 8);
const started = Date.now();
const ANR = 'android/performance/anrs', WRONG = 'android/compose/stability';

// --- Finding a link ---------------------------------------------------------------------------------
// Runs in the page before its own scripts: `findLink(item)` finds a link by place, label and order of appearance.
function helpers(places) {
  const text = e => e.textContent.replace(/\s+/g, ' ').trim();
  const place = a => (places.find(([mark]) => a.closest('.' + mark)) || [null, 'text'])[1];
  const show = everything => { const button = [...document.querySelectorAll('.navigation-scope button')].find(b => (text(b) === 'All topics') === everything); if (button.getAttribute('aria-pressed') !== 'true') button.click(); };
  window.findLink = item => {
    if (item.place === 'topic list start') {
      show(item.group === 'all');
      return [...document.querySelectorAll('.sidebar .learning-path')].filter(a => text(a) === item.label)[item.nth];
    }
    if (item.place === 'topic list') {
      show(true);
      const group = [...document.querySelectorAll('#topic-nav > details')].find(d => text(d.querySelector('summary > span:nth-child(2)')) === item.group);
      return group && [...group.querySelectorAll('a')].filter(a => text(a) === item.label)[item.nth];
    }
    return [...document.querySelectorAll('a[href]')].filter(a => text(a) === item.label && !a.closest('.sidebar,#resource-links') && place(a) === item.place)[item.nth];
  };
}

// Opens a page afresh. Puppeteer can take a late address change of the previous page for the arrival, so this waits
// until the document really is the new one: a used document carries `__used`.
async function open(page, site, at) {
  const pathname = site.base + (at ? at + '/' : '');
  await page.goto(site.origin + pathname, { waitUntil: 'domcontentloaded' });
  await page.waitForFunction(p => location.pathname === p && !window.__used && document.readyState !== 'loading', { timeout: 10000, polling: 20 }, pathname);
}

// --- Every link -------------------------------------------------------------------------------------
// Runs in the page: clicks each link, notes the address Chrome is about to open, and stays on this page.
async function addresses(items) {
  window.__used = true;
  let went = null;
  const note = e => { const to = new URL(e.destination.url); went = { path: to.pathname, anchor: decodeURIComponent(to.hash.slice(1)) }; if (to.pathname !== location.pathname) e.preventDefault(); };
  navigation.addEventListener('navigate', note);
  const out = [];
  for (const item of items) {
    const link = findLink(item);
    went = null;
    link?.click();
    for (let i = 0; link && !went && i < 20; i++) await new Promise(r => setTimeout(r, 10));   // a script may act later
    out.push(link ? went || { same: true, path: location.pathname, anchor: decodeURIComponent(location.hash.slice(1)) } : null);
  }
  navigation.removeEventListener('navigate', note);
  const own = [...document.querySelectorAll('a[href]')].filter(a => !a.closest('.sidebar,.skip,.page-outline,.mobile-outline') && a.origin === location.origin);
  return { out, links: own.length };
}

const name = (site, at, section) => `${at.slice(site.base.length).replace(/\/$/, '') || 'home page'}${section ? ' # ' + section : ''}`;
async function everyLink(page, site, items) {
  await open(page, site, items[0].page);
  const { out: went, links } = await page.evaluate(addresses, items);
  const expected = plan.linksOnPage[items[0].page], extra = links === expected ? [] : [{ ...items[0], why: `a script changed the number of links on this page from ${expected} to ${links}, so some are not checked` }];
  return extra.concat(items.flatMap((item, i) => {
    const at = went[i], path = item.to ? `${site.base}${item.to}/` : site.base;
    const section = item.anySection || (item.section ? item.anchors.includes(at?.anchor) : !at?.anchor);
    const why = !at ? 'the link is not on the page' : at.path !== path || !section ? `leads to ${name(site, at.path, at.anchor && '#' + at.anchor)}` : null;
    return why ? [{ ...item, why }] : [];
  }));
}

// --- One landing ------------------------------------------------------------------------------------
// Runs in the page: brings the link into view and returns the point to click, or why it cannot be clicked.
async function locate(item) {
  const frame = () => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)));
  if (item.place.startsWith('topic list')) { document.querySelector('#menu-toggle').click(); await frame(); }
  const link = findLink(item);
  if (!link) return { why: 'the link is not on the page' };
  for (let d = link.closest('details'); d; d = d.parentElement.closest('details')) d.open = true;
  const panel = link.closest('[role=tabpanel]');
  if (panel?.hidden) document.getElementById(panel.getAttribute('aria-labelledby')).click();
  await frame();
  link.scrollIntoView({ block: 'center', inline: 'center', behavior: 'instant' });
  await frame();
  const box = [...link.getClientRects()].sort((a, b) => b.width * b.height - a.width * a.height)[0];
  if (!box?.width || !box.height) return { why: 'the link is not visible' };
  const x = box.left + box.width / 2, y = box.top + box.height / 2, hit = document.elementFromPoint(x, y);
  if (!hit || hit.closest('a') !== link) return { why: 'something covers the link' };
  window.__used = true;
  return { x, y };
}

// Runs in the page: what a reader sees after the click. `wanted` only says which address and section to wait for.
function arrival(wanted) {
  const squash = t => (t || '').replace(/\s+/g, ' ').trim(), words = t => squash(t).toLowerCase().replace(/&/g, ' and ').match(/[\p{L}\p{N}]+/gu)?.join(' ') || '';
  const id = decodeURIComponent(location.hash.slice(1)), at = id && document.getElementById(id);
  const heading = at && (at.matches('h1,h2,h3,h4,h5,h6') ? at : at.querySelector('h1,h2,h3,h4,h5,h6'));
  const box = (heading || at || null)?.getBoundingClientRect();
  const name = heading ? squash(heading.textContent).replace(/\(~[^)]*min\)/, '').trim() : '';
  const state = { path: location.pathname, source: document.body?.dataset.source ?? null, title: squash(document.querySelector('h1')?.textContent), section: id ? name || '#' + id : null, anchor: id, inView: !id || !!box && box.top < innerHeight && box.bottom > 0 };
  const fresh = wanted.samePage || !window.__used;
  const section = !wanted.section || (wanted.section.startsWith('#') ? '#' + id === wanted.section : words(name) === words(wanted.section));
  return { ...state, done: fresh && document.readyState !== 'loading' && state.path === wanted.path && section && state.inView, sectionOk: section };
}

async function click(page, site, item) {
  const wanted = { path: item.to ? `${site.base}${item.to}/` : site.base, section: item.section, samePage: item.to === item.page };
  const from = `${site.base}${item.page ? item.page + '/' : ''}`;
  if (await page.evaluate(() => location.pathname).catch(() => '') !== from || page.dirty) await open(page, site, item.page);
  page.dirty = true;
  await page.evaluate(() => document.fonts.ready.then(() => { }));
  const point = await page.evaluate(locate, item);
  if (point.why) return point.why;
  await page.mouse.click(point.x, point.y);
  // Poll until the expected page appears, or until the address has settled on another one.
  let now = null;
  for (let end = Date.now() + 4000, wrong = 0; Date.now() < end && wrong < 15; await new Promise(r => setTimeout(r, 10))) {
    now = await page.evaluate(arrival, wanted).catch(() => null);   // the page is being replaced
    if (now?.done) break;
    wrong = now && now.path !== wanted.path && now.path !== from ? wrong + 1 : 0;
  }
  if (!now) return 'the click never finished';
  const source = item.to && item.to !== 'design-system' ? item.to + '.md' : null;
  const found = name(site, now.path, now.section);
  if (now.path !== wanted.path) return `leads to ${found}`;
  if (now.source !== source || now.title !== item.title) return `the address is right but the page is "${now.title}" (${now.source})`;
  if (!now.sectionOk) return `leads to ${found}`;
  if (!now.inView) return `section "${now.section}" is not in view`;
  return now.done ? null : 'nothing happens';
}

// --- Run --------------------------------------------------------------------------------------------
// Each worker keeps one browser. After a landing it goes on from the page it reached when that page has links left.
async function run(site, items, landings, workers) {
  const group = list => list.reduce((m, item) => m.set(item.page, [...(m.get(item.page) || []), item]), new Map());
  const pages = [...group(items).values()].sort((a, b) => b.length - a.length), left = group(landings);
  const wrong = [], landedWrong = [];
  let clicks = 0, landed = 0;
  const next = at => {
    const from = left.has(at) ? at : [...left].reduce((a, b) => b[1].length > a[1].length ? b : a, [null, []])[0];
    if (from === null) return null;
    const list = left.get(from), item = list.shift();
    if (!list.length) left.delete(from);
    return item;
  };
  async function worker() {
    const browser = await puppeteer.launch({ headless: true, args: ['--no-sandbox'] });
    try {
      const page = await browser.newPage();
      await page.setViewport({ width: 1280, height: 900 });
      await page.emulateMediaFeatures([{ name: 'prefers-reduced-motion', value: 'reduce' }]);
      await page.evaluateOnNewDocument(helpers, plan.places);
      for (let list; (list = pages.shift());) {
        try { wrong.push(...await everyLink(page, site, list)); clicks += list.length; } catch (error) { wrong.push({ ...list[0], why: `check failed: ${error.message}` }); }
      }
      let at = null;
      page.dirty = true;
      for (let item; (item = next(at));) {
        let why;
        try { why = await click(page, site, item); } catch (error) { why = `check failed: ${error.message}`; }
        landed++;
        if (why) landedWrong.push({ ...item, why });
        page.dirty = !!why || item.to === item.page;   // start again from a clean page after a fault or an in-page link
        at = item.to;
      }
    } finally { await browser.close(); }
  }
  await Promise.all(Array.from({ length: workers }, worker));
  return { wrong, landedWrong, clicks, landed };
}

// --- Proof that the check can fail ------------------------------------------------------------------
const anr = plan.clicks.filter(c => c.to === ANR && c.page !== ANR && c.place !== 'topic list');
const href = (base, page) => new RegExp(`href="${base}${page}/`, 'g');
const wrongPage = fs.readFileSync(path.join(distDir, WRONG, 'index.html'), 'utf8');
const controls = [
  ['the address in the page is wrong', base => html => html.replace(href(base, ANR), `href="${base}${WRONG}/`), true],
  ['the address is right but a script sends the click elsewhere', base => html => html.replace('</body>', `<script>addEventListener('click',e=>{const a=e.target.closest('a');if(a&&a.pathname==='${base}${ANR}/'){e.preventDefault();location.href='${base}${WRONG}/'}},true)</script></body>`), true],
  ['the address is right but another chapter is served there', base => (html, at) => at === `${base}${ANR}/` ? wrongPage : html, false],
];
const landings = plan.clicks.filter(c => c.land || process.env.DESTINATION_LANDINGS === 'all');
const proving = Promise.all(controls.map(async ([how, change, visible]) => {
  const site = await serve(distDir, change(plan.base));
  const { wrong, landedWrong } = await run(site, anr, anr, 1);
  site.close();
  const caught = list => list.filter(f => /leads to android\/compose\/stability|but the page is "Compose Stability/.test(f.why)).length;
  // Only a landing can notice that the right address shows the wrong chapter.
  return { how, links: anr.length, caughtByAddress: visible ? caught(wrong) : 'not possible', caughtByLanding: caught(landedWrong) };
}));
// The other way round: a section that the mapping does not mention is only listed as unreviewed, so it must be accepted
// on the right chapter, unless a script added it to a link that has none. Both the links and the expectations are set
// here, so the proof does not depend on the sections that ANR links have in the built site.
async function withUnmappedSection(anySection) {
  const items = anr.map(c => ({ ...c, section: null, anchors: [], anySection }));
  const site = await serve(distDir, html => html.replace(new RegExp(`href="${plan.base}${ANR}/(?:#[^"]*)?"`, 'g'), `href="${plan.base}${ANR}/#overview"`));
  const { wrong, landedWrong } = await run(site, items, anySection ? items : [], 1);
  site.close();
  return wrong.length + landedWrong.length;
}
const [proofs, refused, caughtAdded] = await Promise.all([proving, withUnmappedSection(true), withUnmappedSection(false)]);

const site = await serve(distDir);
const { wrong, landedWrong, clicks, landed } = await run(site, plan.clicks, landings, WORKERS);
site.close();

const describe = f => `${f.page || 'home page'}: ${f.place} link "${f.label}"${f.nth ? ` (number ${f.nth + 1})` : ''}: ${f.why}; expected ${f.to || 'home page'}${f.section ? ' # ' + f.section : ''}`;
const problems = [...new Set([...wrong, ...landedWrong].map(describe))].sort();
if (!anr.length) problems.push('the plan has no ANR link, so the check cannot prove that it can fail');
for (const p of proofs) for (const [step, n] of [['the address step', p.caughtByAddress], ['the landing step', p.caughtByLanding]]) if (n !== p.links && n !== 'not possible') problems.push(`this check is not reliable: when ${p.how}, ${step} caught ${n} of ${p.links} ANR links`);
if (refused) problems.push(`this check is too strict: it refused ${refused} ANR links to an unreviewed section of the right chapter`);
if (caughtAdded !== anr.length) problems.push(`this check is not reliable: when a section was added to ANR links that have none, it caught ${caughtAdded} of ${anr.length}`);
if (clicks !== plan.clicks.length || landed !== landings.length) problems.push(`check incomplete: ${clicks} of ${plan.clicks.length} links clicked, ${landed} of ${landings.length} landings`);
const places = {}; for (const c of plan.clicks) places[c.place] = (places[c.place] || 0) + 1;
const result = { done: true, ok: !problems.length, base: plan.base, links: plan.counts.links, matched: plan.counts.matched, flaggedLinks: plan.counts.review || 0, clicks, places, landings: landed, destinationsOpened: new Set(landings.map(c => c.to)).size, review: plan.review, unreviewed: plan.unreviewed, proofs, problems };
if (resultFile) { fs.mkdirSync(path.dirname(resultFile), { recursive: true }); fs.writeFileSync(resultFile, JSON.stringify(result, null, 2) + '\n'); }
for (const p of problems.slice(0, Number(process.env.DESTINATION_SHOW || 12))) console.log(p);
console.log(JSON.stringify({ ok: result.ok, seconds: Math.round((Date.now() - started) / 1000), clicks, landings: landed, anrProofs: proofs.map(p => `${p.caughtByAddress}, ${p.caughtByLanding} of ${p.links}`), problems: problems.length }));
process.exitCode = result.ok ? 0 : 1;
