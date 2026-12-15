// axe-core audit of home screens, results and result dialogs in both themes.
//
//   cd frontend && npm run build && node e2e/axe.mjs
//
// axe-core (devDependency, injected from node_modules: no network) runs its color-contrast rule in the INSTALLED Google Chrome on the built site.
// /api/analyse and /api/check are answered from local fixtures. The Website details sheets are opened inside the result dialogs.
// axe reports text it cannot judge (text over the WebGL globe, a gradient or a translucent panel) as "incomplete"; those are listed, not failed:
// e2e/contrast.mjs measures them on the rendered pixels instead. Exit code 1 on any violation.
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";
import { preview } from "vite";

import { sampleRowMatches } from "./sample-chips.mjs";
import { APP_FIXTURES, APP_STATES, appState, openResultTile } from "./apps.mjs";
// APP_STATES includes F1 controls plus gambling/hidden/packed/code result groups.

const HERE = dirname(fileURLToPath(import.meta.url));
const AXE = createRequire(import.meta.url).resolve("axe-core/axe.min.js");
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
const PORT = 4179;
const apkOnly = process.env.SHIELD_APK_ONLY === "1";
const sizes = apkOnly ? [[390, 844], [1440, 1150]] : [[390, 844], [1280, 800], [1440, 1150]];
const screens = ["home", "home-link", "home-payment", "home-app", ...Object.keys(resultScreens), ...APP_STATES.map((s) => "app:" + s), "app:miss-details"]
  .filter((screen) => !apkOnly || screen.startsWith("app:apk-"));


const server = await preview({ root: join(HERE, ".."), preview: { host: "127.0.0.1", port: PORT, strictPort: true }, logLevel: "silent" });
let browser;
let violations = 0, runs = 0;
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
          if (title) {
            const dialog = await openResultTile(page, title);
            await dialog.locator("details.facts").evaluateAll((sheets) => sheets.forEach((sheet) => { sheet.open = true; }));
            if (screen === "invest" && !(await dialog.locator(".investcard").count())) {
              console.log("      The investment card is missing");
              screenFailures++;
            }
          }
        }
        await page.evaluate(() => document.fonts.ready); await page.waitForTimeout(600);
        if (screen.startsWith("home") && !await sampleRowMatches(page, screen === "home" ? "message" : screen.slice(5))) {
          console.log("      Sample row differs from audit");
          screenFailures++;
        }
        const got = await page.evaluate(() => document.documentElement.dataset.theme);
        await page.addScriptTag({ path: AXE });
        const runOnly = screen.startsWith("app:") || screen.startsWith("home-") || result?.tab
          ? { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa", "best-practice"] }
          : { type: "rule", values: ["color-contrast"] };
        const r = await page.evaluate((runOnly) => window.axe.run(document, { runOnly }), runOnly);
        if (screen.startsWith("app:")) console.log(`      Rules exercised: ${[...r.passes, ...r.violations, ...r.incomplete].map((x) => x.id).sort().join(", ")}`);
        const v = r.violations.flatMap((x) => x.nodes), inc = r.incomplete.flatMap((x) => x.nodes), pass = r.passes.flatMap((x) => x.nodes);
        const failures = v.length + (got === theme ? 0 : 1) + external + screenFailures;
        runs++; violations += failures;
        console.log(`${failures ? "FAIL" : "ok  "} ${theme.padEnd(5)} ${String(w).padStart(4)}px ${screen.padEnd(6)} ${pass.length} pass, ${v.length} violations, ${inc.length} incomplete${got === theme ? "" : ` (page theme ${got})`}${external ? ` (${external} external requests)` : ""}`);
        for (const { id, impact, help, nodes } of r.violations) {
          for (const node of nodes) console.log(`      VIOLATION ${id} (${impact}): ${help} | ${node.target.join(" ")} | ${node.failureSummary ?? ""}`);
        }
        for (const n of inc) console.log(`      incomplete ${n.target.join(" ")}: ${(n.any[0]?.data?.messageKey ?? n.any[0]?.message ?? "").toString().slice(0, 80)}`);
        await ctx.close();
      }
} finally {
  await browser?.close();
  await new Promise((res) => server.httpServer.close(res));
}
console.log(`\n${runs} audits, ${violations} violation(s), legacy contrast plus full App WCAG/best-practice audits`);
process.exit(violations ? 1 : 0);
