// Phone screenshots (390x844) of the full result page for Likely scam (demo-d01), light and dark.
//   cd frontend && npm run build && node e2e/phoneshots.mjs OUT_DIR PREFIX [FIXTURE_LABEL]      e.g. before / after
//   FIXTURE_LABEL (default demo-d01; 2026-10-25) picks another Report from the fixtures, e.g. invest-vip-group-tips (an investment rule fired: reasons + card)
// Serves dist/ with Vite preview, answers /api/analyse and /api/check from src/lib/__fixtures__/reports.json, makes no other request, opens no link.
import { readFileSync, mkdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";
import { preview } from "vite";
import { sampleRowMatches, sampleTabs } from "./sample-chips.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const FIXTURES = JSON.parse(readFileSync(join(HERE, "..", "src", "lib", "__fixtures__", "reports.json"), "utf8"));
const [OUT, PREFIX = "shot", LABEL = "demo-d01"] = process.argv.slice(2);
if (!OUT) { console.error("usage: node e2e/phoneshots.mjs OUT_DIR PREFIX"); process.exit(2); }
const PORT = 4175;
mkdirSync(OUT, { recursive: true });
const server = await preview({ root: join(HERE, ".."), preview: { host: "127.0.0.1", port: PORT, strictPort: true }, logLevel: "silent" });
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  for (const theme of ["light", "dark"]) {
    const f = FIXTURES.find((x) => x.label === LABEL);
    if (!f) throw new Error(`fixture ${LABEL} missing: rerun frontend/scripts/dump_fixture.py`);
    const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, reducedMotion: "reduce", colorScheme: theme });
    const page = await ctx.newPage();
    await page.route(/\/api\/(?:analyse|check)$/, (route) => route.fulfill({ json: f.report }));
    await page.route((url) => !url.href.startsWith(`http://127.0.0.1:${PORT}/`), (route) => route.abort());
    await page.goto(`http://127.0.0.1:${PORT}/`);
    for (const tab of sampleTabs) {
      await page.click(`#tab-${tab}`);
      if (!await sampleRowMatches(page, tab)) throw new Error(`Unexpected sample chips on ${tab}`);
      await page.screenshot({ path: join(OUT, `${PREFIX}_home_${tab}_${theme}_390x844.png`), fullPage: true });
    }
    await page.click("#tab-message");
    await page.fill("#msg", f.text);
    await page.click("button.go");
    await page.waitForSelector(".result .box");
    await page.waitForTimeout(1200);   // the result boxes fade in (rise animation with a delay)
    const file = join(OUT, `${PREFIX}_${LABEL === "demo-d01" ? "likely" : LABEL}_${theme}_390x844.png`);
    await page.screenshot({ path: file, fullPage: true });
    const h = await page.evaluate(() => document.documentElement.scrollHeight);
    console.log(file, "page height", h);
    await ctx.close();
  }
} finally { await browser.close(); await new Promise((resolve) => server.httpServer.close(resolve)); }
