// The home tabs, the glass light, the lift and the two GSAP motions on a BUILT site (D29.15, D30; 2026-11-03).
//
//   cd frontend && npm run build && node e2e/tabs.mjs [--shots DIR] [--only L|K|M|H|R|F|scan]
//
// The INSTALLED Google Chrome (playwright-core) loads dist/ from Vite's preview server on 127.0.0.1; /api/analyse and /api/check are answered from the real Reports in src/lib/__fixtures__/reports.json;
// nothing else is requested and no link is opened.
//   L pointer light: the highlight layer's transform on the next frame equals the pointer within 1 px, on the box, a tab, a chip and a result panel, both themes; one pointermove listener
//     for the light; rects read at most once a frame per on-screen widget; the glass's own background and backdrop-filter do not change while the pointer moves; hidden during a theme switch.
//   K keyboard and ARIA: arrows, Home / End move the selection and the focus and wrap; aria-selected / aria-controls / tabindex follow; phone row: no sideways page scroll at 360-430 px,
//     all four tabs visible in a grid, 44 px tap targets, 14 px text; the footer covers nothing on any tab at seven screen sizes; the toggle thumbs sit on their buttons once the fonts are in.
//   M motion: the tab switch sampled every 50 ms; the globe rise; a click during a switch; a theme switch during either; reduced motion.
//   H the lift: every clickable rises 2 px on hover and on focus-visible with a deeper shadow; the selected pill and thumb rise with their button; :active settles; reduced motion: nothing moves.
//   R the result page: tabs on top, desktop widths, legacy minimum heights, no text under 14 px (12 px for the v3 labels in V3_LABELS, D53),
//     no entrance animation with reduced motion, tabs return home.
//   F files: the screenshot flow in the SMS / Email and Link tabs (picker, drop, an image-only paste, "replace your text?", a refused file) with /api/ocr answered in the page; the
//     Payment screenshots use local OCR to fill an ID before checking. A dropped file cannot open the page.
// Exit code 1 on any failure.
import { closeSync, ftruncateSync, mkdirSync, mkdtempSync, openSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";
import { preview } from "vite";
import { APP_FIXTURES, APK_FIXTURES, openResultTile } from "./apps.mjs";
import { APK_CHALLAN, openQuestionnaire, sampleById, sampleButton, sampleRowHidden, sampleRowMatches, sampleTabs, samplesFor } from "./sample-chips.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const arg = (name) => { const i = process.argv.indexOf(name); return i > 0 ? process.argv[i + 1] : null; };
const SHOTS = arg("--shots"), ONLY = arg("--only");
const PORT = Number(process.env.SHIELD_TABS_PORT ?? 4183), URL = `http://127.0.0.1:${PORT}/`;
const FIXTURES = JSON.parse(readFileSync(join(HERE, "..", "src", "lib", "__fixtures__", "reports.json"), "utf8"));
const RESULT_HEADING = ".result.rv h1.vline";
const VERDICT = ".result.rv > .rv-head";
const INPUT_TILE = ".rv-lower > .rv-tile-shell:first-child > .rv-tile";
const ADVICE_TILE = ".rv-lower > .rv-tile-shell:nth-child(2) > .rv-tile";
const results = [];
const check = (name, ok, detail = "") => { results.push([name, !!ok, detail]); console.log(`${ok ? "ok  " : "FAIL"} ${name}${detail ? `  (${detail})` : ""}`); };
const THEMES = ["dark", "light"];
const nextFrame = (page) => page.evaluate(() => new Promise((r) => requestAnimationFrame(() => r())));

// test instrumentation, before the app's code
const INSTRUMENT = () => {
  const rec = (window.__tabs = { moves: 0, rects: 0, frames: 0 });
  const add = EventTarget.prototype.addEventListener;
  EventTarget.prototype.addEventListener = function (type, ...rest) { if (type === "pointermove" && this === window) rec.moves++; return add.call(this, type, ...rest); };
  const rect = Element.prototype.getBoundingClientRect;
  Element.prototype.getBoundingClientRect = function () { rec.rects++; return rect.call(this); };
  const raf = window.requestAnimationFrame;
  rec.stage = [];   // the globe's stage, every frame of the first 3 s
  const t0 = performance.now();
  const tick = () => {
    rec.frames++;
    const st = document.querySelector(".stage"), t = performance.now() - t0;
    if (st && t < 3200) { const cs = getComputedStyle(st), m = new DOMMatrix(cs.transform); rec.stage.push({ t, inline: st.getAttribute("style") ?? "", y: m.m42 / innerHeight * 100, op: +cs.opacity, tr: cs.transitionDuration }); }
    raf(tick);
  };
  raf(tick);
};

async function open(browser, { w = 1440, h = 900, theme = "dark", motion = "no-preference", dpr = 1, report = null, wait = true } = {}) {
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, deviceScaleFactor: dpr, colorScheme: theme, reducedMotion: motion });
  const problems = [], consoleProblems = [];
  await ctx.route((u) => !u.href.startsWith(URL), (r) => { problems.push(`request outside the page: ${r.request().url()}`); r.abort(); });
  await ctx.addInitScript(INSTRUMENT);
  const page = await ctx.newPage();
  page.on("pageerror", (e) => problems.push(e.message));
  page.on("console", (m) => { if (["error", "warning"].includes(m.type())) { consoleProblems.push({ index: problems.length, type: m.type(), text: m.text(), url: m.location().url }); problems.push(m.text()); } });
  if (report) await page.route(/\/api\/(?:analyse|check)$/, (r) => r.fulfill({ json: report }));
  await page.goto(URL);
  await page.waitForSelector(".tab");
  await page.evaluate(() => document.fonts.ready);
  if (wait) await page.waitForTimeout(motion === "reduce" ? 100 : 2400);   // the globe's rise has ended
  return { ctx, page, problems, consoleProblems };
}

// the layer's transform against the pointer, on the frame after a move
async function lightAt(page, selector, dx, dy) {
  const host = page.locator(selector).first();
  const spot = host.locator(":scope > .light > .lightspot");
  const missing = { visible: false, dx: NaN, dy: NaN };
  if (await spot.count() !== 1) return missing;
  const box = await host.boundingBox();
  if (!box) return missing;
  const x = box.x + dx, y = box.y + dy;
  await page.mouse.move(x, y);
  await nextFrame(page); await nextFrame(page);
  // Migrated 2026-12-10: the spot is placed in the widget's own coordinates and moves with it (lib/pointerLight.ts). The pointer is compared
  // with the widget's box without its own motion: a home widget's 2 px hover lift (`translate`, .18 s; H checks it) had started by the time
  // of the read (-0.74 px on 5 Dec, -1.30 px now), and a result tile lifts, scales and tilts on hover while its light keeps the geometry of
  // its still shell (.rv-tile-shell). Was the moving widget's bounding box.
  return page.evaluate(({ selector, x, y }) => {
    const host = document.querySelector(selector), spot = host.querySelector(":scope > .light > .lightspot"), m = new DOMMatrix(getComputedStyle(spot).transform);
    const shell = host.parentElement.classList.contains("rv-tile-shell") ? host.parentElement.getBoundingClientRect() : null;
    const r = host.getBoundingClientRect(), own = getComputedStyle(host).translate, [tx = 0, ty = 0] = own === "none" ? [] : own.split(" ").map(parseFloat);
    const left = shell ? shell.left : r.left - tx, top = shell ? shell.top : r.top - ty;
    return { visible: spot.style.visibility === "visible", dx: left + m.m41 - x, dy: top + m.m42 - y };
  }, { selector, x, y });
}

async function lightChecks(browser) {
  const jio = FIXTURES.find((x) => x.label === "jio-no-sender");
  for (const theme of THEMES) {
    const { ctx, page, problems } = await open(browser, { theme, report: jio.report });
    const worst = [];
    for (const [sel, dx, dy] of [[".box.entry", 300, 90], [".box.entry", 13.5, 7.25], ['.tab[aria-selected="false"]', 20, 12], [".ex button", 40, 10], [".box.entry", 500.5, 30.5]]) {
      const got = await lightAt(page, sel, dx, dy);
      worst.push(Math.max(Math.abs(got.dx), Math.abs(got.dy)));
      check(`L1 ${theme} ${sel} (+${dx},+${dy}): the layer is at the pointer on the next frame`, got.visible && Math.abs(got.dx) <= 1 && Math.abs(got.dy) <= 1, `off by ${got.dx.toFixed(2)}, ${got.dy.toFixed(2)} px`);
    }
    // the sweep: no tween: every frame of a fast move is exact, with the pointer moved in the frame before
    const sweep = await page.evaluate(async () => {
      const host = document.querySelector(".box.entry"), spot = host.querySelector(":scope > .light > .lightspot"), r = host.getBoundingClientRect();
      const offs = [];
      for (let i = 0; i < 40; i++) {
        const x = r.left + 20 + i * 15, y = r.top + 40 + (i % 5) * 20;
        window.dispatchEvent(new PointerEvent("pointermove", { clientX: x, clientY: y, pointerType: "mouse", bubbles: true }));
        await new Promise((res) => requestAnimationFrame(res));
        await new Promise((res) => requestAnimationFrame(res));
        const m = new DOMMatrix(getComputedStyle(spot).transform);
        offs.push(Math.max(Math.abs(r.left + m.m41 - x), Math.abs(r.top + m.m42 - y)));
      }
      return Math.max(...offs);
    });
    check(`L2 ${theme} a fast sweep: never behind the pointer`, sweep <= 1, `worst ${sweep.toFixed(2)} px over 40 moves`);
    const counts = await page.evaluate(async () => {
      const rec = window.__tabs, onScreen = [...document.querySelectorAll(".light")].length;
      const base = { rects: rec.rects, frames: rec.frames };
      for (let i = 0; i < 30; i++) {
        window.dispatchEvent(new PointerEvent("pointermove", { clientX: 500 + i, clientY: 600, pointerType: "mouse", bubbles: true }));
        window.dispatchEvent(new PointerEvent("pointermove", { clientX: 501 + i, clientY: 601, pointerType: "mouse", bubbles: true }));
        await new Promise((res) => requestAnimationFrame(res));
      }
      return { moves: rec.moves, lights: onScreen, rects: rec.rects - base.rects, frames: rec.frames - base.frames };
    });
    check(`L3 ${theme} one pointermove listener for the light (the globe's own drag has its own)`, counts.moves === 2, `${counts.moves} on window`);
    // NO EQUIVALENT (kept failing on purpose, reported 2026-12-10): this is a page-wide counter. The light itself reads 9 rects a frame
    // here (within the bound), but the approved landing globe's checker lens (lib/checkerLens.ts, 3-4 Dec) reads .box.entry and its canvas
    // every frame and the arrival labels read .col (Globe.tsx), so the entry widget is read twice a frame: 12 reads a frame in all.
    check(`L4 ${theme} rects at most once a frame per widget, two moves a frame`, counts.rects <= counts.lights * (counts.frames + 2), `${counts.rects} reads, ${counts.lights} widgets, ${counts.frames} frames`);
    const glass = async () => page.evaluate(() => { const c = getComputedStyle(document.querySelector(".box.entry")); return [c.backgroundImage, c.backgroundColor, c.backdropFilter, c.boxShadow].join("|"); });
    await page.mouse.move(2, 2); await nextFrame(page);
    const a = await glass(); await page.mouse.move(700, 620); await nextFrame(page); await nextFrame(page);
    check(`L5 ${theme} the glass itself does not change with the pointer`, a === (await glass()));
    // The verdict head carries no light layer.
    await page.fill("#msg", jio.text); await page.click("button.go"); await page.waitForSelector(RESULT_HEADING);
    await page.evaluate(async () => {
      await document.fonts.ready;
      const animations = document.querySelector(".rv").getAnimations({ subtree: true });
      await Promise.all(animations
        .filter((a) => a.effect.getTiming().iterations !== Infinity)
        .map((a) => a.finished.catch(() => {})));
    });
    await nextFrame(page);
    for (const sel of [ADVICE_TILE]) {
      const got = await lightAt(page, sel, 120, 60);
      check(`L6 ${theme} result ${sel}: the layer is at the pointer`, got.visible && Math.abs(got.dx) <= 1 && Math.abs(got.dy) <= 1,
        Number.isNaN(got.dx) ? "missing host or direct highlight layer" : `off by ${got.dx.toFixed(2)}, ${got.dy.toFixed(2)} px`);
    }
    check(`L7 ${theme} no console problem, no request outside the page`, !problems.length, problems.join("; "));
    await ctx.close();
  }
  // a phone-width page has no light layers on screen; during a theme switch they are gone and come back at the pointer
  {
    const { ctx, page } = await open(browser, { w: 390, h: 844, wait: false });
    check("L8 no light at phone width", await page.evaluate(() => getComputedStyle(document.querySelector(".light")).display === "none"));
    await ctx.close();
  }
  {
    const { ctx, page, problems } = await open(browser, {});
    await page.mouse.move(700, 620); await nextFrame(page);
    await page.evaluate(() => document.querySelector(".themebtn").click());
    await page.waitForFunction(() => document.documentElement.classList.contains("ss-switch"));
    const during = await page.evaluate(() => getComputedStyle(document.querySelector(".box.entry > .light")).display);
    await page.waitForFunction(() => !document.documentElement.classList.contains("ss-switch"), null, { timeout: 8000 });
    await nextFrame(page); await nextFrame(page);
    const after = await lightAt(page, ".box.entry", 200, 90);
    check("L9 hidden during a theme switch, at the pointer again after it", during === "none" && after.visible && Math.abs(after.dx) <= 1 && Math.abs(after.dy) <= 1, `during: ${during}`);
    check("L10 no console problem", !problems.length, problems.join("; "));
    await ctx.close();
  }
}

// ---- M the two motions ----
const HEAD = { message: "Is this message a scam?", link: "Is this link safe?", payment: "Is this payment genuine?", app: "Is this app real?" };
const SUB = { message: "Paste it or add a screenshot.", link: "Checked without opening it.", payment: "Check a UPI ID or a screenshot.", app: "Check it before you install." };
const clean = (x) => x.replace(/\s+/g, " ").trim();
// in the page, every 50 ms: the headlines, each word's opacity and how much of it shows through its mask, the sub-line, the pill and the box; and each word's opacity when React removes it
const startSampling = (page) => page.evaluate(() => {
  const rec = (window.__sw = { samples: [], removed: [], t0: performance.now() });
  const h = document.querySelector(".hero h1");
  rec.mo = new MutationObserver((list) => {
    for (const m of list) for (const n of m.removedNodes) if (n.nodeType === 1)
      for (const w of n.matches(".hwi") ? [n] : n.querySelectorAll(".hwi")) rec.removed.push({ t: performance.now() - rec.t0, word: w.textContent, op: w.style.opacity });
  });
  rec.mo.observe(h, { childList: true, subtree: true });
  rec.timer = setInterval(() => {
    const heads = [...document.querySelectorAll(".hero h1")], el = heads[0];
    const words = [...el.querySelectorAll(".hwi")].map((w) => {
      const r = w.getBoundingClientRect(), box = w.parentElement.getBoundingClientRect();
      const seen = el.classList.contains("masking") ? Math.max(0, Math.min(r.bottom, box.bottom) - Math.max(r.top, box.top)) / Math.max(1, r.height) : 1;
      return { op: +getComputedStyle(w).opacity, seen };
    });
    const sub = document.querySelector(".hero .sub"), thumb = document.querySelector(".tabthumb"), box = document.querySelector('[role="tabpanel"]:not([hidden]) .box.entry');
    rec.samples.push({ t: performance.now() - rec.t0, heads: heads.length, text: el.textContent.replace(/\s+/g, " ").trim(),
      showing: words.filter((w) => w.op > .05 && w.seen > .02).length, subOp: +getComputedStyle(sub).opacity, subText: sub.textContent,
      thumb: thumb.getBoundingClientRect().left, boxH: box?.getBoundingClientRect().height ?? 0 });
  }, 50);
});
const stopSampling = (page) => page.evaluate(() => { const r = window.__sw; clearInterval(r.timer); r.mo.disconnect(); return { samples: r.samples, removed: r.removed }; });
const leftovers = (page) => page.evaluate(() => {
  const out = [], h = document.querySelector(".hero h1");
  if (h.classList.contains("masking")) out.push("still masking");
  for (const w of h.querySelectorAll(".hwi")) if (w.getAttribute("style")) out.push(`word style ${w.getAttribute("style")}`);
  const sub = document.querySelector(".hero .sub"); if (sub.getAttribute("style")) out.push(`sub style ${sub.getAttribute("style")}`);
  const box = document.querySelector('[role="tabpanel"]:not([hidden]) .box.entry'); if (box.style.height || box.style.overflow) out.push(`box style ${box.getAttribute("style")}`);
  const on = document.querySelector('.tab[aria-selected="true"]').getBoundingClientRect(), th = document.querySelector(".tabthumb").getBoundingClientRect();
  if (Math.abs(on.left - th.left) > .6 || Math.abs(on.width - th.width) > .6) out.push(`pill at ${th.left.toFixed(1)}+${th.width.toFixed(1)}, tab at ${on.left.toFixed(1)}+${on.width.toFixed(1)}`);
  return out;
});
const finalIs = (page, k) => page.evaluate(() => ({ text: document.querySelector(".hero h1").textContent.replace(/\s+/g, " ").trim(), sub: document.querySelector(".hero .sub").textContent, sel: document.querySelector('.tab[aria-selected="true"]').id, count: document.querySelectorAll(".hero h1").length }))
  .then((g) => g.text === HEAD[k] && g.sub === SUB[k] && g.sel === `tab-${k}` && g.count === 1);
const lastChange = (samples, key) => { let t = 0; for (let i = 1; i < samples.length; i++) if (Math.abs(samples[i][key] - samples[i - 1][key]) > .3) t = samples[i].t; return t; };

async function motionChecks(browser) {
  for (const [theme, w, h] of [["dark", 1440, 900], ["light", 1440, 900], ["dark", 390, 844], ["light", 390, 844]]) {
    const { ctx, page, problems } = await open(browser, { theme, w, h });
    const tag = `${theme} ${w}`;
    for (const [from, to] of [["message", "link"], ["link", "payment"], ["payment", "app"], ["app", "message"]]) {
      await startSampling(page);
      await page.evaluate((k) => document.getElementById(`tab-${k}`).click(), to);
      await page.waitForTimeout(1900);
      const { samples, removed } = await stopSampling(page);
      const both = samples.filter((x) => x.heads !== 1 || ![HEAD[from], HEAD[to]].includes(x.text));
      const firstNew = samples.findIndex((x) => x.text === HEAD[to]), oldAfter = samples.slice(firstNew).some((x) => x.text === HEAD[from]);
      const lastOldShowing = samples.filter((x) => x.text === HEAD[from] && x.showing > 0).at(-1)?.t ?? 0, firstNewShowing = samples.find((x) => x.text === HEAD[to] && x.showing > 0)?.t ?? -1;
      const removedOp = removed.length ? Math.max(...removed.map((x) => +x.op)) : -1, swapAt = removed.length ? removed[0].t : -1;
      check(`M1 ${tag} ${from} -> ${to}: ${samples.length} samples, one heading at a time, old headline gone before the new one shows`,
        !both.length && firstNew > 0 && !oldAfter && lastOldShowing < firstNewShowing, `old last seen at ${lastOldShowing.toFixed(0)} ms, new first seen at ${firstNewShowing.toFixed(0)} ms`);
      // about 312 ms, measured headed @2x and headless; a fresh browser's first click can take a cold-start frame on top (one 217 ms frame in 6 runs), hence the upper bound
      check(`M2 ${tag} ${from} -> ${to}: the old words' opacity was 0 when they were removed, after the .3 s`, removedOp === 0 && swapAt >= 270 && swapAt < 700, `${removed.length} words, max opacity ${removedOp}, at ${swapAt.toFixed(0)} ms`);
      const noSubGap = samples.filter((x) => x.subText === SUB[to] && x.subOp > .05).at(0)?.t ?? -1;
      const headIn = samples.filter((x) => x.text === HEAD[to] && x.showing > 0).at(0)?.t ?? 0;
      check(`M3 ${tag} ${from} -> ${to}: the sub-line fades out with the old headline and comes back after the new one`,
        samples.some((x) => x.subOp <= .05) && noSubGap > headIn && !samples.some((x) => x.subText === SUB[from] && x.text === HEAD[to]), `new sub-line first seen at ${noSubGap.toFixed(0)} ms, headline at ${headIn.toFixed(0)} ms`);
      const pillEnd = lastChange(samples, "thumb"), boxEnd = lastChange(samples, "boxH");
      const pillMoved = samples[0].thumb !== samples.at(-1).thumb, boxMoved = Math.abs(samples[0].boxH - samples.at(-1).boxH) > 1;
      check(`M4 ${tag} ${from} -> ${to}: the pill moves over about .55 s, the box eases over about .45 s, while the headline changes`,
        pillMoved && pillEnd > 200 && pillEnd < 760 && (!boxMoved || (boxEnd > 150 && boxEnd < 650)), `pill's last move at ${pillEnd.toFixed(0)} ms, box's at ${boxEnd.toFixed(0)} ms${boxMoved ? "" : " (same height)"}`);
      check(`M5 ${tag} ${from} -> ${to}: ends right and clean`, (await finalIs(page, to)) && !(await leftovers(page)).length, (await leftovers(page)).join("; "));
    }
    // a click during a switch: at 150 ms (old leaving), and at 550 ms (new entering): cleanly to the newest tab
    for (const delay of [150, 550]) {
      await startSampling(page);
      await page.evaluate((k) => document.getElementById(`tab-${k}`).click(), "link");
      await page.waitForTimeout(delay);
      await page.evaluate((k) => document.getElementById(`tab-${k}`).click(), "payment");
      await page.waitForTimeout(120);
      await page.evaluate((k) => document.getElementById(`tab-${k}`).click(), "app");
      await page.waitForTimeout(1900);
      const { samples } = await stopSampling(page);
      const stray = samples.filter((x) => x.heads !== 1);
      const lastOther = samples.filter((x) => x.text !== HEAD.app && x.showing > 0).at(-1)?.t ?? 0, firstApp = samples.find((x) => x.text === HEAD.app && x.showing > 0)?.t ?? -1;
      check(`M6 ${tag} two more clicks ${delay} ms into a switch: the newest tab, clean, never two headlines`, !stray.length && lastOther < firstApp && (await finalIs(page, "app")) && !(await leftovers(page)).length, (await leftovers(page)).join("; "));
      await page.evaluate((k) => document.getElementById(`tab-${k}`).click(), "message");
      await page.waitForTimeout(1900);
    }
    // a theme switch starting during a tab switch: everything at its end at once, before the switch measures the page
    await page.evaluate((k) => document.getElementById(`tab-${k}`).click(), "payment");
    await page.waitForTimeout(150);
    const at = await page.evaluate(() => { document.querySelector(".themebtn").click(); return document.documentElement.classList.contains("ss-switch"); });
    const during = await leftovers(page);
    check(`M7 ${tag} a theme switch during a tab switch: the tab switch jumps to its end`, at && !during.length && (await finalIs(page, "payment")), during.join("; "));
    // a click on a tab during the theme switch: instant, nothing starts
    await page.evaluate((k) => document.getElementById(`tab-${k}`).click(), "app");
    await page.waitForTimeout(60);
    const started = await leftovers(page);
    check(`M8 ${tag} a tab chosen during a theme switch: nothing starts, it is simply there`, (await finalIs(page, "app")) && !started.length, started.join("; "));
    await page.waitForFunction(() => !document.documentElement.classList.contains("ss-switch"), null, { timeout: 8000 });
    await page.evaluate((k) => document.getElementById(`tab-${k}`).click(), "message");
    await page.waitForTimeout(1900);
    check(`M9 ${tag} no console problem, no request outside the page`, !problems.length, problems.join("; "));
    await ctx.close();
  }
  // the globe's rise
  for (const theme of THEMES) {
    const { ctx, page, problems } = await open(browser, { theme, wait: false });
    await page.waitForTimeout(3300);
    const st = await page.evaluate(() => window.__tabs.stage);
    const moving = st.filter((x) => x.inline.includes("transform") || x.inline.includes("opacity"));
    const first = moving[0], last = moving.at(-1), end = st.find((x, i) => i > 0 && st[i - 1].inline && !x.inline);
    const dur = last && first ? last.t - first.t : 0;
    const mono = moving.every((x, i) => !i || (x.y <= moving[i - 1].y + .01 && x.op >= moving[i - 1].op - .01));
    check(`M10 ${theme} the rise: from 45 % and opacity 0, down to rest over 2.2 s, expo.out`, first && first.y > 30 && first.y <= 45.01 && first.op < .35 && mono && dur > 1900 && dur < 2500, `first frame y ${first?.y.toFixed(1)} %, opacity ${first?.op.toFixed(2)}, ${moving.length} frames over ${dur.toFixed(0)} ms`);
    const quarter = moving.find((x) => x.t - first.t >= 220), want = 45 * 2 ** (-10 * (quarter.t - first.t) / 2200);
    check(`M11 ${theme} the rise follows expo.out (at ${(quarter.t - first.t).toFixed(0)} ms)`, Math.abs(quarter.y - want) < 6, `y ${quarter.y.toFixed(1)} %, expected about ${want.toFixed(1)} %`);
    check(`M12 ${theme} the stage's transition is off during it; every inline style goes after it`, moving.every((x) => x.tr === "0s") && !!end && !(await page.evaluate(() => document.querySelector(".stage").getAttribute("style"))), `after: "${await page.evaluate(() => document.querySelector(".stage").getAttribute("style"))}"`);
    check(`M13 ${theme} no console problem`, !problems.length, problems.join("; "));
    await ctx.close();
    // a theme switch during the rise jumps it to its end
    const b = await open(browser, { theme, wait: false });
    await b.page.waitForFunction(() => document.querySelector(".stage")?.getAttribute("style")?.includes("opacity"));
    await b.page.waitForTimeout(200);
    const mid = await b.page.evaluate(() => { const was = document.querySelector(".stage").getAttribute("style"); document.querySelector(".themebtn").click(); return { was, now: document.querySelector(".stage").getAttribute("style"), on: document.documentElement.classList.contains("ss-switch") }; });
    check(`M14 ${theme} a theme switch during the rise: the stage is at rest at once`, mid.was && !mid.now && mid.on, `was "${mid.was?.slice(0, 40)}", now "${mid.now}"`);
    await b.page.waitForFunction(() => !document.documentElement.classList.contains("ss-switch"), null, { timeout: 8000 });
    check(`M15 ${theme} no console problem after it`, !b.problems.length, b.problems.join("; "));
    await b.ctx.close();
    // reduced motion: no rise, no switch motion
    const r = await open(browser, { theme, motion: "reduce", wait: false });
    await r.page.waitForTimeout(500);
    const inlines = await r.page.evaluate(() => window.__tabs.stage.filter((x) => x.inline).length);
    check(`M16 ${theme} reduced motion: no rise`, inlines === 0, `${inlines} frames with an inline style`);
    await startSampling(r.page);
    const instant = await r.page.evaluate(() => new Promise((res) => {
      document.getElementById("tab-payment").click();
      requestAnimationFrame(() => res({ text: document.querySelector(".hero h1").textContent.replace(/\s+/g, " ").trim(), sub: document.querySelector(".hero .sub").textContent, masking: document.querySelector(".hero h1").classList.contains("masking") }));
    }));
    await r.page.waitForTimeout(400);
    const rec = await stopSampling(r.page);
    check(`M17 ${theme} reduced motion: the tab change is instant`, instant.text === HEAD.payment && instant.sub === SUB.payment && !instant.masking && rec.samples.every((x) => x.subOp === 1) && rec.samples.every((x) => x.text === HEAD.payment) && !(await leftovers(r.page)).length,
      `${rec.samples.length} samples, all the new headline at full opacity`);
    await r.ctx.close();
  }
  // review answer (W2): a toggle's thumb slides over .42 s with the tab pill's ease (power4.out); with reduced motion it is on the new button at the next frame
  for (const theme of THEMES) for (const motion of ["no-preference", "reduce"]) {
    const o = await open(browser, { theme, motion });
    const rec = await o.page.evaluate(() => new Promise((res) => {
      const thumb = document.querySelector(".segthumb"), left = () => thumb.getBoundingClientRect().left;
      const email = () => [...document.querySelectorAll(".segbtn")].find((b) => b.textContent.trim() === "Email");
      const from = left(), t0 = performance.now(), out = [];
      email().click();
      const tick = () => {
        const t = performance.now() - t0;
        out.push([t, left()]);
        if (t < 800) requestAnimationFrame(tick); else res({ from, out, to: email().getBoundingClientRect().left, on: email().getAttribute("aria-pressed") });
      };
      requestAnimationFrame(tick);
    }));
    const dist = Math.abs(rec.to - rec.from), mid = rec.out.filter(([, x]) => Math.abs(x - rec.from) > 1 && Math.abs(x - rec.to) > 1);
    const settled = rec.out.findLast(([, x]) => Math.abs(x - rec.to) > 1)?.[0] ?? 0;
    const mono = rec.out.every(([, x], i) => i === 0 || (rec.to > rec.from ? x >= rec.out[i - 1][1] - .01 : x <= rec.out[i - 1][1] + .01));
    if (motion === "reduce") check(`M18 ${theme} reduced motion: the toggle thumb is on the new button at the next frame (moved ${dist.toFixed(0)} px)`, dist > 20 && rec.on === "true" && !mid.length && Math.abs(rec.out[0][1] - rec.to) <= 1, `first sample ${rec.out[0][1].toFixed(1)}, target ${rec.to.toFixed(1)}`);
    else {
      check(`M19 ${theme} the toggle thumb slides (${mid.length} frames between, moved ${dist.toFixed(0)} px), one way, and ends on the new button`, dist > 20 && mid.length >= 3 && mono && Math.abs(rec.out.at(-1)[1] - rec.to) <= .6, `from ${rec.from.toFixed(1)} to ${rec.to.toFixed(1)}`);
      check(`M20 ${theme} power4.out over .42 s: within 1 px by ${settled.toFixed(0)} ms (expected 150-450), no sample jumps more than 60 % of the way at once`, settled >= 150 && settled <= 450 && Math.abs(rec.out[0][1] - rec.from) <= .6 * dist + 1, `first frame at ${rec.out[0][0].toFixed(0)} ms: ${(Math.abs(rec.out[0][1] - rec.from) / dist * 100).toFixed(0)} %`);
    }
    await o.ctx.close();
  }
}

// ---- K keyboard, ARIA, phone row ----
async function keyboardChecks(browser) {
  const { ctx, page, problems } = await open(browser, { motion: "reduce" });
  const state = () => page.evaluate(() => ({ sel: document.querySelector('.tab[aria-selected="true"]').id, focus: document.activeElement?.id, tabs: [...document.querySelectorAll(".tab")].map((t) => t.tabIndex), panel: document.querySelector('[role="tabpanel"]:not([hidden])').id }));
  await page.focus("#tab-message");
  const walk = [["ArrowRight", "link"], ["ArrowRight", "payment"], ["ArrowLeft", "link"], ["End", "app"], ["ArrowRight", "message"], ["ArrowLeft", "app"], ["Home", "message"]];
  for (const [key, k] of walk) {
    await page.keyboard.press(key);
    const s = await state();
    check(`K1 ${key} -> ${k}: selected, focused, the only tab in the Tab order, its panel shown`, s.sel === `tab-${k}` && s.focus === `tab-${k}` && s.tabs.filter((x) => x === 0).length === 1 && s.panel === `panel-${k}`, JSON.stringify(s));
    check(`K1 samples follow the keyboard selection of ${k}`, await sampleRowMatches(page, k));
  }
  check("K2 no console problem", !problems.length, problems.join("; "));
  await ctx.close();
  for (const w of [360, 390, 430]) {
    const p = await open(browser, { w, h: 800, motion: "reduce" });
    for (const k of ["message", "link", "payment", "app"]) {
      await p.page.click(`#tab-${k}`);
      await p.page.waitForTimeout(120);
      const m = await p.page.evaluate((k) => {
        const list = document.querySelector(".tabs");
        const row = list.getBoundingClientRect(), active = document.getElementById(`tab-${k}`);
        const on = active.getBoundingClientRect(), thumb = document.querySelector(".tabthumb").getBoundingClientRect();
        const tabs = [...list.querySelectorAll(".tab")].map((tab) => tab.getBoundingClientRect());
        return {
          over: document.documentElement.scrollWidth - innerWidth,
          allFit: tabs.length === 4 && tabs.every((tab) => tab.left >= row.left - 1 && tab.right <= row.right + 1 && tab.height >= 44),
          rows: new Set(tabs.map((tab) => tab.top)).size,
          font: parseFloat(getComputedStyle(active).fontSize),
          pillOn: Math.abs(thumb.left - on.left) < 1 && Math.abs(thumb.top - on.top) < 1,
        };
      }, k);
      check(`K3 ${w} px ${k}: two rows, all four tabs fit, no sideways scroll, 14 px text, pill follows selected tab`, m.over <= 0 && m.allFit && m.rows === 2 && m.font === 14 && m.pillOn, JSON.stringify(m));
      await sampleLayout(p.page, w, k);
    }
    await p.ctx.close();
  }
  // TODO(no equivalent, K5 feed): 41e9ed5 removed the footer feed. Keep its
  // optional overlap probe alongside the still-present sources button.
  for (const [w, h] of [[1280, 720], [1280, 800], [1366, 768], [1440, 900], [1024, 768], [1920, 1080], [390, 844]]) {
    const p = await open(browser, { w, h, motion: "reduce" });
    const steps = [["message", null], ["message", 'Email'], ["link", null], ["payment", null], ["payment", "QR code"], ["app", null], ["app", "App file"]];
    const hits = [], sizes = [];
    for (const [k, mode] of steps) {
      await p.page.click(`#tab-${k}`);
      if (mode) await p.page.getByRole("button", { name: mode, exact: true }).click();
      await nextFrame(p.page); await nextFrame(p.page);
      const r = await p.page.evaluate(() => {
        const box = (e) => e?.getBoundingClientRect(), hit = (a, b) => a && b && a.width && b.width && Math.min(a.right, b.right) - Math.max(a.left, b.left) > 0 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 0;
        const page = [...document.querySelectorAll(".hero h1, .hero .sub, .tab, .box.entry, .ex span, .ex button")].map(box), bits = [box(document.querySelector(".srcbtn")), box(document.querySelector(".feed"))];
        return { over: page.some((a) => bits.some((b) => hit(a, b))), scroll: document.documentElement.scrollHeight - innerHeight };
      });
      if (r.over) hits.push(`${k}${mode ? ` ${mode}` : ""}`);
      sizes.push(r.scroll);
    }
    check(`K5 ${w}x${h}: the footer covers nothing on any tab`, !hits.length, hits.join(", "));
    if (w > 640 && h >= 800) check(`K6 ${w}x${h}: the SMS tab fits one screen`, sizes[0] <= 0, `${sizes[0]} px to scroll`);
    await p.ctx.close();
  }
  // a toggle's thumb stays on its button once the fonts are in, also on a phone, where the row keeps its width
  for (const w of [390, 1440]) {
    const p = await open(browser, { w, h: 844 });
    await p.page.waitForTimeout(400);
    const off = await p.page.evaluate(() => [...document.querySelectorAll(".seg")].map((s) => { const b = s.querySelector('[aria-pressed="true"]').getBoundingClientRect(), t = s.querySelector(".segthumb").getBoundingClientRect(); return Math.max(Math.abs(b.left - t.left), Math.abs(b.width - t.width)); }));
    check(`K7 ${w} px: the toggle thumbs sit on their buttons`, off.every((x) => x < .6), off.map((x) => x.toFixed(2)).join(", "));
    await p.ctx.close();
  }
  const d = await open(browser, { motion: "reduce" });
  const all = await d.page.evaluate(() => { const row = document.querySelector(".tabs").getBoundingClientRect(); return [...document.querySelectorAll(".tab")].every((t) => { const r = t.getBoundingClientRect(); return r.left >= row.left && r.right <= row.right; }); });
  check("K4 desktop: all four tabs fit in one row", all);
  for (const tab of sampleTabs) {
    await d.page.click(`#tab-${tab}`);
    await sampleLayout(d.page, 1440, tab);
  }
  await d.ctx.close();
}

async function sampleLayout(page, width, tab) {
  const layout = await page.evaluate(() => {
    const row = document.querySelector(".ex");
    const chips = [...row.querySelectorAll("button")].map((el) => el.getBoundingClientRect());
    const elements = [...row.children].map((el) => el.getBoundingClientRect());
    const gap = parseFloat(getComputedStyle(row).columnGap);
    return {
      rows: new Set(elements.map((r) => Math.round(r.top + r.height / 2))).size,
      chipRows: new Set(chips.map((r) => Math.round(r.top))).size,
      allInside: chips.every((r) => r.left >= 0 && r.right <= innerWidth),
      over: document.documentElement.scrollWidth - innerWidth,
      minHeight: Math.min(...chips.map((r) => r.height)),
      needsWrap: elements.reduce((sum, r) => sum + r.width, 2 + gap * (elements.length - 1)) > row.clientWidth + 2,
    };
  });
  check(`K8 ${width} px ${tab}: exact audited chips in order, wrapping without overflow and keeping target height`,
    await sampleRowMatches(page, tab) && layout.allInside && layout.over === 0 &&
    layout.minHeight >= (width < 640 ? 40 : 32) &&
    (width >= 640 ? layout.rows === 1 : layout.needsWrap ? layout.rows > 1 && (tab !== "message" || layout.chipRows > 1) : layout.rows === 1),
    JSON.stringify(layout));
}

// ---- H the lift ----
// every CSS transition on the page has ended (a fixed wait is too short when headless frames are slow: the software-drawn globe takes most of them)
const settle = (page) => page.evaluate(async () => {
  await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
  for (let i = 0; i < 4; i++) {
    const running = document.getAnimations().filter((x) => x instanceof CSSTransition);
    if (!running.length) break;
    await Promise.allSettled(running.map((x) => x.finished));
    await new Promise((r) => requestAnimationFrame(r));
  }
});
const metrics = (page, sel, nth = 0) => page.evaluate(({ sel, nth }) => {
  const el = document.querySelectorAll(sel)[nth], r = el.getBoundingClientRect(), cs = getComputedStyle(el);
  return { top: r.top, shadow: cs.boxShadow };
}, { sel, nth });
// the home clickables, one per kind; each is [name, selector, nth, its pill or thumb behind it or null]
const HOME_LIFT = [
  ["tab (not selected)", '.tab[aria-selected="false"]', 0, null],
  ["tab (selected)", '.tab[aria-selected="true"]', 0, ".tabthumb"],
  ["toggle (not selected)", '.segbtn[aria-pressed="false"]', 0, null],
  ["toggle (selected)", '.segbtn[aria-pressed="true"]', 0, ".segthumb"],
  ["sample chip", ".ex button", 0, null],
  ["Check", "button.go", 0, null],
  ["the footer's not-live button", ".srcbtn", 0, null],
];
async function liftOne(page, tag, [name, sel, nth, behind], motion) {
  await page.mouse.move(2, 2); await page.evaluate(() => document.activeElement?.blur?.()); await settle(page);
  const a = await metrics(page, sel, nth), pill = behind ? await metrics(page, behind) : null;
  const box = await page.evaluate(({ sel, nth }) => { const r = document.querySelectorAll(sel)[nth].getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; }, { sel, nth });
  await page.mouse.move(box[0], box[1]); await settle(page);
  const b = await metrics(page, sel, nth), pillB = behind ? await metrics(page, behind) : null;
  const rise = a.top - b.top, want = motion === "reduce" ? 0 : 2;
  const shadowChange = behind ? pill.shadow !== pillB.shadow : a.shadow !== b.shadow;
  check(`H1 ${tag} hover ${name}: rises ${want} px`, Math.abs(rise - want) < .06, `${rise.toFixed(2)} px`);
  check(`H2 ${tag} hover ${name}: ${want ? "a deeper shadow" : "same shadow"}`, want ? shadowChange : !shadowChange);
  if (behind) {
    const pr = pill.top - pillB.top;
    check(`H3 ${tag} hover ${name}: its pill rises with it`, Math.abs(pr - want) < .06, `${pr.toFixed(2)} px`);
  }
  if (motion !== "reduce") {   // pressed: back at the rest position, the transition a fast one. Released elsewhere, so nothing is clicked.
    await page.mouse.down();
    const took = await page.evaluate(({ sel, nth }) => { const t = document.querySelectorAll(sel)[nth].getAnimations().find((x) => x instanceof CSSTransition && x.transitionProperty === "translate"); return t ? t.effect.getTiming().duration : null; }, { sel, nth });
    await settle(page);
    const c = await metrics(page, sel, nth);
    check(`H4 ${tag} pressed ${name}: settles in 60 ms`, Math.abs(c.top - a.top) < .06 && (took === null || took === 60), `${(a.top - c.top).toFixed(2)} px up, transition ${took} ms`);
    if (behind) { const pc = await metrics(page, behind); check(`H4 ${tag} pressed ${name}: its pill settles`, Math.abs(pc.top - pill.top) < .06, `${(pill.top - pc.top).toFixed(2)} px up`); }
    await page.mouse.move(2, 2);
    await page.mouse.up();
  }
  // keyboard focus: the same rise
  await page.mouse.move(2, 2); await settle(page);
  await page.keyboard.press("Shift");   // the last input is the keyboard, so a focus shows as :focus-visible
  const fv = await page.evaluate(({ sel, nth }) => { const el = document.querySelectorAll(sel)[nth]; el.focus(); return el.matches(":focus-visible"); }, { sel, nth });
  await settle(page);
  const f = await metrics(page, sel, nth), pillF = behind ? await metrics(page, behind) : null;
  check(`H5 ${tag} focus-visible ${name}: rises ${want} px`, fv && Math.abs(a.top - f.top - want) < .06, `${(a.top - f.top).toFixed(2)} px, :focus-visible ${fv}`);
  if (behind) check(`H6 ${tag} focus-visible ${name}: its pill rises with it`, Math.abs(pill.top - pillF.top - want) < .06, `${(pill.top - pillF.top).toFixed(2)} px`);
}
async function liftChecks(browser) {
  for (const theme of THEMES) for (const motion of ["no-preference", "reduce"]) {
    const { ctx, page, problems } = await open(browser, { theme, motion });
    const tag = `${theme}${motion === "reduce" ? " reduced" : ""}`;
    await page.fill("#msg", "Dear Customer, your account will be blocked today");   // Check is enabled
    // The unlayered landing glass keeps fixed shadows on tabs, thumbs, chips,
    // Check and the screenshot drop area. Keep H2 checking the original lift.
    for (const item of HOME_LIFT) await liftOne(page, tag, item, motion);
    await page.click('.segbtn:has-text("Screenshot")'); await page.mouse.move(2, 2);
    await liftOne(page, tag, ["screenshot drop area", ".dropbtn", 0, null], motion);
    await page.click('.segbtn:has-text("Paste text")');
    // a disabled Check does not rise
    await page.click("#tab-payment"); await settle(page);
    const a = await metrics(page, "button.go"), box = await page.locator("button.go").boundingBox();
    await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2); await settle(page);
    check(`H7 ${tag} a disabled Check does not rise`, Math.abs(a.top - (await metrics(page, "button.go")).top) < .06);
    check(`H8 ${tag} no console problem`, !problems.length, problems.join("; "));
    await ctx.close();
  }
}

// ---- R the result page ----
// TODO(no equivalent, R3): v3 removed the per-tab bento layout and its approved
// minimum heights (measured 2026-11-14). The input card split into input and
// reasons tiles, and the separate details card became part of the input dialog.
// R3 uses the same warning fixture for every label at 1440×900. The input
// and advice tiles stretch to the help tile's row (result.css).
// Help needs at least 2 × 25.92px padding (1.8vw), 2px border, three 10px
// gaps, a 16.8px label, a 67.2px number, one 23.25px body line from styles.css,
// and one 40px action row (the 40 px tap floor, 2026-12-10; was 39.5px). That totals 231.09px before any wrapping.
// The 220px reasons-tile minimum belongs to a different row, and the
// preview line clamps cap content without guaranteeing a line count.
const HEIGHTS = {
  [VERDICT]: 224.29,
  [INPUT_TILE]: 231.09,
  [ADVICE_TILE]: 231.09,
};
const resultColumns = (page) => page.evaluate(({ input, advice }) => {
  const left = document.querySelector(input).getBoundingClientRect();
  const right = document.querySelector(advice).getBoundingClientRect();
  return { left: left.width, right: right.width, gap: right.left - left.right };
}, { input: INPUT_TILE, advice: ADVICE_TILE });
async function toResult(page, f, how = "sms") {
  if (how === "link") { await page.click("#tab-link"); await page.fill("#url", f.text); }
  else if (how === "email") { await page.click('.segbtn:has-text("Email")'); await page.fill("#em-text", `Subject: Action required\n\n${f.text}`); }   // D37: one email box
  else await page.fill("#msg", f.text);
  await page.click("button.go");
  await page.waitForSelector(RESULT_HEADING);
  // the reduced-motion rule in styles.css makes every change a 0.01 ms transition, max-width included: two frames before anything is measured (as e2e/theme.mjs)
  await nextFrame(page); await nextFrame(page);
}
// D53 (owner-approved design exception, 2026-12-10): the approved v3 design (docs/design/result-v3/final) sets these labels under 14 px.
// Only they may go down to 12 px; every other text on the result page keeps the 14 px floor.
const V3_LABELS = [
  ".rv-label",                 // the mono uppercase labels: "What looks wrong", the tile labels, "Risk score", the privacy line in a dialog
  ".rv-caption > span",        // the sign count beside "What looks wrong"
  ".rv-tile > small",          // the input tile's privacy line ("Checked on this device · nothing was stored")
  ".rv-gauge small > span",    // the gauge note ("Out of 100 · counts signs"), long and short forms
  ".rv-severity",              // a reason's severity word
  ".rv-severity > b",          // a reason's number in its circle
  ".rv-quote",                 // 13 px: "Found: “…”" under a reason
  ".rv-message sup",           // 12 px: the reason numbers on the marked words
].join(", ");
const small = (labels) => {   // every visible text on the page under its floor: 12 px for the V3_LABELS, 14 px for everything else
  const out = [], walker = document.createTreeWalker(document.querySelector(".result.rv"), NodeFilter.SHOW_TEXT);
  for (let n; (n = walker.nextNode()); ) {
    const el = n.parentElement, t = n.textContent.trim();
    if (!t || el.closest("[hidden]") || el.closest(".sr-only")) continue;
    const cs = getComputedStyle(el), r = document.createRange(); r.selectNodeContents(n);
    if (cs.visibility === "hidden" || cs.display === "none" || !r.getClientRects().length) continue;
    const floor = el.matches(labels) ? 12 : 14;
    if (parseFloat(cs.fontSize) < floor) out.push(`${parseFloat(cs.fontSize)}px (floor ${floor}) <${el.tagName.toLowerCase()}.${el.className}> ${t.slice(0, 30)}`);
  }
  return [...new Set(out)];
};
const clipped = () => [...document.querySelectorAll(".rv-content .rv-tile-shell > .rv-tile")].flatMap((b) => {
  const out = [], box = b.getBoundingClientRect();
  if (b.scrollHeight > b.clientHeight + 1) out.push(`${b.className}: height ${b.scrollHeight} > ${b.clientHeight}`);
  for (const el of b.querySelectorAll("*")) {   // text or a control past the panel's edge (the light layers are clipped on purpose)
    if (el.closest(".light, .rimspot") || !el.getClientRects().length) continue;
    const r = el.getBoundingClientRect();
    if (r.left < box.left - 1 || r.right > box.right + 1) out.push(`${el.tagName.toLowerCase()}.${el.className} "${el.textContent.slice(0, 24)}" sticks out: ${Math.round(r.left)}..${Math.round(r.right)} vs ${Math.round(box.left)}..${Math.round(box.right)}`);
  }
  return out;
});
const RESULT_LIFT = [
  ["Check something else", ".ghost.back", 0, null],
  // result.css keeps the result tabs flat at rest and gives them the lift shadow on hover (wide screens with a pointer, motion allowed).
  ["result tab (not selected)", '.rtab[aria-pressed="false"]', 0, null],
  ["result tab (selected)", '.rtab[aria-pressed="true"]', 0, null],
  // The help tile's links (result.css gives them the lift on hover and focus-visible; measured with the tile held still, see resultChecks).
  ["Call now", '.rv-help > .rv-actions > a[href="tel:1930"]', 0, null],
  ["Report online", '.rv-help > .rv-actions > a[href="https://cybercrime.gov.in"]', 0, null],
];
async function shortenerChecks(browser, theme) {
  const short = "https://bit.ly/fixture-auto";
  const destination = "https://sbi-verification-fixture.top/kyc";
  const source = FIXTURES.find((f) => f.label === "shortener-keywords").report;
  for (const how of ["sms", "email", "link"]) {
    const { ctx, page, problems } = await open(browser, { theme, motion: "reduce" });
    const input = { sms: "message", email: "email", link: "link" }[how];
    const offline = structuredClone({ ...source, input, level: "cant_judge", pending: [] });
    const [child] = offline.children;
    Object.assign(child.link, { url: short, expandable: true, destination: null });
    child.level = "cant_judge";
    const expanded = structuredClone(offline);
    const failed = structuredClone(offline);
    expanded.level = "likely_scam";
    expanded.children[0].level = "likely_scam";
    Object.assign(expanded.children[0].link, { destination, expandable: false });
    Object.assign(expanded.children[0].link.facts.find((f) => f.key === "destination"), { status: "ok", value: destination });
    Object.assign(failed.children[0].link, { expandable: false });
    Object.assign(failed.children[0].link.facts.find((f) => f.key === "destination"), { status: "failed", value: "Couldn't reveal (timed out)" });
    let release;
    const gate = new Promise((resolve) => { release = resolve; });
    const sent = [], outside = [];
    page.on("request", (r) => { if (new globalThis.URL(r.url()).hostname === new globalThis.URL(destination).hostname) outside.push(r.url()); });
    await page.route("**/api/check", async (route) => {
      const body = route.request().postDataJSON();
      sent.push(body);
      if (!body.live) return route.fulfill({ json: offline });
      await gate;
      return route.fulfill({ json: how === "link" && sent.length === 2 ? failed : expanded });
    });
    await toResult(page, { text: short }, how);
    const dialog = await openResultTile(page, { sms: "Your message", email: "Your email", link: "The link you checked" }[how]);
    const retry = dialog.getByRole("button", { name: "Where does this short link go?", exact: true });
    const verdict = page.locator(".result .rv-pill");
    const liveRequest = { ...sent[0], live: true, expand: [short] };
    const automaticRequest = how === "link" ? { ...liveRequest, review_lookup: true } : liveRequest;
    check(`R13 ${theme} ${how}: offline verdict first, no retry before failure`,
      (await verdict.textContent()) === "Can't judge" && await retry.count() === 0 && !("live" in sent[0]) && !("expand" in sent[0]));
    release();
    if (how === "link") {
      await retry.waitFor();
      check(`R14 ${theme}: expansion failure retains Can't judge and offers retry`,
        (await verdict.textContent()) === "Can't judge" && await dialog.getByText("Couldn't reveal (timed out)", { exact: true }).isVisible());
      await retry.click();
    }
    await verdict.filter({ hasText: "Likely scam" }).waitFor();
    await dialog.locator(".g-link details.facts").evaluate((el) => { el.open = true; });
    check(`R15 ${theme} ${how}: automatic expansion sends exact body and reveals destination without opening it`,
      sent.length === (how === "link" ? 3 : 2) &&
      JSON.stringify(sent[1]) === JSON.stringify(automaticRequest) &&
      sent.slice(2).every((body) => JSON.stringify(body) === JSON.stringify(liveRequest)) &&
      await dialog.getByText(destination, { exact: true }).isVisible() && await retry.count() === 0 &&
      outside.length === 0 && problems.length === 0, [...outside, ...problems].join("; "));
    await ctx.close();
  }
}

async function emailMetadataChecks(browser, theme, source) {
  const { ctx, page, problems } = await open(browser, { theme, w: 390, h: 844, motion: "reduce" });
  try {
    const title = "An attachment has the .html extension. This type can carry a fake login page or malware.";
    const fact = { key: "email_risky_attachment", label: "Attachment type", value: title,
      effect: "caution", status: "ok", why: null, source: null, sent: null };
    const sent = [];
    await page.route("**/api/check", async (route) => {
      const payload = route.request().postDataJSON();
      sent.push(payload);
      const report = structuredClone(source);
      Object.assign(report, { input: "email", level: "suspicious", lowered: null, reasons: [title],
        details: { kind: "email", title: "Sender details", facts: [fact],
          note: "Pasted sender checks are unverified. A pass does not prove who sent the email." } });
      if (payload.live) {
        report.pending = [];
        for (const child of report.children) child.pending = [];
      }
      await route.fulfill({ json: report });
    });
    await page.getByRole("button", { name: "Email", exact: true }).click();
    await page.fill("#em-text", "Subject: Hello\n\nInformation is available at https://example.org/notice.");   // D37: one email box
    await page.locator("details.more summary").click();
    await page.fill("#em-from", "local@example.org");
    await page.fill("#em-name", "Synthetic name");
    await page.fill("#em-reply", "local@example.net");
    await page.fill("#em-att", "Refund_Claim.html, Notice.pdf");
    await page.fill("#em-head", "é".repeat(32769));
    const button = page.getByRole("button", { name: "Check email", exact: true });
    await page.locator("#em-text").press("Control+Enter");
    await nextFrame(page);
    check(`R16 ${theme} Email over-limit metadata blocks click and keyboard submission`,
      await button.isDisabled() && await page.getByText("Pasted headers must be at most 64 KiB (65,536 UTF-8 bytes).", { exact: true }).isVisible()
      && sent.length === 0);

    const raw = "From: header@example.org";
    await page.fill("#em-head", raw);
    const live = page.waitForResponse((response) => response.url().endsWith("/api/check") &&
      response.request().postDataJSON().live === true);
    await button.click();
    await live;
    const dialog = await openResultTile(page, "Your email");
    const expected = { kind: "email", subject: "Hello", body: "Information is available at https://example.org/notice.",
      from_address: "local@example.org", display_name: "Synthetic name", reply_to: "local@example.net",
      attachment_names: ["Refund_Claim.html", "Notice.pdf"], headers: raw };
    check(`R17 ${theme} Email sends metadata on both requests and shows masked sender details`,
      sent.length === 2 && Object.entries(expected).every(([key, value]) =>
        sent.every((payload) => JSON.stringify(payload[key]) === JSON.stringify(value))) &&
      !("live" in sent[0]) && sent[1].live === true && !("expand" in sent[1]) &&
      await dialog.getByText("Pasted sender checks are unverified. A pass does not prove who sent the email.", { exact: true }).isVisible() &&
      !(await page.locator(".result").innerText()).includes("local@example.org") && problems.length === 0,
      problems.join("; "));
  } finally {
    await ctx.close();
  }
}

async function resultChecks(browser) {
  const jio = FIXTURES.find((x) => x.label === "jio-no-sender"), kyc = FIXTURES.find((x) => x.label === "kyc-promotional"), invest = FIXTURES.find((x) => x.label === "invest-vip-group-tips");
  for (const theme of THEMES) {
    const { ctx, page, problems } = await open(browser, { theme, report: jio.report, motion: "reduce" });
    await page.evaluate(() => { window.__anim = []; document.addEventListener("animationstart", (e) => window.__anim.push(e.animationName), true); });
    await page.fill("#msg", jio.text);
    await page.waitForTimeout(400);
    await page.evaluate(() => { window.__anim.length = 0; });   // what started on the home screen (its detection chips) is not the result page's
    await toResult(page, jio);
    check(`R ${theme} no language switch on the result page`, (await page.locator(".helplangbtn").count()) === 0);
    await page.waitForTimeout(150);
    const top = await page.evaluate((input) => ({
      back: document.querySelector(".rtop .ghost.back").textContent.trim(),
      tabs: [...document.querySelectorAll(".rtop .rtab")].map((b) => [b.textContent.trim(), b.getAttribute("aria-pressed")]),
      meta: document.querySelector(`${input} > small`).textContent,
    }), INPUT_TILE);
    check(`R1 ${theme} the top bar has Check something else and four tabs with SMS / Email pressed, and the input tile has the privacy line`, top.back === "← Check something else" && JSON.stringify(top.tabs) === JSON.stringify([["SMS / Email", "true"], ["Link", "false"], ["Payment / UPI", "false"], ["App / APK", "false"]]) && top.meta === "Checked on this device · nothing was stored", JSON.stringify(top.tabs));
    const checkColumns = async (resultPage, w) => {
      const top = await resultColumns(resultPage);
      // The warning row has 2fr, 1fr and .85fr tracks with two 16px gaps.
      // Available track space is the viewport minus both gutters and both gaps.
      const [left, right] = { 1440: [681.56, 340.78], 1280: [603.76, 301.88] }[w];
      check(`R2 ${theme} ${w} px: input and advice columns ${left} and ${right} px, 16 apart`, Math.abs(top.left - left) < 1 && Math.abs(top.right - right) < 1 && Math.abs(top.gap - 16) < 1, `${top.left} | ${top.gap} | ${top.right}`);
    };
    await checkColumns(page, 1440);
    const minCard = async (k, selector, minimum) => {
      const card = page.locator(selector);
      const exists = await card.count() === 1;
      const box = exists && await card.isVisible() ? await card.boundingBox() : null;
      check(`R3 ${theme} ${k} ${selector}: visible and at least ${minimum} px`,
        box !== null && box.height + 0.5 >= minimum, `${box?.height ?? "missing or hidden"} / ${minimum}`);
    };
    for (const k of ["message", "link", "payment", "app"]) {
      // Keep the same fixture and each of the old per-tab expectations visible in the run.
      for (const [selector, minimum] of Object.entries(HEIGHTS)) await minCard(k, selector, minimum);
    }
    check(`R4 ${theme} nothing clipped in any panel`, !(await page.evaluate(clipped)).length, (await page.evaluate(clipped)).join("; "));
    check(`R5 ${theme} no CSS zoom on the page`, await page.evaluate(() => [...document.querySelectorAll(".result, .result *")].every((e) => getComputedStyle(e).zoom === "1")));
    const anim = await page.evaluate(() => window.__anim);
    check(`R6 ${theme} no entrance animation`, !anim.some((a) => ["rise", "knobin", "pop", "rvUp", "heroIn"].includes(a)) && !(await page.evaluate(() => document.getAnimations().some((a) => a instanceof CSSTransition && a.effect.getTiming().duration > 1))), `started: ${[...new Set(anim)].join(", ") || "none"}`);
    // a click on a result tab goes home on that tab
    await page.click('.rtab:has-text("Link")');
    await page.waitForSelector("#url");
    check(`R7 ${theme} a result tab goes back to home on that tab`, (await finalIs(page, "link")) && !(await page.locator(".result").count()), await page.evaluate(() => document.querySelector(".hero h1").textContent));
    await page.click("#tab-message");
    check(`R8 ${theme} what was typed is still there`, (await page.inputValue("#msg")) === jio.text);
    check(`R9 ${theme} no console problem`, !problems.length, problems.join("; "));
    await ctx.close();
    for (const [w, h] of [[1440, 900], [1280, 800], [390, 844], [360, 640]]) for (const f of [jio, kyc, invest]) {
      const o = await open(browser, { theme, report: f.report, motion: "reduce", w, h });
      await toResult(o.page, f);
      if (w === 1280 && f === jio) await checkColumns(o.page, w);
      await o.page.locator(`${INPUT_TILE} .g-link details.facts`).evaluateAll((sheets) => { sheets.forEach((sheet) => { sheet.open = true; }); });
      // D53 (owner-approved design exception, 2026-12-10): the approved v3 design sets its mono labels at 12 px, quotes at 13 px and reason
      // superscripts at 12 px (547f8c5 raised the labels to 14 px on wide pointer screens only). Was: no text under 14 px at all. Now: the
      // V3_LABELS selectors may go down to 12 px; every other text still needs 14 px.
      const tiny = await o.page.evaluate(small, V3_LABELS), cut = await o.page.evaluate(clipped), over = await o.page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      check(`R10 ${theme} ${w} px ${f.label}: no text under 14 px (12 px for the D53 v3 labels), nothing clipped, no sideways scroll`, !tiny.length && !cut.length && over <= 0, [...tiny, ...cut, over > 0 ? `over ${over}` : ""].join("; "));
      await o.ctx.close();
    }
    // the Link and Email tabs: what is sent, and how the result names it
    for (const [how, title, noun] of [["link", "The link you checked", "link"], ["email", "Your email", "email"]]) {
      const rep = how === "link" ? FIXTURES.find((x) => x.report.input === "link" && ["likely_scam", "suspicious"].includes(x.report.level)).report : { ...jio.report, input: "email" };   // Each stub reports the input kind submitted by this scenario.
      const o = await open(browser, { theme, report: rep, motion: "reduce" });
      const sent = [];
      await o.page.route(/\/api\/(?:analyse|check)$/, (r) => { const b = JSON.parse(r.request().postData()); sent.push({ kind: b.kind, url: r.request().url().split("/api/")[1], text: b.text ?? `${b.subject}\n\n${b.body}` }); r.fulfill({ json: rep }); });
      await toResult(o.page, { text: "https://sbi-kyc-update.top/login" }, how);
      const lab = await o.page.locator(`${INPUT_TILE} > h2.rv-label`).textContent();
      const pressed = await o.page.locator('.rtab[aria-pressed="true"]').textContent();
      check(`R11 ${theme} ${how}: the right request went to /api/check (W2), the page names it`, sent[0]?.url === "check" && sent[0].kind === (how === "email" ? "email" : "auto") && sent[0].text === (how === "email" ? "Action required\n\nhttps://sbi-kyc-update.top/login" : "https://sbi-kyc-update.top/login") && lab.startsWith(title) && pressed === (how === "link" ? "Link" : "SMS / Email"), `${JSON.stringify(sent[0])}; input title "${lab}"`);
      check(`R12 ${theme} ${how}: the line under the verdict says ${noun}`, (await o.page.locator(RESULT_HEADING).textContent()).includes(noun));
      await o.ctx.close();
    }
    await shortenerChecks(browser, theme);
    await emailMetadataChecks(browser, theme, jio.report);
    // the lift on the result page's clickables
    for (const motion of ["no-preference", "reduce"]) {
      const o = await open(browser, { theme, report: jio.report, motion });
      await toResult(o.page, jio);
      await o.page.waitForFunction(() => !!document.querySelector(".rv-help"));
      // Migrated 2026-12-10 (v3): the tiles rise in (rvUp, .9 s after a per-tile delay) and the help links were measured mid-rise, as L6 was
      // before a810ec0: wait for every finite animation of the result to end first.
      await o.page.evaluate(() => Promise.all(document.querySelector(".rv").getAnimations({ subtree: true })
        .filter((a) => a.effect.getTiming().iterations !== Infinity).map((a) => a.finished.catch(() => {}))));
      await o.page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight)); await settle(o.page);
      // v3: the help links sit inside a result tile that itself lifts 6 px, scales and tilts while the pointer is over it (data-tilt-hover,
      // lib/pointerLight.ts, JS-smoothed). The old links sat in a still panel. The tile is held still while its links are measured, so H1-H5
      // measure each link's own lift with the same numbers; the style is removed before the other result clickables.
      const still = await o.page.addStyleTag({ content: ".rv-help.rv-tile { transform: none !important; rotate: none !important; transition: none !important; }" });
      for (const item of RESULT_LIFT.slice(3)) await liftOne(o.page, `${theme}${motion === "reduce" ? " reduced" : ""}`, item, motion);
      await still.evaluate((el) => el.remove());
      await o.page.evaluate(() => window.scrollTo(0, 0)); await settle(o.page);
      for (const item of RESULT_LIFT.slice(0, 3)) await liftOne(o.page, `${theme}${motion === "reduce" ? " reduced" : ""}`, item, motion);
      await o.ctx.close();
    }
  }
}

// ---- score and background scan ----
async function scanChecks(browser) {
  for (const theme of THEMES) {
    const { ctx, page } = await open(browser, { theme, wait: false });
    try {
      const fixture = FIXTURES.find((f) => f.label === "demo-d02");
      let report = fixture.report;
      await page.route("**/api/check", (route) => route.fulfill({ json: report }));
      const expectScan = async (name, shown) => {
        const state = await page.evaluate(() => {
          const shownOnly = (sel) => [...document.querySelectorAll(sel)].filter((el) => !el.closest(".rv-dialog"));
          return {
            meter: shownOnly('[role="meter"]').length,
            // Migrated 2026-12-10 (v3, owner approved): the radar this counted is gone; a scored result shows the score gauge instead, one
            // arc, filled to the report's risk_score (components/RiskMeter.tsx). `arcs` also catches a gauge outside the score tile.
            gauge: shownOnly(".rv-score .rv-arc").length,
            arcs: shownOnly(".rv-arc").length,
            fill: shownOnly(".rv-score .rv-arc path[stroke-dasharray]").map((p) => p.getAttribute("stroke-dasharray").split(/[ ,]+/)[0]),
            active: document.getAnimations().filter((a) => a instanceof CSSAnimation &&
              ["ping", "spin"].includes(a.animationName) && a.playState === "running").map((a) => a.animationName),
          };
        });
        check(`R13 ${theme} ${name}: score ${shown ? "with its gauge" : "hidden, no gauge or ping/spin"}`,
          state.meter === Number(shown) && state.gauge === Number(shown) && state.arcs === Number(shown) &&
          (shown ? state.fill.join() === String(report.risk_score) : !state.fill.length && !state.active.length),
          JSON.stringify(state));
      };

      await toResult(page, fixture);
      await expectScan("scored SMS", true);
      await page.locator(".ghost.back").click();
      for (const label of ["Can't judge SMS", "Promotional", "Payment/UPI"]) {
        report = { ...fixture.report, evidence: [], children: [], pending: [],
          input: label === "Payment/UPI" ? "upi_id" : "message",
          level: label === "Promotional" ? "promotional" : "cant_judge",
          risk_score: label === "Promotional" ? 10 : null };
        if (label === "Payment/UPI") {
          await page.locator("#tab-payment").click();
          await page.locator("#upi").fill("sample@ybl");
          await page.locator("button.go").click();
          await page.locator(RESULT_HEADING).waitFor();
        } else await toResult(page, fixture);
        await expectScan(label, false);
        await page.locator(".ghost.back").click();
        await page.locator(".stage").waitFor();
      }
      await page.route("**/api/qr", (route) => route.fulfill({ json: {
        schema_version: report.schema_version, coverage: "complete", message: "One QR code found.",
        codes: [{ kind: "unsupported", report: { ...report, input: "qr" } }],
      } }));
      await page.getByRole("button", { name: "QR code", exact: true }).click();
      await page.locator("#qr-image").setInputFiles(fileOf());
      await page.getByRole("button", { name: "Check QR code", exact: true }).click();
      await page.locator(".qr-result").getByText("Cannot verify", { exact: true }).waitFor();
      await expectScan("QR Cannot verify", false);
      await page.locator("#tab-app").click();
      await page.locator(".stage").waitFor();
      const apk = APK_FIXTURES.find((f) => f.label === "apk-suspicious");
      await page.route("**/api/check?kind=apk", (route) => route.fulfill({ json: apk.report }));
      await page.getByRole("button", { name: "App file", exact: true }).click();
      await page.locator("#apk-upload").setInputFiles(fileOf("synthetic.apk", "application/octet-stream"));
      await page.locator("button.go").click();
      await page.locator('.rv-apk .apk-level:text-is("Suspicious")').waitFor();
      await expectScan("App/APK", false);
    } finally { await ctx.close(); }
  }
}

// ---- F files ----
const PNG = Buffer.from("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==", "base64");
const fileOf = (name = "s.png", mimeType = "image/png", buffer = PNG) => ({ name, mimeType, buffer });
const OCR_TEXT = "Dear Customer, update now: sbi-kyc-update.top/login and share the OTP";
const PAYMENT_SHOT_ID = "refund.desk@ybl";
const PAYMENT_SHOT_NOTICE = "UPI ID read from your screenshot. Check it before you press Check.";
// drop or paste a real File, dispatched in the page (not an OS drag)
const dropOn = (page, sel, name, type) => page.evaluate(({ sel, name, type }) => {
  const el = document.querySelector(sel), dt = new DataTransfer();
  dt.items.add(new File([new Uint8Array([137, 80, 78, 71])], name, { type }));
  const opt = { bubbles: true, cancelable: true, dataTransfer: dt };
  el.dispatchEvent(new DragEvent("dragenter", opt));
  const over = el.dispatchEvent(new DragEvent("dragover", opt));
  const notPrevented = el.dispatchEvent(new DragEvent("drop", opt));
  return { overPrevented: !over, dropPrevented: !notPrevented };
}, { sel, name, type });
async function fileChecks(browser) {
  for (const theme of THEMES) {
    const { ctx, page, problems } = await open(browser, { theme, motion: "reduce" });
    const posts = { ocr: 0, analyse: 0 };
    let ocrAnswer = { status: 200, json: { text: OCR_TEXT, lines: [OCR_TEXT], dropped: 2 } };
    await page.route("**/api/ocr", (r) => { posts.ocr++; r.fulfill(ocrAnswer); });
    await page.route("**/api/ocr?extract=upi", (r) => { posts.ocr++; r.fulfill(ocrAnswer); });
    const NOT_YET = new Set(["qr"]);   // the API's 501 kinds (W4: the payment kinds are answered)
    const PAYMENT_INPUT = { upi_id: "upi_id", payment_request: "payment_request", payment_proof: "payment_proof" };
    posts.bodies = [];
    await page.route(/\/api\/(?:analyse|check)$/, (r) => {
      posts.analyse++;
      const b = JSON.parse(r.request().postData() || "{}");
      posts.bodies.push(b);
      if (r.request().url().endsWith("/api/check") && NOT_YET.has(b.kind)) return r.fulfill({ status: 501, json: { detail: "This check is not available yet." } });
      if (b.kind === "app" || b.kind === "apk") return r.fulfill({ json: APP_FIXTURES.find((f) => f.label === (b.kind === "app" ? "miss" : "likely")).report });
      if (r.request().url().endsWith("/api/check") && PAYMENT_INPUT[b.kind]) return r.fulfill({ json: { ...FIXTURES[0].report, input: PAYMENT_INPUT[b.kind], module: "transactions" } });   // a stubbed payments answer: the page's wording and the request are what is tested here
      r.fulfill({ json: FIXTURES[0].report });
    });
    // SMS: the Screenshot mode's picker -> the text in the box, Paste text again, the notice, nothing checked by itself
    await page.click('.segbtn:has-text("Screenshot")');
    check(`F1 ${theme} Screenshot mode: a drop area, no text box, Check disabled`, (await page.locator(".dropbtn").count()) === 1 && !(await page.locator("#msg").count()) && await page.locator("button.go").isDisabled());
    await page.setInputFiles('.box.entry input[type="file"]', fileOf());
    await page.waitForSelector("#msg");
    check(`F2 ${theme} the picked screenshot's text goes into the box, the mode back to Paste text`, (await page.inputValue("#msg")) === OCR_TEXT && await page.locator('.segbtn:has-text("Paste text")').getAttribute("aria-pressed") === "true");
    const notice = await page.locator(".shotmsg").textContent();
    check(`F3 ${theme} the notice asks to check the text, and says how many lines were removed; a thumbnail shows`, /especially amounts/.test(notice) && /Removed 2 lines/.test(notice) && (await page.locator(".thumb img").count()) === 1, notice);
    check(`F4 ${theme} nothing was checked by itself: Check is enabled, /api/check not called`, posts.analyse === 0 && !(await page.locator("button.go").isDisabled()) && posts.ocr === 1);
    // typed text is not replaced without asking
    await page.fill("#msg", "my own words");
    await page.setInputFiles('.box.entry input[type="file"]', fileOf());
    await page.waitForSelector('.ghost:has-text("Keep my text")');
    check(`F5 ${theme} a new screenshot asks before replacing typed text; Check waits`, (await page.inputValue("#msg")) === "my own words" && await page.locator("button.go").isDisabled());
    await page.click('.ghost:has-text("Keep my text")');
    check(`F6 ${theme} Keep my text keeps it`, (await page.inputValue("#msg")) === "my own words" && !(await page.locator(".thumb img").count()));
    await page.setInputFiles('.box.entry input[type="file"]', fileOf());
    await page.click('.ghost:has-text("Replace")');
    await page.waitForFunction((t) => document.querySelector("#msg").value === t, OCR_TEXT);
    check(`F7 ${theme} Replace replaces it`, (await page.inputValue("#msg")) === OCR_TEXT);
    // drop and an image-only paste, in Paste text mode
    await page.click('.ghost:has-text("Remove screenshot")');
    await page.fill("#msg", "");
    const drop = await dropOn(page, ".box.entry", "s.png", "image/png");
    await page.waitForFunction((t) => document.querySelector("#msg").value === t, OCR_TEXT);
    check(`F8 ${theme} a screenshot dropped on the box is read, and the browser does not open it`, drop.overPrevented && drop.dropPrevented);
    await page.click('.ghost:has-text("Remove screenshot")');
    await page.fill("#msg", "");
    await page.evaluate(() => {
      const dt = new DataTransfer(); dt.items.add(new File([new Uint8Array([137, 80, 78, 71])], "s.png", { type: "image/png" }));
      document.querySelector("#msg").dispatchEvent(new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: dt }));
    });
    await page.waitForFunction((t) => document.querySelector("#msg").value === t, OCR_TEXT);
    check(`F9 ${theme} an image-only paste is read`, true);
    await page.click('.ghost:has-text("Remove screenshot")');
    // a refused file: no request
    const before = posts.ocr;
    await page.setInputFiles('.box.entry input[type="file"]', fileOf("big.png", "image/png", Buffer.alloc(9 * 1024 * 1024)));
    await page.waitForFunction(() => /too large/.test(document.querySelector(".shotmsg")?.textContent ?? ""));
    await page.setInputFiles('.box.entry input[type="file"]', fileOf("a.pdf", "application/pdf"));
    await page.waitForFunction(() => /PNG, JPG or WEBP/.test(document.querySelector(".shotmsg")?.textContent ?? ""));
    check(`F10 ${theme} a too large or wrong file is refused here, with no request`, posts.ocr === before);
    await page.click('.ghost:has-text("Dismiss")');
    // Email (D37): one box. A first line "Subject: ..." is the subject; without one the text is checked as a message, typed or from a screenshot.
    await page.fill("#msg", "");
    await page.click('.segbtn:has-text("Email")');
    check(`F11a ${theme} an empty email box keeps Check email disabled`, await page.locator("button.go").isDisabled() && (await page.locator("button.go").textContent()) === "Check email");
    await page.fill("#em-text", "typed body");
    // Changed by D37 (was "an email needs its subject when typed": disabled). The owner could not check an email without a subject; now Check is enabled.
    check(`F11 ${theme} an email with no subject line can be checked when typed`, !(await page.locator("button.go").isDisabled()) && (await page.locator("button.go").textContent()) === "Check email");
    await page.fill("#em-text", "Subject: Hello\n\ntyped body");
    check(`F12 ${theme} subject and body: Check is enabled`, !(await page.locator("button.go").isDisabled()));
    await page.fill("#em-text", "Subject: Hello");
    check(`F12b ${theme} a subject line with no body keeps Check disabled`, await page.locator("button.go").isDisabled());
    await page.fill("#em-text", "");
    await page.click('.segbtn:has-text("Screenshot")');
    check(`F13 ${theme} the email's Screenshot mode asks for the sender's full address`, /sender's full address/.test(await page.locator(".box.entry").textContent()));
    await page.setInputFiles('.box.entry input[type="file"]', fileOf());
    await page.waitForSelector("#em-text");
    check(`F14 ${theme} a screenshot's text goes into the email box; Check is enabled with no subject`, (await page.inputValue("#em-text")) === OCR_TEXT && !(await page.locator("button.go").isDisabled()));
    await page.click('.ghost:has-text("Remove screenshot")');
    await page.fill("#em-text", "");
    await page.click('.segbtn:has-text("SMS or chat")');
    // Link: the first link of the text; none: says so and leaves the line alone
    await page.click("#tab-link");
    await page.click('.segbtn:has-text("Screenshot")');
    await page.setInputFiles('.box.entry input[type="file"]', fileOf());
    await page.waitForSelector("#url");
    check(`F15 ${theme} Link: the first link of the screenshot goes into the line`, (await page.inputValue("#url")) === "sbi-kyc-update.top/login");
    await page.click('.ghost:has-text("Remove screenshot")');
    await page.fill("#url", "");
    ocrAnswer = { status: 200, json: { text: "no address in here", lines: ["no address in here"], dropped: 0 } };
    await page.click('.segbtn:has-text("Screenshot")');
    await page.setInputFiles('.box.entry input[type="file"]', fileOf());
    await page.waitForFunction(() => /No link found/.test(document.querySelector(".shotmsg")?.textContent ?? ""));
    check(`F16 ${theme} Link: no link in the screenshot: it says so, the line stays empty`, (await page.locator(".dropbtn").count()) === 1);
    await page.click('.ghost:has-text("Remove screenshot")');
    // Payment inline screenshot input uses the same upload limits and replacement controls.
    await page.click("#tab-payment");
    const sent = { ...posts };
    const picker = page.locator('#panel-payment input[type="file"]');
    const paymentMode = page.getByRole("button", { name: "UPI ID or payment request", exact: true });
    const checkPayment = page.getByRole("button", { name: "Check payment", exact: true });
    const shotStatus = page.locator(".shotmsg");
    const waitNotice = (text) => shotStatus.and(page.getByText(text, { exact: true })).waitFor();
    const ocrText = (text, upi_ids) => { ocrAnswer = { status: 200, json: { text, lines: text.split("\n"), dropped: 0, upi_ids } }; };
    const noCheck = () => posts.analyse === sent.analyse;
    const typedHasPicker = await picker.count() === 1;
    const paymentModes = await page.locator('#panel-payment .seg[aria-label="How do you want to check it?"] button').allTextContents();
    await page.fill("#upi", "");
    const pickerButton = page.getByRole("button", { name: "Read from a screenshot", exact: true });
    await page.locator("#upi").focus();
    await page.keyboard.press("Tab");
    const pickerFocused = await pickerButton.evaluate((el) => el === document.activeElement);
    const pickerTarget = await pickerButton.evaluate((el) => ({ height: el.getBoundingClientRect().height, outline: getComputedStyle(el).outlineStyle }));
    const chooser = page.waitForEvent("filechooser");
    await page.keyboard.press("Enter");
    const chosen = await chooser;
    check(`F17 ${theme} Payment: exactly two modes and an inline keyboard-operated PNG/JPEG/WEBP picker`,
      typedHasPicker && JSON.stringify(paymentModes) === JSON.stringify(["UPI ID or payment request", "QR code"]) && await picker.getAttribute("accept") === "image/png,image/jpeg,image/webp" &&
      pickerFocused && pickerTarget.height >= 44 && pickerTarget.outline !== "none" && posts.ocr === sent.ocr && noCheck());
    check(`F18 ${theme} Payment: Check awaits a usable ID and the picker has no unavailable notice`,
      await pickerButton.isVisible() && await page.locator("#upi").count() === 1 && await checkPayment.isDisabled() && !(await page.locator(".notbuilt").count()));
    ocrText(PAYMENT_SHOT_ID, [PAYMENT_SHOT_ID]);
    await chosen.setFiles(fileOf("demo-upi.png", "image/png", readFileSync(join(HERE, "../src/lib/__fixtures__/payment-screenshot-demo.png"))));
    await waitNotice(PAYMENT_SHOT_NOTICE);
    check(`F18a ${theme} Payment: one ID fills the field with thumbnail and enables Check without submitting`,
      await page.inputValue("#upi") === PAYMENT_SHOT_ID && await paymentMode.getAttribute("aria-pressed") === "true" &&
      await page.locator(".thumb img").count() === 1 && await checkPayment.isEnabled() && posts.ocr === sent.ocr + 1 && noCheck());

    await page.fill("#upi", "typed.desk@ybl");
    ocrText("No payment address shown", []);
    const payDrop2 = await dropOn(page, ".box.entry", "receipt.png", "image/png");
    await waitNotice("No UPI ID found in this screenshot.");
    const retained = await checkPayment.isEnabled() && await paymentMode.getAttribute("aria-pressed") === "true";
    await paymentMode.click();
    check(`F18b ${theme} Payment: an image dropped with no ID leaves existing text alone`,
      payDrop2.overPrevented && payDrop2.dropPrevented && retained && await page.inputValue("#upi") === "typed.desk@ybl" && posts.ocr === sent.ocr + 2 && noCheck());

    ocrText("UPI://pay?pa=choice.desk%40ybl&am=100", ["choice.desk@ybl"]);
    await picker.setInputFiles(fileOf());
    const keep = page.getByRole("button", { name: "Keep my text", exact: true });
    await keep.waitFor();
    check(`F18c ${theme} Payment: OCR asks before replacing an existing value`, await checkPayment.isDisabled() && noCheck());
    await keep.press("Enter");
    check(`F18d ${theme} Payment: Keep my text restores the original field without the thumbnail`,
      await page.inputValue("#upi") === "typed.desk@ybl" && !(await page.locator(".thumb img").count()) && noCheck());
    await picker.setInputFiles(fileOf());
    await page.getByRole("button", { name: "Replace", exact: true }).press("Enter");
    await waitNotice(PAYMENT_SHOT_NOTICE);
    check(`F18e ${theme} Payment: Replace fills only the decoded pa value from a UPI URI`,
      await page.inputValue("#upi") === "choice.desk@ybl" && await checkPayment.isEnabled() && noCheck());

    await page.fill("#upi", "");
    ocrText("refund.desk@ybl\nshop.demo@okaxis\nrefund.desk@YBL", [PAYMENT_SHOT_ID, "shop.demo@okaxis"]);
    await page.locator("#upi").evaluate((el) => {
      const dt = new DataTransfer();
      dt.items.add(new File([new Uint8Array([137, 80, 78, 71])], "multi.png", { type: "image/png" }));
      el.dispatchEvent(new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: dt }));
    });
    const choices = page.getByRole("list", { name: "UPI IDs from the screenshot" }).getByRole("button");
    await choices.first().waitFor();
    check(`F18f ${theme} Payment: image paste lists unique IDs and focuses the first choice`,
      JSON.stringify(await choices.allTextContents()) === JSON.stringify([PAYMENT_SHOT_ID, "shop.demo@okaxis"]) &&
      await choices.first().evaluate((el) => el === document.activeElement) && await checkPayment.isDisabled() && noCheck());
    await page.keyboard.press("Tab");
    const nextChoiceFocused = await choices.nth(1).evaluate((el) => el === document.activeElement);
    await page.keyboard.press("Space");
    await waitNotice(PAYMENT_SHOT_NOTICE);
    check(`F18g ${theme} Payment: Tab and Space select the second ID without submitting`,
      nextChoiceFocused && await page.inputValue("#upi") === "shop.demo@okaxis" && noCheck());

    await page.fill("#upi", PAYMENT_SHOT_ID);
    const beforeRefusal = posts.ocr;
    await picker.setInputFiles(fileOf("big.png", "image/png", Buffer.alloc(8 * 1024 * 1024 + 1)));
    await waitNotice("This image is too large (max 8 MB).");
    await picker.setInputFiles(fileOf("bad.pdf", "application/pdf"));
    await waitNotice("Use a PNG, JPG or WEBP screenshot.");
    check(`F18h ${theme} Payment: oversized and wrong-type screenshots make no OCR or check request`,
      posts.ocr === beforeRefusal && noCheck() && !(await page.locator(".thumb img").count()) && await checkPayment.isEnabled() && await page.inputValue("#upi") === PAYMENT_SHOT_ID);
    await paymentMode.click();
    check(`F19 ${theme} Payment: what was typed stays; the question is optional, nothing chosen first`, (await page.inputValue("#upi")) === "refund.desk@ybl" && !(await page.locator('.seg[aria-label="Did you start this payment?"] [aria-pressed="true"]').count()) && !(await page.locator("button.go").isDisabled()));
    await page.fill("#upi", "");   // the later sample must populate an empty field via OCR
    const beforeQrOcr = posts.ocr;
    await page.getByRole("button", { name: "QR code", exact: true }).click();
    const qrDrop = await dropOn(page, ".box.entry", "qr.png", "image/png");
    await page.locator("#qr-image").evaluate((el) => {
      const dt = new DataTransfer();
      dt.items.add(new File([new Uint8Array([137, 80, 78, 71])], "qr.png", { type: "image/png" }));
      el.dispatchEvent(new ClipboardEvent("paste", { bubbles: true, cancelable: true, clipboardData: dt }));
    });
    check(`F19a ${theme} QR mode never triggers UPI OCR or exposes its inline control`,
      qrDrop.overPrevented && qrDrop.dropPrevented && posts.ocr === beforeQrOcr && await page.locator("#qr-image").count() === 1 && await pickerButton.count() === 0);
    await paymentMode.click();
    // B2b: lookup and questionnaire remain distinct; App file adds the APK picker, never Screenshot.
    const beforeAppInputs = { ocr: posts.ocr, analyse: posts.analyse };
    await page.click("#tab-app");
    const appModes = await page.locator(".app-mode").allTextContents();
    const lookupHasNoPicker = !(await page.locator('#panel-app input[type="file"]').count());
    const lookupHasNoScreenshot = !(await page.locator('#panel-app :text-is("Screenshot")').count());
    await page.getByRole("button", { name: "App file", exact: true }).click();
    // Migrated 2026-12-10: the picker's file filter follows Lv3e-1 (f20f0f5, docs/plans/apk_lv3e1_design.md: "The picker accepts any
    // file (`accept` removed)"; bundles and disguised files are checked by their contents). Was accept=".apk"; A2 checks the same.
    const uploadHasApkPicker = (await page.locator('#panel-app input#apk-upload[type="file"]').count()) === 1
      && (await page.locator('#panel-app input[type="file"]').count()) === 1
      && (await page.locator('#panel-app input#apk-upload').getAttribute("accept")) === null;
    const uploadHasNoScreenshot = !(await page.locator('#panel-app :text-is("Screenshot")').count());
    check(`F20 ${theme} App: exactly lookup and APK upload tabs; no Screenshot`, JSON.stringify(appModes) === JSON.stringify(["Look up an app", "App file"])
      && lookupHasNoPicker && lookupHasNoScreenshot && uploadHasApkPicker && uploadHasNoScreenshot);
    await page.getByRole("button", { name: "Look up an app", exact: true }).click();
    const nameDrop = await dropOn(page, ".box.entry", "synthetic.txt", "text/plain");
    check(`F21 ${theme} lookup: a dropped synthetic file is refused without reading or navigating`, nameDrop.dropPrevented && !(await page.inputValue("#app-name")));
    await openQuestionnaire(page);   // D37: the removed APK chip's answers, test-local, through the lookup-miss route
    await page.selectOption("#app-source", "");
    await page.selectOption("#app-context", "");
    await page.fill("#app-file", "");
    check(`F22 ${theme} questionnaire requires two answers, with no picker`, await page.locator("button.go").isDisabled() && !(await page.locator('#panel-app input[type="file"]').count()));
    await page.selectOption("#app-source", "whatsapp");
    check(`F22b ${theme} source alone is insufficient`, await page.locator("button.go").isDisabled());
    await page.selectOption("#app-context", "kyc");
    check(`F23 ${theme} both answers enable Check without a filename; no automatic request`, await page.locator("button.go").isEnabled() && posts.ocr === beforeAppInputs.ocr && posts.analyse === beforeAppInputs.analyse && (await page.inputValue("#app-file")) === "");
    // a file dropped beside the boxes
    const beside = await dropOn(page, ".hero h1", "s.png", "image/png");
    check(`F24 ${theme} a file dropped beside the box does not open in place of the page`, beside.overPrevented && beside.dropPrevented);
    // Chips fill the selected tab. Only the screenshot performs an OCR request.
    const staysOn = async (tab, kind = "sms", mode = {}) =>
      await page.locator(".tab[aria-selected=true]").getAttribute("id") === `tab-${tab}` && await sampleRowMatches(page, tab, kind, mode);
    const audited = (id) => sampleById(id).request;
    const sampled = { ...posts };
    // D37: the Tax refund email chip is gone; an email chip now fills the one box. The Email row shows only email chips.
    await page.click("#tab-message");
    await page.click('.segbtn:has-text("Email")');
    await sampleButton(page, "email_likely_scam").click();
    const email = audited("email_likely_scam");
    check(`F25 ${theme} email sample fills the exact audit fields and stays on Message`,
      await staysOn("message", "email") && await page.locator('.segbtn:has-text("Email")').getAttribute("aria-pressed") === "true" &&
      await page.inputValue("#em-text") === `Subject: ${email.subject}\n\n${email.body}` && await page.inputValue("#em-text") === sampleById("email_likely_scam").box_text &&
      posts.analyse === sent.analyse);
    for (const chip of samplesFor("message", "email")) {
      await sampleButton(page, chip.id).click();
      check(`F25b ${theme} ${chip.label}: the exact email box text, same tab and kind, no check`,
        await staysOn("message", "email") && await page.inputValue("#em-text") === chip.box_text && await page.locator("button.go").isEnabled() &&
        posts.analyse === sent.analyse);
    }
    await page.click('.segbtn:has-text("SMS or chat")');

    // D37: the APK chips are gone; the questionnaire answers come from the test-local fixture of the removed chip.
    await openQuestionnaire(page);
    const apk = APK_CHALLAN;
    // Migrated 2026-12-10: D37 shows the App lookup chips in lookup mode only, so the questionnaire's row is the questionnaire mode's
    // (none, as apps.mjs "sample fills only" checks); was the lookup mode's row.
    check(`F26 ${theme} APK sample fills the exact questionnaire and stays on App`,
      await staysOn("app", "sms", { appMode: "questionnaire" }) && await sampleRowHidden(page) && await page.inputValue("#app-file") === apk.file_name &&
      await page.inputValue("#app-context") === apk.context && await page.inputValue("#app-source") === apk.delivery_source && posts.analyse === sent.analyse);

    await page.click("#tab-payment");
    ocrText(PAYMENT_SHOT_ID, [PAYMENT_SHOT_ID]);
    await sampleButton(page, "payment_suspicious_extra").click();
    await waitNotice(PAYMENT_SHOT_NOTICE);
    check(`F27 ${theme} screenshot sample stays on Payment, reads the audited ID and waits for Check`,
      await staysOn("payment") && await page.inputValue("#upi") === audited("payment_suspicious_extra").text &&
      await paymentMode.getAttribute("aria-pressed") === "true" && await page.locator(".thumb img").count() === 1 &&
      await checkPayment.isEnabled() && posts.ocr === sampled.ocr + 1 && posts.analyse === sent.analyse);

    // Exercise every other chip, including all Link chips, without sending a check.
    const linkRequests = [];
    const record = (request) => linkRequests.push(request.url());
    await page.click("#tab-link");
    page.on("request", record);
    for (const chip of samplesFor("link")) {
      await sampleButton(page, chip.id).click();
      check(`F27b ${theme} ${chip.label}: exact Link text, same tab, zero requests`,
        await staysOn("link") && await page.inputValue("#url") === chip.request.text &&
        await page.locator("button.go").isEnabled() && linkRequests.length === 0);
    }
    page.off("request", record);
    for (const [tab, input] of [["payment", "#upi"], ["app", "#app-name"], ["message", "#msg"]]) {
      await page.click(`#tab-${tab}`);
      if (tab === "app") await page.getByRole("button", { name: "Look up an app", exact: true }).click();
      for (const chip of samplesFor(tab)) {
        if (chip.screenshot_fixture) continue;   // the UPI screenshot sample is F27; the QR sample is checked in e2e/qr.mjs
        await sampleButton(page, chip.id).click();
        const req = chip.request;
        const exact = req.kind === "apk"
          ? await page.inputValue("#app-file") === req.file_name && await page.inputValue("#app-context") === req.context && await page.inputValue("#app-source") === req.delivery_source
          : await page.inputValue(input) === req.text;
        check(`F27a ${theme} ${chip.label}: exact fields, same tab, no check or OCR`,
          exact && await staysOn(tab) && await page.locator("button.go").isEnabled() &&
          (tab !== "message" || await page.getByRole("button", { name: "Paste text", exact: true }).getAttribute("aria-pressed") === "true") &&
          posts.ocr === sampled.ocr + 1 && posts.analyse === sent.analyse);
      }
    }
    await sampleButton(page, "message_likely_scam").click();
    await page.click("button.go");
    await page.waitForSelector(RESULT_HEADING);
    check(`F28 ${theme} Electricity SMS sends the exact audited message request once and hides the chip row on results`,
      posts.analyse === sent.analyse + 1 &&
      JSON.stringify(posts.bodies.at(-1)) === JSON.stringify(audited("message_likely_scam")) && await page.locator(".ex").count() === 0);
    check(`F29 ${theme} no console problem, no request outside the page`, !problems.length, problems.join("; "));
    // Payment requests retain W4 behavior; B2a App lookup returns its catalog miss and internal navigation.
    await page.click("button.ghost.back");   // the SMS sample's result (F28) is on screen: back to the home screen
    // W4: the Payment tab gets a normal result page from /api/check (stubbed here; the real API is checked by ./run.sh + curl and tests/test_api.py T20-T26)
    const answered = async (steps) => {
      await page.click("#tab-payment");
      await steps();
      const n = posts.bodies.length;
      await page.click("button.go");
      await page.waitForSelector(RESULT_HEADING);
      return { body: posts.bodies[n], n: posts.bodies.length - n, alert: await page.locator("section[role=alert]").count(), };
    };
    const asAnswered = (q, want) => q.n === 1 && JSON.stringify(q.body) === JSON.stringify(want) && !q.alert;
    let q = await answered(async () => { await page.click('.segbtn:has-text("UPI ID or payment request")'); await page.fill("#upi", "refund.desk@ybl"); check(`F30 hidden ID question ${theme}`, !(await page.locator('.seg[aria-label="Did you start this payment?"]').count())); });
    check(`F30 ${theme} Payment UPI ID: hidden question, one request without started, a result page, no error panel`, asAnswered(q, { kind: "upi_id", text: "refund.desk@ybl" }), JSON.stringify(q.body));
    check(`F30b ${theme} no routing notice above the payment verdict`, !(await page.locator(".routed").count()));
    await page.click("button.ghost.back");
    q = await answered(async () => { await page.fill("#upi", "Rs 5000 refund request, approve to receive money"); await page.click('.seg[aria-label="Did you start this payment?"] .segbtn:has-text("Yes")'); });
    check(`F30c ${theme} Payment request + Yes: {kind: payment_request, text, started: true}`, asAnswered(q, { kind: "payment_request", text: "Rs 5000 refund request, approve to receive money", started: true }), JSON.stringify(q.body));
    await page.click("button.ghost.back");
    q = await answered(async () => { await page.fill("#upi", "UPI://pay?pa=shop@ybl&pn=Shop&am=100"); check(`F30 hidden QR question ${theme}`, !(await page.locator('.seg[aria-label="Did you start this payment?"]').count())); });
    check(`F30 QR with stale Yes omits started ${theme}`, asAnswered(q, { kind: "upi_id", text: "UPI://pay?pa=shop@ybl&pn=Shop&am=100" }), JSON.stringify(q.body));
    await page.click("button.ghost.back");
    await page.fill("#upi", "Rs 5000 refund request, approve to receive money");
    q = await answered(async () => { await page.click('.seg[aria-label="Did you start this payment?"] .segbtn:has-text("Not sure")'); });
    check(`F30d ${theme} Payment + Not sure: no started field`, asAnswered(q, { kind: "payment_request", text: "Rs 5000 refund request, approve to receive money" }), JSON.stringify(q.body));
    await page.click("button.ghost.back");
    await page.fill("#upi", "");
    const beforeScreenCheck = posts.analyse;
    const beforeScreenOCR = posts.ocr;
    ocrText(PAYMENT_SHOT_ID, [PAYMENT_SHOT_ID]);
    await picker.setInputFiles(fileOf());
    await waitNotice(PAYMENT_SHOT_NOTICE);
    const filledWithoutCheck = posts.analyse === beforeScreenCheck && posts.ocr === beforeScreenOCR + 1 && await checkPayment.isEnabled();
    await checkPayment.click();
    await page.waitForSelector(RESULT_HEADING);
    check(`F31 ${theme} Payment screenshot: one OCR request, then exactly one check after the user presses Check`,
      filledWithoutCheck && posts.analyse === beforeScreenCheck + 1 &&
      JSON.stringify(posts.bodies.at(-1)) === JSON.stringify(audited("payment_suspicious_extra")));
    await page.click("button.ghost.back");
    await page.click("#tab-app");
    await page.getByRole("button", { name: "Look up an app", exact: true }).click();
    await page.fill("#app-name", "com.example.synthetic");
    const n = posts.bodies.length;
    await page.click("button.go"); await page.waitForSelector(RESULT_HEADING);
    const lookup = await openResultTile(page, "App lookup");
    const rbiStatus = await lookup.locator(".g-why").innerText();
    await lookup.getByRole("button", { name: "Close", exact: true }).click();
    await lookup.waitFor({ state: "hidden" });
    check(`F32 ${theme} App lookup: exact request, RBI status verdict, both internal destinations`, posts.bodies.length === n + 1 && JSON.stringify(posts.bodies[n]) === JSON.stringify({ kind: "app", text: "com.example.synthetic" }) && rbiStatus.includes("RBI's directory not checked") && (await page.getByRole("button", { name: "Answer the questionnaire", exact: true }).count()) === 1);
    await page.getByRole("button", { name: "Upload the file", exact: true }).click();
    // Migrated 2026-12-10: the picker has no file filter since Lv3e-1 (see F20); was [accept=".apk"].
    check(`F33 ${theme} upload picker available, no automatic request, way back retains lookup`, (await page.locator("#panel-app .app-heading").innerText()) === "Analyse an APK file" && (await page.locator('#panel-app input#apk-upload[type="file"]:not([accept])').count()) === 1 && await page.locator("button.go").isDisabled() && posts.bodies.length === n + 1);
    await page.getByRole("button", { name: "Look up an app", exact: true }).click();
    check(`F33b ${theme} lookup draft retained`, (await page.inputValue("#app-name")) === "com.example.synthetic");
    await ctx.close();
  }
}

// A13 deliberately injects exactly one rejection per scenario. Keep the raw
// problems intact; only A15 uses console source metadata to recognise it.
const APK_REJECTION = "Failed to load resource: the server responded with a status of 422 (Unprocessable Entity)";
const apkBrowserClean = (problems, consoleProblems, navigations) => {
  const expected = consoleProblems.filter((m) => m.type === "error" && m.text === APK_REJECTION && m.url === `${URL}api/check?kind=apk`);
  return expected.length === 1 && problems.length === 1 && expected[0].index === 0 && navigations.length === 0;
};

// Synthetic byte uploads with fixture responses. No executable APK is needed.
async function apkChecks(browser) {
  for (const theme of THEMES) for (const w of [390, 1440]) {
    const { ctx, page, problems, consoleProblems } = await open(browser, { theme, w, motion: "reduce" });
    const navigations = [];
    // Migrated 2026-12-10: App puts each check in same-document history (pushState with the same URL; Back is history.back()), which
    // Playwright reports as framenavigated. A navigation is now any document load (a navigation request, to any URL) or any frame
    // navigation that changes the URL; was every framenavigated event.
    page.on("request", (r) => { if (r.isNavigationRequest()) navigations.push(r.url()); });
    page.on("framenavigated", (frame) => { if (frame.url() !== URL) navigations.push(frame.url()); });
    try {
      const posts = [];
      let fixture = APK_FIXTURES.find((f) => f.label === "apk-suspicious"), reject = false;
      await page.route("**/api/check?kind=apk", (r) => {
        posts.push({ url: r.request().url(), type: r.request().headers()["content-type"], body: r.request().postData() });
        return r.fulfill(reject ? { status: 422, json: { detail: "UNTRUSTED" } } : { json: fixture.report });
      });
      await page.click("#tab-app");
      await page.getByRole("button", { name: "App file", exact: true }).click();
      check(`A1 ${theme} ${w} upload is keyboard focused and empty`, await page.locator("#apk-choose").evaluate((e) => e === document.activeElement) && await page.locator("button.go").isDisabled());
      await page.setInputFiles("#apk-upload", fileOf("synthetic.txt", "text/plain", Buffer.from("synthetic")));
      check(`A2 ${theme} ${w} another extension can be selected without a POST`, (await page.locator("#apk-status").innerText()) === "File selected. Ready to analyse." && await page.locator("#apk-upload").getAttribute("accept") === null && posts.length === 0 && await page.locator("button.go").isEnabled());
      const oversizedDir = mkdtempSync(join(tmpdir(), "shield-apk-oversized-"));
      try {
        const oversizedPath = join(oversizedDir, "large.apk");
        const fd = openSync(oversizedPath, "wx");
        try { ftruncateSync(fd, 100 * 1024 * 1024 + 1); } finally { closeSync(fd); }
        await page.setInputFiles("#apk-upload", oversizedPath);
        check(`A3 ${theme} ${w} oversized file rejected before POST`, (await page.locator("#apk-status").innerText()).includes("exceeds 100 MiB") && posts.length === 0 && await page.locator("button.go").isDisabled());
      } finally { rmSync(oversizedDir, { recursive: true, force: true }); }
      await page.setInputFiles("#apk-upload", fileOf("empty.apk", "application/octet-stream", Buffer.alloc(0)));
      check(`A4 ${theme} ${w} empty file rejected before POST`, (await page.locator("#apk-status").innerText()).includes("empty") && posts.length === 0);
      const dropped = await dropOn(page, '[data-drop="apk"]', "synthetic.apk", "application/octet-stream");
      check(`A5 ${theme} ${w} drop selects without opening or submitting`, dropped.dropPrevented && dropped.overPrevented && await page.locator("button.go").isEnabled() && posts.length === 0);
      await page.getByRole("button", { name: "Remove file", exact: true }).click();
      check(`A6 ${theme} ${w} remove disables submission`, await page.locator("button.go").isDisabled());
      await page.setInputFiles("#apk-upload", fileOf("private-name.apk", "application/octet-stream", Buffer.from("synthetic bytes")));
      check(`A6b ${theme} ${w} upload starts clean, questions collapsed`, !(await page.locator(".app-extra").evaluate((e) => e.open)) && !(await page.locator("#app-source").isVisible()) && !(await page.locator(".app-hash-option").isVisible()));
      await page.locator(".app-extra > summary").focus();
      await page.keyboard.press("Enter");
      check(`A6c ${theme} ${w} optional information opens by keyboard`, await page.locator("#app-source").isVisible() && await page.locator(".app-hash-option").isVisible());
      await page.selectOption("#app-source", "whatsapp");
      check(`A7 ${theme} ${w} incomplete optional pair blocks upload`, await page.locator("button.go").isDisabled());
      await page.selectOption("#app-context", "kyc");
      await page.selectOption("#app-loan", "not_sure");
      await page.selectOption("#app-deposit", "yes");
      await page.selectOption("#app-advance-fee", "no");
      await page.locator("button.go").click(); await page.waitForSelector(RESULT_HEADING);
      const post = posts[0];
      check(`A8 ${theme} ${w} exact multipart route and metadata`, posts.length === 1 && post.url.endsWith("/api/check?kind=apk") && post.type.startsWith("multipart/form-data; boundary=") && post.body.includes('name="apk"; filename="upload.apk"') && post.body.includes('{"declared_type":"apk","double_extension":false,"delivery_source":"whatsapp","context":"kyc","loan_access":"not_sure","deposit_to_play":"yes","advance_fee":"no"}') && !post.body.includes("private-name"));
      const apkResult = page.locator(".rv-apk");
      const technical = apkResult.locator(".app-technical > summary");
      const facts = apkResult.locator(".app-technical dl");
      // Migrated 2026-12-10: an App file Why lists the ranked reasons without group headings (Lv4c L4C-D9 / D10, docs/plans/apk_lv4c_design.md:
      // "preserve grouping for the other routes"), so the access finding (apps.sms, an "Access requested" finding) is checked as a Why row,
      // exactly once; was the "Access requested" group.
      const accessTitle = fixture.report.evidence.find((e) => e.id === "apps.sms").title;
      const whyRows = await apkResult.locator('section[aria-label="Why"] .reason').evaluateAll((rows) => rows.map((row) => {
        const title = row.querySelector(":scope > span:nth-child(2)")?.firstChild;
        return title?.nodeType === Node.TEXT_NODE ? title.textContent : null;
      }));
      check(`A8b ${theme} ${w} grouped findings include access`, whyRows.filter((row) => row === accessTitle).length === 1, JSON.stringify(whyRows));
      check(`A8c ${theme} ${w} technical facts start collapsed and warnings remain visible`, !(await apkResult.locator(".app-technical").evaluate((e) => e.open)) && !(await facts.isVisible()) && await apkResult.locator(".apk-risk-grid").isVisible());
      const labToggle = apkResult.getByRole("button", { name: "Full technical report", exact: true });

      await labToggle.press("Enter");
      const innerStartsClosed = await technical.isVisible() && !(await facts.isVisible());
      await technical.press("Enter");
      const opensWithEnter = await facts.isVisible();
      await technical.press("Space");
      const closesWithSpace = !(await facts.isVisible());
      await technical.press("Space");
      check(`A8d ${theme} ${w} technical facts open by keyboard`,
        await labToggle.getAttribute("aria-expanded") === "true" &&
        innerStartsClosed && opensWithEnter && closesWithSpace && await facts.isVisible());
      const text = await apkResult.innerText();
      const technicalText = await facts.innerText();
      await apkResult.getByRole("tab", { name: "Permissions (1)", exact: true }).click();
      const permissions = apkResult.getByRole("tabpanel").locator(".apk-perms");
      const permissionsVisible = await permissions.isVisible() && (await permissions.innerText()).includes("Requested permissions");
      await apkResult.getByRole("tab", { name: "What it shows", exact: true }).click();
      check(`A9 ${theme} ${w} same result layout and static facts`,
        await apkResult.locator(".apk-level").innerText() === "Suspicious" &&
        await apkResult.getByRole("tabpanel").locator(".g-why").isVisible() &&
        await apkResult.locator(".apk-steps > .g-todo").isVisible() &&
        await facts.isVisible() &&
        permissionsVisible &&
        technicalText.includes("Signer not readable here") &&
        technicalText.includes("RBI list not checked") &&
        !text.includes("No file was analysed.") &&
        await page.getByRole("meter", { includeHidden: true }).count() === 0);
      check(`A10 ${theme} ${w} result fits viewport`, await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.click("button.ghost.back");
      check(`A11 ${theme} ${w} check something else releases selection`, await page.locator("button.go").isDisabled());
      fixture = APK_FIXTURES.find((f) => f.label === "apk-unreadable");
      await dropOn(page, '[data-drop="apk"]', "unreadable.apk", "application/octet-stream");
      await page.locator(".app-extra > summary").click();
      await page.selectOption("#app-loan", "yes");
      await page.locator("button.go").click(); await page.waitForSelector(RESULT_HEADING);
      await labToggle.press("Enter");
      // Migrated 2026-12-10: the v3 reading note is "The file could not be read. Its warning signs could not be assessed." (Result.tsx);
      // was "Could not read this file".
      const readingNote = await apkResult.getByRole("tabpanel").locator(":scope > p.note").innerText();
      check(`A12 ${theme} ${w} unreadable remains Can't judge with yes loan answer`,
        await apkResult.locator(".apk-level").innerText() === "Can't judge" && readingNote.includes("The file could not be read."), readingNote);
      await page.click("button.ghost.back");
      reject = true;
      await dropOn(page, '[data-drop="apk"]', "rejected.apk", "application/octet-stream");
      await page.locator("button.go").click(); await page.waitForSelector('section[role="alert"]');
      check(`A13 ${theme} ${w} rejection fixed, focused and recoverable`, !(await page.locator('[role="alert"]').innerText()).includes("UNTRUSTED") && await page.locator('[role="alert"] h2').evaluate((e) => e === document.activeElement));
      await page.getByRole("button", { name: "Back to App", exact: true }).click();
      check(`A14 ${theme} ${w} back preserves answers and selected file for correction`, await page.inputValue("#app-loan") === "yes" && await page.locator("button.go").isEnabled());
      check(`A15 ${theme} ${w} no external navigation or browser errors`, apkBrowserClean(problems, consoleProblems, navigations), [...problems, ...navigations].join("; "));
      const expected = { index: 0, type: "error", text: APK_REJECTION, url: `${URL}api/check?kind=apk` };
      const extraErrors = ["Unexpected error", "Failed to load resource: the server responded with a status of 500 (Internal Server Error)", APK_REJECTION];
      check(`A15 self-check ${theme} ${w} rejects extra errors, 500s and excess 422s`,
        apkBrowserClean([APK_REJECTION], [expected], []) &&
        extraErrors.every((text) => !apkBrowserClean([APK_REJECTION, text], [expected, { ...expected, index: 1, text }], [])) &&
        !apkBrowserClean([APK_REJECTION], [{ ...expected, url: `${URL}api/other` }], []) &&
        !apkBrowserClean([APK_REJECTION], [expected], [URL]));
    } finally { await ctx.close(); }
  }
}

// ---- screenshots ----
async function screenshots(browser, dir) {
  const kyc = FIXTURES.find((x) => x.label === "kyc-promotional"), bare = FIXTURES.find((x) => x.label === "userinfo-trick");   // bare: a Report whose text is one link
  const [payment] = JSON.parse(readFileSync(join(HERE, "../src/lib/__fixtures__/payments.json"), "utf8"));
  for (const theme of THEMES) for (const [w, h] of [[1440, 900], [390, 844]]) {
    const { ctx, page } = await open(browser, { theme, w, h, motion: "reduce", report: kyc.report });
    await page.waitForTimeout(600);
    for (const k of ["message", "link", "payment", "app"]) {
      await page.click(`#tab-${k}`); await page.mouse.move(2, 2); await page.evaluate(() => document.activeElement?.blur?.()); await page.waitForTimeout(200);
      await page.screenshot({ path: join(dir, `home_${k}_${theme}_${w}x${h}.png`) });
    }
    await ctx.close();
    // Each screenshot reaches the result by submitting from the corresponding tab.
    for (const [k, input, text, report] of [
      ["message", "#msg", kyc.text, kyc.report],
      ["link", "#url", bare.text, bare.report],
      ["payment", "#upi", payment.text, payment.report],
      ["app", "#app-name", "com.example.synthetic", APP_FIXTURES[0].report],
    ]) {
      const o = await open(browser, { theme, w, h, motion: "reduce", report });
      await o.page.click(`#tab-${k}`);
      await o.page.fill(input, text);
      await o.page.click("button.go"); await o.page.waitForSelector(RESULT_HEADING);
      await o.page.mouse.move(2, 2); await o.page.waitForTimeout(500);
      await o.page.screenshot({ path: join(dir, `result_${k}_${theme}_${w}x${h}.png`), fullPage: true });
      await o.ctx.close();
    }
  }
}

const server = await preview({ root: join(HERE, ".."), preview: { host: "127.0.0.1", port: PORT, strictPort: true }, logLevel: "silent" });
let browser;
if (SHOTS) mkdirSync(SHOTS, { recursive: true });
try {
  browser = await chromium.launch({ channel: "chrome", headless: true });
  if (!ONLY || ONLY === "L") await lightChecks(browser);
  if (!ONLY || ONLY === "H") await liftChecks(browser);
  if (!ONLY || ONLY === "M") await motionChecks(browser);
  if (!ONLY || ONLY === "K") await keyboardChecks(browser);
  if (!ONLY || ONLY === "R") await resultChecks(browser);
  if (!ONLY || ONLY === "R" || ONLY === "scan") await scanChecks(browser);
  if (!ONLY || ONLY === "F") { await fileChecks(browser); await apkChecks(browser); }
  if (SHOTS) await screenshots(browser, SHOTS);
} finally {
  await browser?.close();
  await new Promise((res) => server.httpServer.close(res));
}
const failed = results.filter(([, ok]) => !ok);
console.log(`\n${results.length - failed.length}/${results.length} checks passed`);
process.exit(failed.length ? 1 : 0);
