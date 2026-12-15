// WCAG AA contrast of visible text on home screens, results and result dialogs, in both themes (the theme
// is picked through prefers-color-scheme, which the first visit follows). axe-core cannot judge text over the glass and the globe (e2e/axe.mjs
// lists it as incomplete); this measures it on the rendered pixels.
//
//   cd frontend && npm run build && node e2e/contrast.mjs
//
// The panels are glass over a moving globe, so a token-vs-token calculation would be a guess. Instead: the page is screenshot with all text made
// transparent, and for each element with text of its own the pixels behind its box are averaged (the globe's dots are tiny and the text has a dark halo, so the mean colour is the fair backdrop; the
// lightest-decile worst case is reported too as `worst`, for information).
// Contrast = (L1 + .05) / (L2 + .05) with the element's computed colour (alpha blended on that background). Needs 4.5:1, or 3:1 for large text
// (>= 24 px, or >= 18.66 px and bold). Disabled controls and placeholders are exempt (WCAG 1.4.3). /api/analyse and /api/check are answered from the fixtures; no backend.
// The red accent word of the headline (D29.15: "scam", "safe", "genuine", "real"; before it, the red "Paste it here.", 2026-10-18, a phrase the approved copy dropped) is
// reported on its own in every home run, one run per tab, with whether its box lies over the globe's circle (from the camera, as Globe.tsx computes it); it must be measured
// in every home run, meet 4.5:1 although it is large text (the bar the old phrase had), and lie over the globe in at least one run per theme.
import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";
import { preview } from "vite";

import { sampleRowMatches } from "./sample-chips.mjs";
import { APP_FIXTURES, APP_STATES, appState, openResultTile } from "./apps.mjs";
// Scan the F1 controls and every L2b result group in both existing themes.

const HERE = dirname(fileURLToPath(import.meta.url));
const FIXTURES = JSON.parse(readFileSync(join(HERE, "..", "src", "lib", "__fixtures__", "reports.json"), "utf8"));
const jio = FIXTURES.find((x) => x.label === "jio-no-sender");
const invest = FIXTURES.find((x) => x.label === "invest-vip-group-tips");
const link = FIXTURES.find((x) => x.label === "userinfo-trick");
const payments = JSON.parse(readFileSync(join(HERE, "..", "src", "lib", "__fixtures__", "payments.json"), "utf8"));
const payment = payments.find((x) => x.label === "bank-mapping");
const resultScreens = {
  result: { fixture: jio },
  "result-details": { fixture: jio, title: "Your message" },
  "invest-overview": { fixture: invest },
  invest: { fixture: invest, title: "What to do" },
  "link-details": { fixture: link, tab: "link", input: "#url", title: "The link you checked" },
  "payment-details": { fixture: payment, tab: "payment", input: "#upi", title: "The payment request" },
};
const PORT = 4177;
const apkOnly = process.env.SHIELD_APK_ONLY === "1";
const sizes = apkOnly ? [[390, 844], [1440, 1150]] : [[390, 844], [1280, 800], [1440, 1150]];
const screens = ["home", "home-link", "home-payment", "home-app", ...Object.keys(resultScreens), ...APP_STATES.filter((s) => !s.endsWith("pending")).map((s) => "app:" + s), "app:miss-details"]
  .filter((screen) => !apkOnly || screen.startsWith("app:apk-"));


async function audit(page, fullPage = false) {
  if (fullPage) await page.evaluate(() => window.scrollTo(0, 0));
  // 1. what is on screen, with the colours as the page really draws them (before anything is hidden)
  const items = await page.evaluate((fullPage) => {
    const height = fullPage ? document.documentElement.scrollHeight : innerHeight;
    // The page behind a modal is inert and is measured in its own overview run.
    const dialog = document.querySelector(".rv-dialog[open]");
    const bounds = dialog?.getBoundingClientRect();
    const out = [], seen = new Set(), walker = document.createTreeWalker(dialog ?? document.body, NodeFilter.SHOW_TEXT);
    for (let n; (n = walker.nextNode()); ) {
      const el = n.parentElement, t = n.textContent.trim();
      if (!t || seen.has(el) || ["SCRIPT", "STYLE", "CANVAS"].includes(el.tagName) || el.closest("[hidden], .sr-only") || el.closest("button:disabled, .tip")) continue;
      const cs = getComputedStyle(el); if (cs.visibility === "hidden" || cs.display === "none" || +cs.opacity === 0) continue;
      const r = document.createRange(); r.selectNodeContents(n); const b = r.getBoundingClientRect();
      const box = bounds
        ? [Math.max(b.left, bounds.left), Math.max(b.top, bounds.top), Math.min(b.right, bounds.right), Math.min(b.bottom, bounds.bottom)]
        : [b.left, b.top, b.right, b.bottom];
      const [left, top, right, bottom] = box;
      if (right - left < 2 || bottom - top < 2 || bottom < 0 || top > height || right < 0 || left > innerWidth) continue;
      seen.add(el);
      out.push({ text: t.slice(0, 40), tag: el.tagName.toLowerCase() + (el.className ? "." + String(el.className).split(" ")[0] : ""), color: cs.color, px: parseFloat(cs.fontSize), weight: +cs.fontWeight,
                 box, vw: innerWidth, vh: height });
    }
    return out;
  }, fullPage);
  // 2. the same page with all text transparent: only the background is left to sample
  await page.addStyleTag({ content: "*, *::before, *::after { color: transparent !important; text-shadow: none !important; -webkit-text-fill-color: transparent !important; } textarea::placeholder { color: transparent !important; } svg { visibility: hidden !important; }" });
  await page.waitForTimeout(400);
  const b64 = (await page.screenshot({ fullPage })).toString("base64");
  return page.evaluate(async ({ b64, items }) => {
    const img = new Image(); img.src = "data:image/png;base64," + b64; await img.decode();
    const cv = document.createElement("canvas"); cv.width = img.width; cv.height = img.height;
    const cx = cv.getContext("2d", { willReadFrequently: true }); cx.drawImage(img, 0, 0);
    const lum = (r, g, b) => { const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b); };
    return items.flatMap((it) => {
      const [l, t, r, b] = it.box, x0 = Math.max(0, Math.floor(l)), y0 = Math.max(0, Math.floor(t)), w = Math.min(it.vw, Math.ceil(r)) - x0, h = Math.min(it.vh, Math.ceil(b)) - y0;
      if (w < 1 || h < 1) return [];
      const d = cx.getImageData(x0, y0, w, h).data, ls = [], rgb = [];
      for (let i = 0; i < d.length; i += 4) { ls.push(lum(d[i], d[i + 1], d[i + 2])); rgb.push([d[i], d[i + 1], d[i + 2]]); }
      const bg = [0, 1, 2].map((k) => rgb.reduce((n, p) => n + p[k], 0) / rgb.length);
      const m = it.color.match(/[\d.]+/g).map(Number), a = m[3] ?? 1, fg = [0, 1, 2].map((i) => m[i] * a + bg[i] * (1 - a));
      const L1 = lum(...fg), L2 = lum(...bg), ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
      const large = it.px >= 24 || (it.px >= 18.66 && it.weight >= 700);
      return [{ text: it.text, tag: it.tag, ratio: +ratio.toFixed(2), need: large ? 3 : 4.5, px: it.px, box: it.box }];
    });
  }, { b64, items });
}

const server = await preview({ root: join(HERE, ".."), preview: { host: "127.0.0.1", port: PORT, strictPort: true }, logLevel: "silent" });
let browser;
let fails = 0, textFailures = 0, total = 0, runs = 0;
const phrase = { dark: [], light: [] };   // [over the globe, ratio] per home run
try {
  browser = await chromium.launch({ channel: "chrome", headless: true });
  for (const theme of ["dark", "light"])
  for (const [w, h] of sizes)
    for (const screen of screens) {
      const ctx = await browser.newContext({ viewport: { width: w, height: h }, reducedMotion: "reduce", colorScheme: theme });
      let external = 0;
      await ctx.route((u) => u.origin !== `http://127.0.0.1:${PORT}`, (r) => { external++; return r.abort(); });
      const page = await ctx.newPage();
      const result = resultScreens[screen];
      await page.goto(`http://127.0.0.1:${PORT}/`);
      let screenFailures = 0;
      const notes = [];
      if (screen === "app:miss-details") {
        await appState(page, "miss");
        await openResultTile(page, APP_FIXTURES[0].report.details.title);
      } else if (screen.startsWith("app:")) {
        await appState(page, screen.slice(4));
      } else if (screen.startsWith("home-")) {
        await page.click(`#tab-${screen.slice(5)}`);
      } else if (result) {
        const { fixture, tab, input = "#msg", title } = result;
        await page.route(/\/api\/(?:analyse|check)$/, (r) => r.fulfill({ json: fixture.report }));
        if (tab) await page.click(`#tab-${tab}`);
        await page.fill(input, fixture.text); await page.click("button.go"); await page.waitForSelector(".result .vline");
        await page.evaluate(() => window.scrollTo(0, 0));
        if (title) {
          const dialog = await openResultTile(page, title);
          await dialog.locator("details.facts").evaluateAll((sheets) => sheets.forEach((sheet) => { sheet.open = true; }));
          if (screen === "invest" && !(await dialog.locator(".investcard").count())) {
            screenFailures++; notes.push("The investment card is missing");
          }
        }
      }
      await page.evaluate(() => document.fonts.ready); await page.waitForTimeout(800);
      const rows = await audit(page, await page.locator(".rv-apk").count() > 0);
      const bad = rows.filter((r) => r.ratio < r.need);
      if (screen.startsWith("home")) {
        if (!await sampleRowMatches(page, screen === "home" ? "message" : screen.slice(5))) {
          screenFailures++; notes.push("Sample row differs from audit");
        }
        const word = { home: "scam", "home-link": "safe", "home-payment": "genuine", "home-app": "real" }[screen];
        const p = rows.find((r) => r.tag === "em" && r.text === word);
        const z = w < 640 ? 440 : 300, lift = w < 640 ? 95 : 62, f = (h / 2) / Math.tan(21 * Math.PI / 180);   // the globe's circle (Globe.tsx globeCircle)
        const g = { cx: w / 2, cy: h / 2 + f * lift / z, r: f * 100 / Math.sqrt(z * z + lift * lift - 100 * 100) };
        const over = !!p && [[p.box[0], p.box[1]], [p.box[2], p.box[1]], [p.box[0], p.box[3]], [p.box[2], p.box[3]]].every(([x, y]) => Math.hypot(x - g.cx, y - g.cy) < g.r);
        phrase[theme].push([over, p?.ratio ?? 0]);
        if (!p) { screenFailures++; notes.push(`The red "${word}" was not measured`); }
        else {
          if (p.ratio < 4.5 && p.ratio >= p.need) { textFailures++; screenFailures++; notes.push(`The red "${word}" is ${p.ratio}:1, below the required 4.5:1`); }
          notes.push(`Red "${word}": ${p.ratio}:1 (needs 4.5), ${over ? "over the globe" : "not over the globe"}`);
        }
      }
      if (external) notes.push(`${external} external requests`);
      const failures = bad.length + external + screenFailures;
      runs++; total += rows.length; textFailures += bad.length; fails += failures;
      console.log(`${failures ? "FAIL" : "ok  "} ${theme.padEnd(5)} ${w}px ${screen}: ${rows.length} text elements, lowest ${Math.min(...rows.map((r) => r.ratio))}:1`);
      if (process.env.CONTRAST_ALL) for (const r of [...rows].sort((a, b) => a.ratio / a.need - b.ratio / b.need).slice(0, 4)) console.log(`      lowest: ${r.ratio}:1 (needs ${r.need}) <${r.tag}> ${r.px}px "${r.text}"`);
      for (const r of bad) console.log(`      ${r.ratio}:1 (needs ${r.need}) <${r.tag}> ${r.px}px "${r.text}"`);
      for (const note of notes) console.log(`      ${note}`);
      await ctx.close();
    }
} finally { await browser?.close(); await new Promise((res) => server.httpServer.close(res)); }
for (const theme of ["dark", "light"]) if (!apkOnly && !phrase[theme].some(([over]) => over)) { fails++; console.log(`FAIL the red phrase was never over the globe in the ${theme} theme`); }
console.log(`\n${runs} audits, ${total - textFailures}/${total} text elements meet the contrast thresholds`);
process.exit(fails ? 1 : 0);
