// Browser acceptance for the standalone, offline APK research viewer.
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { readFileSync } from "node:fs";
import { chromium } from "playwright-core";

const viewer = new URL("../../scripts/apk_lv6b_view.html", import.meta.url);
const source = readFileSync(viewer, "utf8");
const vocabulary = JSON.parse(source.match(/^const vocabulary = ([\s\S]+?);\nconst levels/m)[1]);
const axe = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");

const valid = {
  schema_version: "apk-research-1", report_schema_version: "6", analysis_id: "a".repeat(32),
  level: "likely_scam", ranked_reason_ids: ["apps.accessibility_sensitive"],
  evidence: [
    {id: "apps.accessibility_sensitive", category: "banking_overlay", tier: "likely", source: "manifest",
      scope: "unknown", coverage: "complete", counts: {}, folded_under: []},
    {id: "apps.sms", category: "sms_otp_theft", tier: "suspicious", source: "manifest",
      scope: "unknown", coverage: "complete", counts: {}, folded_under: ["apps.accessibility_sensitive"]},
  ],
  coverage: vocabulary.parts.map(part => ({part, status: "not_assessed", reason: null, counts: {}})),
  model: {state: "bundle_unavailable", raw_score: null, cutoff_raw: null, flagged: null},
  timings_ms: {analysis: 20, pool_roundtrip: 50},
};
const fixture = text => ({name: "undisclosed-fixture.json", mimeType: "application/json",
  buffer: Buffer.isBuffer(text) ? text : Buffer.from(text)});
const blocked = [];
const browser = await chromium.launch({channel: "chrome", headless: true});
try {
  for (const width of [390, 1440]) {
    const context = await browser.newContext({offline: true, viewport: {width, height: 900}});
    try {
      const page = await context.newPage();
      await page.addInitScript({content: axe});
      await page.clock.install({time: new Date("2026-11-29T12:00:00Z")});
      page.on("request", request => {
        if (/^https?:/i.test(request.url())) blocked.push(request.url());
      });
      await page.goto(viewer.href);
      const chooser = page.locator("#record");
      const status = page.getByRole("status");
      await page.keyboard.press("Tab");
      assert.equal(await chooser.evaluate(element => document.activeElement === element), true);
      assert.equal(await chooser.evaluate(element => getComputedStyle(element.nextElementSibling).outlineWidth), "3px");
      const dialog = page.waitForEvent("filechooser");
      await page.keyboard.press("Enter");
      await (await dialog).setFiles(fixture(JSON.stringify(valid)));
      await status.getByText("Research record loaded.").waitFor();
      assert.equal(await page.locator("#verdict").textContent(), "Likely scam");
      assert.deepEqual(await page.locator("#evidence tr td:first-child").allTextContents(), valid.evidence.map(row => row.id));
      assert.equal(await page.locator("#coverage tr").count(), 9);
      assert.equal(await page.getByText("Unavailable", {exact: true}).count() > 0, true);
      assert.equal(await page.locator("body").innerText().then(text => text.includes("undisclosed-fixture")), false);
      assert.equal(await page.locator("body").evaluate(node => node.scrollWidth <= window.innerWidth), true);
      const accessibility = await page.evaluate(() => window.axe.run());
      assert.deepEqual(accessibility.violations.map(item => item.id), []);
      assert.equal(accessibility.passes.some(item => item.id === "color-contrast"), true);

      const hostile = structuredClone(valid);
      hostile.evidence[0].counts["<img src=https://example.invalid/private>"] = 1;
      const fakeTier = structuredClone(valid);
      fakeTier.evidence[0].tier = ["likely"];
      for (const raw of [
        JSON.stringify(hostile),
        JSON.stringify(fakeTier),
        JSON.stringify(valid).replace('"level":"likely_scam"', '"level":"cant_judge","level":"likely_scam"'),
        JSON.stringify(valid).replace('"analysis":20', '"analysis":20.0'),
        Buffer.from([0xff, 0xfe]),
        " ".repeat(128 * 1024 + 1),
      ]) {
        await chooser.setInputFiles(fixture(raw));
        await status.getByText("The file is not a valid APK research record.").waitFor();
        assert.equal(await page.locator("#report").isVisible(), false);
        assert.equal(await page.locator("img").count(), 0);
      }
      const empty = {...valid, evidence: [], ranked_reason_ids: [], level: "cant_judge"};
      await chooser.setInputFiles(fixture(JSON.stringify(empty)));
      await status.getByText("Research record loaded.").waitFor();
      assert.equal(await page.getByText("No ranked reasons.").isVisible(), true);
      assert.equal(await page.getByText("No recorded evidence.").isVisible(), true);
      await page.clock.setFixedTime(new Date("2026-12-03T18:30:00Z"));
      await page.evaluate(() => window.dispatchEvent(new Event("focus")));
      assert.equal(await chooser.isDisabled(), true);
      assert.equal(await page.locator("#report").isVisible(), false);
      assert.equal(await page.locator("#coverage tr").count(), 0);
      await page.clock.setFixedTime(new Date("2026-12-05T18:29:59Z"));
      await page.evaluate(() => window.dispatchEvent(new Event("focus")));
      assert.equal(await chooser.isDisabled(), true);
      await page.clock.setFixedTime(new Date("2026-12-05T18:30:00Z"));
      await page.evaluate(() => window.dispatchEvent(new Event("focus")));
      assert.equal(await chooser.isEnabled(), true);
    } finally {
      await context.close();
    }
  }
  assert.deepEqual(blocked, []);
  console.log("APK research viewer emulation passed at mobile and desktop widths with zero axe violations or HTTP requests.");
} finally {
  await browser.close();
}
