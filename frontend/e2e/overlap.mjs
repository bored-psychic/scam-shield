// Layout check of the result screen with the D23 "Website details" (no overlap, no horizontal scroll, nothing sticking out of its panel).
//
//   cd frontend && npm run build && node e2e/overlap.mjs [--shots DIR]
//
// Every viewport x case runs in BOTH themes (2026-10-18; picked through prefers-color-scheme): the serif headings and the theme button change widths.
//
// Serves the built dist/ with Vite's preview server on 127.0.0.1:4173 and drives the INSTALLED Google Chrome through playwright-core (no
// browser download). /api/analyse and /api/check are answered inside the page from the real Reports in src/lib/__fixtures__/reports.json (offline: the network
// rows pending), then a live answer made from the same Report with long values filled in, and an expanded answer for the automatic short-link check.
// So it needs no backend, makes no network request, and opens no link. Viewports: 360 / 390 / 430 px phones (several heights) and 1280 / 1440
// desktop. States checked per case: pending, after the live answer with every "Website details" sheet open, and after the short-link button.
// Exit code 1 on any failure. Earlier sessions ran the same checks from a scratch directory; this is the committed version (D23).
import { readFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";
import { preview } from "vite";
import { sampleRowMatches, sampleTabs } from "./sample-chips.mjs";
import { openResultTile } from "./apps.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const FIXTURES = JSON.parse(readFileSync(join(HERE, "..", "src", "lib", "__fixtures__", "reports.json"), "utf8"));
const shotsAt = process.argv.indexOf("--shots");
const SHOTS = shotsAt > 0 ? process.argv[shotsAt + 1] : null;
const VIEWPORTS = [[360, 640], [360, 800], [390, 600], [390, 844], [430, 932], [1280, 800], [1440, 900]];
const NO_LINK = "invest-vip-group-tips";   // 2026-10-25: the investment card and the translated Why reasons (a Report with no link, rules A3 + A5)
const CASES = ["jio-no-sender", "kyc-promotional", "shortener-keywords", NO_LINK];
const THEMES = ["dark", "light"];
const PORT = 4173;

const fx = (label) => {
  const f = FIXTURES.find((x) => x.label === label);
  if (!f) throw new Error(`fixture ${label} missing: rerun frontend/scripts/dump_fixture.py`);
  return f;
};
const clone = (x) => JSON.parse(JSON.stringify(x));

// Long but realistic values, so a narrow screen has to wrap them.
const LIVE_VALUES = {
  age: ["3 days ago (15 Oct 2026)", "caution", "Scam sites are usually days or weeks old; real banks' and shops' sites are years old."],
  server: ["FIXTURE-VERY-LONG-HOSTING-PROVIDER-NAME-INTERNATIONAL-PRIVATE-LIMITED (AS4294967294) · United Arab Emirates", "neutral", null],
  safe_browsing: ["Not listed", "neutral", null],
};
function liveOf(report, raised) {
  const r = clone(report);
  r.pending = [];
  if (raised) { r.level = "likely_scam"; r.risk_score = Math.max(r.risk_score ?? 0, 70); r.lowered = null; }   // a live red flag ends the P1 lowering (D24)
  for (const c of r.children) {
    c.pending = [];
    if (!c.link) continue;
    c.link.facts = c.link.facts.flatMap((f) => {
      if (f.status !== "pending") return [f];
      const [value, effect, why] = LIVE_VALUES[f.key] ?? ["Couldn't verify (timed out)", "unknown", null];
      const row = { ...f, status: "ok", value, effect, why, sent: `domain ${c.link.owner} → rdap.example-registry-with-a-long-name.example (registry)` };
      return f.key === "age" ? [row, { ...row, key: "registrar", label: "Registrar", value: "An Extremely Long Registrar Name Of Some Sort, LLC (IANA 9999)", effect: "neutral", why: null }] : [row];
    });
    if (!c.link.shortener) c.link.sent = [`domain ${c.link.owner} → rdap.example-registry-with-a-long-name.example (registry)`, `domain ${c.link.owner} → cloudflare-dns.com (DNS)`];
  }
  return r;
}
function expandedOf(report) {
  const r = liveOf(report, true);
  for (const c of r.children) {
    if (!c.link?.shortener) continue;
    const dest = "https://sbi-kyc-update-secure-login-verification-centre.top/account/verify?session=abcdef1234567890abcdef";
    c.link.expandable = false;
    c.link.destination = dest;
    c.link.facts = c.link.facts.map((f) => (f.key === "destination" ? { ...f, status: "ok", value: dest, effect: "neutral", why: null } : f));
    c.link.facts.push({ key: "dest_owner", label: "Destination: owner", value: "Not SBI ('sbi' in sbi-kyc-update-secure-login-verification-centre.top)",
                        effect: "caution", why: "SBI's own sites are sbi.co.in, onlinesbi.com. Scammers put a brand's name in their own web address.",
                        status: "ok", source: null, sent: null });
    c.link.sent = ["short link bit.ly/abc → bit.ly"];
  }
  return r;
}

// Everything measured in the page: problems as strings.
function measure() {
  const out = [];
  const near = (a, b) => a <= b + 1;
  if (!near(document.documentElement.scrollWidth, innerWidth)) out.push(`horizontal scroll: page ${document.documentElement.scrollWidth} > ${innerWidth}`);
  const panels = [...document.querySelectorAll(".rv-score, .rv-row > .rv-tile-shell > .rv-tile, .rv-lower > .rv-tile-shell > .rv-tile")];
  if (!panels.length) out.push("no result panels");
  const rects = panels.map((p) => [p.className.split(" ").slice(0, 2).join("."), p.getBoundingClientRect()]);
  for (let i = 0; i < rects.length; i++)
    for (let j = i + 1; j < rects.length; j++) {
      const [na, a] = rects[i], [nb, b] = rects[j];
      const w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
      if (w > 1 && h > 1) out.push(`panels overlap: ${na} / ${nb} (${Math.round(w)}x${Math.round(h)} px)`);
    }
  const dialog = document.querySelector(".rv-dialog[open]");
  if (dialog && !near(dialog.scrollWidth, dialog.clientWidth)) out.push(`horizontal scroll: dialog ${dialog.scrollWidth} > ${dialog.clientWidth}`);
  for (const box of dialog?.querySelectorAll(".box.link") ?? []) {
    const b = box.getBoundingClientRect();
    for (const el of box.querySelectorAll(".url, .checks div, summary, dt, dd, .fval, .frow small, .expand button, .expand .note, .note")) {
      const r = el.getBoundingClientRect();
      if (r.width === 0 && r.height === 0) continue;   // inside a closed sheet
      if (r.left < b.left - 1 || r.right > b.right + 1) out.push(`${el.tagName.toLowerCase()}.${el.className || ""} sticks out of the link panel (${Math.round(r.left)}..${Math.round(r.right)} vs ${Math.round(b.left)}..${Math.round(b.right)})`);
      if (el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0) out.push(`${el.tagName.toLowerCase()} text overflows (${el.scrollWidth} > ${el.clientWidth}): ${el.textContent.slice(0, 40)}`);
    }
    const rows = [...box.querySelectorAll(".frow")].map((r) => r.getBoundingClientRect()).filter((r) => r.height);
    for (let i = 1; i < rows.length; i++) if (rows[i].top < rows[i - 1].bottom - 1) out.push("Website details rows overlap");
    for (const row of box.querySelectorAll(".frow")) {
      const dt = row.querySelector("dt")?.getBoundingClientRect(), dd = row.querySelector("dd")?.getBoundingClientRect();
      if (dt && dd && dt.height && dd.height) {
        const w = Math.min(dt.right, dd.right) - Math.max(dt.left, dd.left), h = Math.min(dt.bottom, dd.bottom) - Math.max(dt.top, dd.top);
        if (w > 1 && h > 1) out.push(`label and value overlap in a row: ${row.querySelector("dt").textContent}`);
      }
    }
  }
  // The helpline actions and label stay inside their tile without overlap. Actions are at least 40 px tall with 14 px text.
  const help = document.querySelector(".rv-help");
  const row = help?.querySelector(":scope > .rv-actions");
  if (help && !row) out.push("help: the action row is missing");
  if (row) {
    const tile = help.getBoundingClientRect();
    const kids = [...help.querySelectorAll(":scope > .rv-label, :scope > .rv-actions > a")].filter((el) => el.getClientRects().length);
    for (const el of [row, ...kids]) {
      const r = el.getBoundingClientRect();
      if (r.left < tile.left - 1 || r.right > tile.right + 1) out.push(`help: ${el.className || el.tagName} sticks out of the helpline tile (${Math.round(r.left)}..${Math.round(r.right)} vs ${Math.round(tile.left)}..${Math.round(tile.right)})`);
      if (el.scrollWidth > el.clientWidth + 1 && el.clientWidth > 0) out.push(`help: ${el.className || el.tagName} overflows (${el.scrollWidth} > ${el.clientWidth})`);
    }
    for (let i = 0; i < kids.length; i++)
      for (let j = i + 1; j < kids.length; j++) {
        const a = kids[i].getBoundingClientRect(), b = kids[j].getBoundingClientRect();
        if (kids[i].contains(kids[j]) || kids[j].contains(kids[i])) continue;
        const w = Math.min(a.right, b.right) - Math.max(a.left, b.left), h = Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top);
        if (w > 1 && h > 1) out.push(`help: ${kids[i].className || kids[i].tagName} overlaps ${kids[j].className || kids[j].tagName}`);
      }
    for (const el of row.querySelectorAll(":scope > a")) {
      const r = el.getBoundingClientRect(), fs = parseFloat(getComputedStyle(el).fontSize);
      if (r.height < 40) out.push(`help: ${el.textContent} is ${r.height}px tall (< 40)`);
      if (fs < 14) out.push(`help: ${el.textContent} text is ${fs}px (< 14)`);
    }
  }
  // Investment card (2026-10-25): above the steps, inside What to do now, text >= 14 px; the Why reasons never overflow their buttons
  const card = dialog?.querySelector(".investcard");
  if (card) {
    const panel = card.closest(".box.todo");
    const todo = panel.getBoundingClientRect(), r = card.getBoundingClientRect(), list = panel.querySelector(".steplist").getBoundingClientRect();
    if (r.left < todo.left - 1 || r.right > todo.right + 1) out.push(`invest: the card sticks out of the What to do panel (${Math.round(r.left)}..${Math.round(r.right)} vs ${Math.round(todo.left)}..${Math.round(todo.right)})`);
    if (r.bottom > list.top + 1) out.push("invest: the card is not above the steps");
    for (const el of card.querySelectorAll("b, p")) {
      const fs = parseFloat(getComputedStyle(el).fontSize);
      if (el.scrollWidth > el.clientWidth + 1) out.push(`invest: ${el.tagName} overflows (${el.scrollWidth} > ${el.clientWidth})`);
      if (el.tagName === "P" && fs < 14) out.push(`invest: card text is ${fs}px (< 14)`);
    }
  }
  for (const tile of document.querySelectorAll(".rv-row > .rv-tile-shell > .rv-tile")) {
    if (tile.scrollWidth > tile.clientWidth + 1) out.push(`why: a reason overflows its tile (${tile.scrollWidth} > ${tile.clientWidth}): ${tile.querySelector("h3").textContent.slice(0, 40)}`);
  }
  // The rounded end of the v3 gauge stroke marks the current score.
  const gauge = document.querySelector(".rv-score > .rv-gauge");
  if (gauge) {
    const track = gauge.querySelector(".rv-arc path");
    const matrix = track.getScreenCTM();
    const radius = parseFloat(getComputedStyle(track).strokeWidth) / 2;
    const rx = radius * Math.hypot(matrix.a, matrix.c), ry = radius * Math.hypot(matrix.b, matrix.d);
    const length = track.getTotalLength();
    const band = gauge.closest(".rv-score").getBoundingClientRect();
    const labels = [...gauge.querySelectorAll("b, .rv-label, strong, small")].map((n) => {
      const range = document.createRange();
      range.selectNodeContents(n);
      return [n, range.getBoundingClientRect()];
    });
    for (const sc of [0, 1, 30, 50, 70, 99, 100]) {
      const { x, y } = track.getPointAtLength(length * sc / 100).matrixTransform(matrix);
      const k = { left: x - rx, right: x + rx, top: y - ry, bottom: y + ry };
      if (k.left < band.left - 1 || k.right > band.right + 1) out.push(`meter: the arc end at ${sc} sticks out of the score tile`);
      for (const [n, r] of labels) {
        if (r.left < band.left - 1 || r.right > band.right + 1) out.push(`meter: "${n.textContent}" sticks out of the score tile`);
        const w = Math.min(k.right, r.right) - Math.max(k.left, r.left), h = Math.min(k.bottom, r.bottom) - Math.max(k.top, r.top);
        if (w > 0 && h > 0) out.push(`meter: the arc end at ${sc} touches the score label ${n.textContent}`);
      }
    }
  }
  // Numbered severity badges are at least 24 px tall and stay in their wrapper. Every reason tile repeats its badge inside its own closed
  // <dialog>, which renders no box: only rendered badges are measured (the tiles', and an open dialog's).
  for (const t of document.querySelectorAll(".rv-severity > b")) {
    if (!t.getClientRects().length) continue;
    const r = t.getBoundingClientRect();
    const wrapper = t.closest(".rv-severity").getBoundingClientRect();
    if (r.height < 24) out.push(`warning tag "${t.textContent}" is ${r.height.toFixed(1)} px tall (< 24)`);
    if (r.left < wrapper.left - 1 || r.right > wrapper.right + 1) out.push(`warning tag "${t.textContent}" sticks out of its wrapper`);
  }
  return out;
}

async function runCase(browser, [w, h], label, theme) {
  const f = fx(label);
  const raised = label === "jio-no-sender";
  const ctx = await browser.newContext({ viewport: { width: w, height: h }, reducedMotion: "reduce", deviceScaleFactor: 1, colorScheme: theme });
  const page = await ctx.newPage();
  const problems = [];
  const pendingLabels = f.report.children.flatMap((c) => c.link?.facts.filter((fact) => fact.status === "pending").map((fact) => fact.label) ?? []);
  const liveResponse = liveOf(f.report, raised);
  let release;
  const expandRequests = [];
  const liveGate = new Promise((res) => { release = res; });
  await page.route(/\/api\/(?:analyse|check)$/, async (route) => {
    const body = JSON.parse(route.request().postData() || "{}");
    if (body.live) {
      if (body.expand) expandRequests.push(body.expand);
      await liveGate;
      return route.fulfill({ json: body.expand ? expandedOf(f.report) : liveResponse });
    }
    return route.fulfill({ json: f.report });
  });
  await page.route((url) => !url.href.startsWith(`http://127.0.0.1:${PORT}/`), (route) => { problems.push(`request outside the page: ${route.request().url()}`); route.abort(); });
  await page.goto(`http://127.0.0.1:${PORT}/`);
  await page.fill("#msg", f.text);
  await page.click("button.go");
  await page.waitForSelector(".result .vline");
  const detailsDialog = label === NO_LINK ? null : await openResultTile(page, "Your message");
  const openFacts = () => detailsDialog.locator("details.facts").evaluateAll((sheets) => sheets.forEach((d) => { d.open = true; }));
  if (detailsDialog) {
    await detailsDialog.locator(".box.link").waitFor();
    await openFacts();
  }
  const tag = `${theme.padEnd(5)} ${w}x${h} ${label}`;
  if ((await page.evaluate(() => document.documentElement.dataset.theme)) !== theme) problems.push(`the page is not in the ${theme} theme`);
  const check = async (state) => {
    for (const p of await page.evaluate(measure)) problems.push(`${state}: ${p}`);
    if (SHOTS) { mkdirSync(SHOTS, { recursive: true }); await page.screenshot({ path: join(SHOTS, `${theme}_${label}_${w}x${h}_${state}.png`), fullPage: true }); }
  };
  if (label !== "shortener-keywords" && label !== NO_LINK) {
    const shown = await detailsDialog.locator(".box.link .frow.skipped").filter({ has: page.getByText("Not checked here", { exact: true }) }).locator("dt").allTextContents();
    if (!pendingLabels.length || JSON.stringify(shown) !== JSON.stringify(pendingLabels)) problems.push("pending: unavailable facts did not show Not checked here");
  }
  await check("pending");
  release();
  if (pendingLabels.length) {
    const liveValues = liveResponse.children.flatMap((c) => c.link?.facts.filter((fact) => pendingLabels.includes(fact.label)).map((fact) => fact.value) ?? []);
    await page.waitForFunction((values) => {
      const dialog = document.querySelector(".rv-dialog[open]");
      if (!dialog) return false;
      const rows = [...dialog.querySelectorAll(".box.link .frow.ok .fval > span")].map((el) => el.textContent);
      return values.every((value) => rows.includes(value)) && !dialog.querySelector(".box.link .frow.pending") &&
        ![...dialog.querySelectorAll(".box.link .frow.skipped .fval > span")].some((el) => el.textContent === "Not checked here");
    }, liveValues);
  }
  if (raised && !(await page.locator(".vraised").count())) problems.push("live: the 'Raised after the website checks' note is missing");
  if (detailsDialog) await openFacts();
  await check("live");
  const btn = (detailsDialog ?? page).locator("button", { hasText: "Where does this short link go?" });
  if (label === "shortener-keywords") {
    await page.waitForFunction(() => [...document.querySelectorAll(".rv-dialog[open] .box.link dd")].some((d) => d.textContent.includes("verification-centre.top")));
    const wanted = f.report.children.filter((c) => c.link?.shortener && c.link.expandable).map((c) => c.link.url);
    if (JSON.stringify(expandRequests) !== JSON.stringify([wanted])) problems.push("the live request did not expand the short link exactly once");
    if (await btn.count()) problems.push("a successful expansion offered a retry");
    await openFacts();
    await check("expanded");
  } else if (await btn.count() || expandRequests.length) problems.push("an unrelated report offered or requested expansion");
  if (detailsDialog) {
    await detailsDialog.getByRole("button", { name: "Close", exact: true }).click();
    await detailsDialog.waitFor({ state: "hidden" });
  }
  // The helpline tile follows the steps in the overview. Its links and wording are checked there.
  const warn = await page.evaluate(() => /Likely scam|Suspicious/.test(document.querySelector(".rv-pill")?.textContent ?? ""));
  if (warn !== (await page.locator(".rv-help").count() > 0)) problems.push(`help: the tile is ${warn ? "missing on" : "shown on"} a ${warn ? "warning" : "non-warning"} verdict`);
  if (await page.locator("button.askbtn, .askpanel, .helptoast, .helpchakshu").count()) problems.push("help: a dropped element (Get help toggle / Chakshu / toast) is back");
  if (warn) {
    const links = await page.evaluate(() => {
      const help = document.querySelector(".rv-help"), steps = document.querySelector(".rv-lower > .rv-tile-shell > .rv-tile > .rv-steps");
      const [call, portal] = help?.querySelectorAll(":scope > .rv-actions > a") ?? [];
      return { call: call?.getAttribute("href"), portal: portal?.getAttribute("href"), target: portal?.getAttribute("target"),
        hint: call?.getAttribute("aria-label"), label: help?.querySelector(":scope > .rv-label")?.textContent,
        below: help && steps && (steps.compareDocumentPosition(help) & 4) };
    });
    if (links.call !== "tel:1930" || links.portal !== "https://cybercrime.gov.in" || links.target !== "_blank") problems.push(`help: wrong links ${JSON.stringify(links)}`);
    if (!/within one hour/.test(links.hint ?? "")) problems.push("help: the Call button has no one-hour aria-label");
    // Migrated 2026-12-10: the v3 help tile's label (Result.tsx); was the old Helpline row's "Cyber crime helpline".
    if (links.label !== "If you already acted") problems.push(`help: label is "${links.label}"`);
    if (!links.below) problems.push("help: the tile does not follow the steps");
    const advice = await openResultTile(page, "What to do");
    await check("help-en");
    if (f.report.advice.some((a) => /@valid/.test(a)) !== (await advice.locator(".investcard").count() > 0)) problems.push("invest: the card does not match the SEBI advice line");
    if (await advice.locator(".steplist li", { hasText: "@valid" }).count()) problems.push("invest: the SEBI line is also a numbered step");
  }
  await ctx.close();
  return [tag, problems];
}

async function checkHomeChips(browser, [width, height], theme) {
  const ctx = await browser.newContext({ viewport: { width, height }, colorScheme: theme, reducedMotion: "reduce" });
  try {
    const page = await ctx.newPage();
    await page.goto(`http://127.0.0.1:${PORT}/`);
    await page.evaluate(() => document.fonts.ready);
    for (const tab of sampleTabs) {
      await page.click(`#tab-${tab}`);
      const fits = await page.evaluate(() => {
        const rects = (selector) => [...document.querySelectorAll(selector)].map((el) => el.getBoundingClientRect());
        const chips = rects(".ex button");
        const other = rects(".box.entry, footer, .ex > span");
        const intersect = (a, b) => Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 &&
          Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1;
        return chips.every((r, i) => r.left >= 0 && r.right <= innerWidth &&
          r.height >= (innerWidth <= 640 ? 40 : 32) && ![...other, ...chips.slice(i + 1)].some((o) => intersect(o, r)));
      });
      if (!fits || !await sampleRowMatches(page, tab)) {
        throw new Error(`Sample row overlap or unexpected chips: ${theme} ${width}x${height} ${tab}`);
      }
    }
  } finally {
    await ctx.close();
  }
}

const server = await preview({ root: join(HERE, ".."), preview: { host: "127.0.0.1", port: PORT, strictPort: true }, logLevel: "silent" });
const browser = await chromium.launch({ channel: "chrome", headless: true });
let failed = 0;
try {
  for (const theme of THEMES)
  for (const vp of VIEWPORTS) {
    await checkHomeChips(browser, vp, theme);
    for (const label of CASES) {
      const [tag, problems] = await runCase(browser, vp, label, theme);
      console.log(`${problems.length ? "FAIL" : "ok  "} ${tag}`);
      for (const p of problems.slice(0, 8)) console.log(`      ${p}`);
      failed += problems.length ? 1 : 0;
    }
  }
} finally {
  await browser.close();
  await new Promise((res) => server.httpServer.close(res));
}
const RUNS = THEMES.length * VIEWPORTS.length * CASES.length;
console.log(`\n${RUNS - failed}/${RUNS} theme x viewport x case runs without a layout problem`);
process.exit(failed ? 1 : 0);
