// Offline Report fixtures through the normal check flow. No submitted link is followed.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { chromium } from "playwright-core";
import { preview } from "vite";

const fixtures = name => JSON.parse(readFileSync(new URL(`../src/lib/__fixtures__/${name}.json`, import.meta.url)));
const reports = fixtures("reports");
const cases = ["demo-d02","otp-share-kyc","otp-alert-do-not-share","free-hosting-brand","demo-d05","userinfo-trick"].map(label => reports.find(f => f.label === label));
cases.push({ label: "short-message", text: "ok call me", report: {
  ...cases[0].report, level: "cant_judge", risk_score: null, evidence: [], children: [], pending: [],
  reasons: ["Too little text to judge"], advice: ["Paste the full message and check again."],
}}, fixtures("payments").find(f => f.label === "money-in"), fixtures("apk").find(f => f.label === "apk-likely"));
const lookup = fixtures("apps").find(f => f.label === "miss");
cases.push({ ...lookup, text: lookup.request.text });
const server = await preview({ preview: { host: "127.0.0.1", port: 4187, strictPort: true } });
const origin = "http://127.0.0.1:4187";
let browser;
try {
  browser = await chromium.launch({channel:"chrome"});
  for (const [width,height] of [[1280,800],[1440,900],[1710,1028],[390,844]]) {
    const page = await browser.newPage({viewport:{width,height},colorScheme:width === 1280 ? "light" : "dark",reducedMotion:width === 1440 ? "no-preference" : "reduce"});
    let report;
    await page.route("**/*", route => {
      const url = new URL(route.request().url());
      if (url.origin !== origin) return route.abort();
      if (url.pathname.startsWith("/api/")) return route.fulfill({json:report});
      return route.continue();
    });
    for (const f of cases) {
      report = f.report;
      await page.goto(origin);
      const tab = {app:"app",apk:"app",payment_request:"payment",link:"link"}[report.input] ?? "message";
      await page.click(`#tab-${tab}`);
      if (report.input === "apk") {
        await page.getByRole("button",{name:"App file",exact:true}).click();
        await page.locator("#apk-upload").setInputFiles({name:"example.apk",mimeType:"application/octet-stream",buffer:Buffer.from("fixture")});
      } else await page.fill({app:"#app-name",payment:"#upi",link:"#url",message:"#msg"}[tab], f.text);
      await page.click("button.go");
      await page.waitForSelector(".rv-head");
      await page.evaluate(async () => {
        await document.fonts.ready;
        await Promise.all(document.querySelector(".rv").getAnimations({subtree:true}).filter(a => a.effect.getTiming().iterations !== Infinity).map(a => a.finished.catch(() => {})));
      });
      if (process.env.RESULT_SHOTS) await page.screenshot({path:`/tmp/result-v3-${width}-${f.label}.png`});
      const tiles = page.locator(".rv-row > .rv-tile-shell > .rv-tile");
      assert.equal(await tiles.count(), report.reasons.length);
      assert.equal(await page.locator(".rv-help").count(), ["suspicious","likely_scam"].includes(report.level) ? 1 : 0);
      assert.equal(await page.locator(".helplang").count(), 0);
      assert.equal(await page.locator(".stage.dim").evaluate(el => getComputedStyle(el).opacity), "0.7");
      const dimensions = await page.evaluate(() => [document.documentElement.scrollWidth,document.documentElement.scrollHeight]);
      assert.ok(dimensions[0] <= width, `${f.label} width ${dimensions}`);
      if (width > 390 && dimensions[1] > height) console.log(await page.locator("body, header, main, .col, .rv, .rv-head, .rv-row, .rv-lower,.rtop").evaluateAll(nodes => nodes.map(el => [el.className || el.tagName, el.getBoundingClientRect().top, el.getBoundingClientRect().bottom, getComputedStyle(el).margin, getComputedStyle(el).padding])));
      if (width > 390) assert.ok(dimensions[1] <= height, `${f.label} height ${dimensions}`);
      if (width > 390) {
        const bounds = await page.evaluate(() => {
          const rect = selector => document.querySelector(selector)?.getBoundingClientRect().toJSON();
          return { brand: rect("header .mark"), head: rect(".rv-head"), tabs: rect(".rtabs"),
            reason: rect(".rv-row"), lower: rect(".rv-lower"), help: rect(".rv-help"), actions: rect(".rv-help > .rv-actions") };
        });
        assert.ok(Math.abs(bounds.brand.x - bounds.head.x) < 2, "Brand and verdict share the left margin");
        assert.ok(Math.abs(bounds.tabs.x + bounds.tabs.width / 2 - width / 2) < 2, "Result tabs are centered");
        if (bounds.help) assert.ok(bounds.actions.bottom <= bounds.help.bottom - 8, "Helpline actions fit inside the tile");
        if (width === 1710 && f.label === "otp-share-kyc") {
          // Approved screenshot, excluding its viewer toolbar, at 2x pixel density.
          for (const [actual, expected] of [[bounds.head.x,183],[bounds.head.y,82],
            [bounds.reason.y,340],[bounds.lower.y,576],[bounds.lower.bottom,952]]) {
            assert.ok(Math.abs(actual - expected) < 14, `Reference position ${expected}, rendered ${actual}`);
          }
        }
      }
      if (f.label === "demo-d02") {
        for (const trigger of await page.locator(".rv-open").all()) {
          await trigger.focus();
          await page.keyboard.press("Enter");
          await page.locator("dialog[open]").waitFor();
          await page.keyboard.press("Escape");
          await page.locator("dialog[open]").waitFor({state:"detached"});
          assert.ok(await trigger.evaluate(el => el === document.activeElement));
        }
      }
      const opener = page.locator(".rv-lower .rv-open").first();
      for (const method of ["Escape","Close","backdrop"]) {
        await opener.click();
        const dialog = page.locator("dialog[open]");
        await dialog.waitFor();
        if (method === "Escape") await page.keyboard.press(method);
        else if (method === "Close") await dialog.getByRole("button",{name:"Close",exact:true}).click();
        else await page.mouse.click(1,1);
        await dialog.waitFor({state:"detached"});
        assert.ok(await opener.evaluate(el => el === document.activeElement));
      }
    }
    console.log(`Verified ${cases.length} reports at ${width}x${height}`);
    await page.close();
  }
} finally {
  await browser?.close();
  await new Promise(resolve => server.httpServer.close(resolve));
}
