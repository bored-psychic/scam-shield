// B2a browser integration against synthetic B1a engine fixtures. No real backend E2E claim.
import assert from "node:assert/strict";
import { readFileSync, mkdirSync, mkdtempSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { isDeepStrictEqual } from "node:util";
import { chromium } from "playwright-core";
import { preview } from "vite";
import { openQuestionnaire, sampleRowHidden, sampleRowMatches } from "./sample-chips.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
export const APP_FIXTURES = JSON.parse(readFileSync(join(HERE, "../src/lib/__fixtures__/apps.json"), "utf8"));
export const APK_FIXTURES = JSON.parse(readFileSync(join(HERE, "../src/lib/__fixtures__/apk.json"), "utf8"));
export const APP_STATES = ["lookup", "questionnaire-empty", "questionnaire-ready", "lookup-pending", "questionnaire-pending", "miss", "rbi-unlisted-lending", "suspicious", "likely", "no-warning", "unknown", "upload", "error-422", "error-unavailable", "error-network", "apk-ready", "apk-invalid", "apk-pending", "apk-no-warning", "apk-suspicious", "apk-likely", "apk-unreadable", "apk-rejected", "apk-gambling", "apk-hidden", "apk-packed", "apk-code", "apk-options", "apk-details",
  // Separate audit states open each Lab tab and exercise a longer permission list.
  "apk-no-code", "apk-fallback", "apk-no-code-cant-judge", "apk-read", "apk-permissions", "apk-about", "apk-many-permissions", "apk-brand-mismatch", ...APK_FIXTURES.map(({ label }) => `${label}-lab-open`)];
// Alternate tab states reuse readable fixtures. The many-permission state adds synthetic permission lines.
const APK_TAB_STATES = { "apk-read": ["What was read", "apk-hidden"], "apk-permissions": [/^Permissions \(\d+\)$/, "apk-likely"], "apk-about": ["About this check", "apk-hidden"] };
export function apkFixture(state) {
  const label = APK_TAB_STATES[state]?.[1] ?? (state === "apk-many-permissions" ? "apk-likely" : state.replace(/-lab-open$/, ""));
  const fixture = APK_FIXTURES.find((f) => f.label === label) ?? APK_FIXTURES[0];
  if (state !== "apk-many-permissions") return fixture;
  const value = ["READ_CONTACTS", "READ_SMS", "CAMERA", "INTERNET", "WAKE_LOCK", "VIBRATE"].map((p) => "android.permission." + p).join("\n");
  return { ...fixture, report: { ...fixture.report, details: { ...fixture.report.details,
    facts: fixture.report.details.facts.map((f) => f.key === "permissions" ? { ...f, value } : f) } } };
}

export async function openResultTile(page, title) {
  await page.getByRole("button", { name: `Open ${title}`, exact: true }).press("Enter");
  const dialog = page.getByRole("dialog", { name: title, exact: true });
  await dialog.waitFor();
  return dialog;
}

// An App file result has no tile dialog. Its evidence sits in the Lab disclosure.
const openAppDetails = async (page, report) => report.details?.title === "App file"
  ? page.locator(".rv-apk") : openResultTile(page, report.details?.title ?? "App details");

export async function appState(page, state) {
  const posts = [];
  if (state.startsWith("apk-")) {
    const fixture = apkFixture(state);
    await page.route("**/api/check?kind=apk", async (r) => {
      posts.push(r.request().postData());
      if (state === "apk-pending") return;
      if (state === "apk-rejected") return r.fulfill({ status: 422, json: { detail: "UNTRUSTED" } });
      return r.fulfill({ json: fixture.report });
    });
    await page.click("#tab-app");
    await page.getByRole("button", { name: "App file", exact: true }).click();
    await page.setInputFiles("#apk-upload", { name: "example.apk", mimeType: "application/octet-stream", buffer: state === "apk-invalid" ? Buffer.alloc(0) : Buffer.from("synthetic bytes only") });
    await page.locator(".app-extra > summary").click();
    await page.selectOption("#app-loan", "yes");
    await page.selectOption("#app-deposit", "not_sure");
    await page.selectOption("#app-advance-fee", "no");
    if (["apk-ready", "apk-invalid", "apk-options"].includes(state)) {
      if (state !== "apk-options") await page.locator(".app-extra > summary").click();
      return posts;
    }
    await page.locator("button.go").click();
    await page.waitForSelector(state === "apk-pending" ? ".steps" : state === "apk-rejected" ? 'section[role="alert"]' : ".result .vline");
    if (state === "apk-details" || state.endsWith("-lab-open") || APK_TAB_STATES[state]) {
      await page.getByRole("button", { name: "Full technical report", exact: true }).click();
      if (state === "apk-details") await page.locator(".app-technical > summary").click();
      if (APK_TAB_STATES[state]) await page.getByRole("tab", { name: APK_TAB_STATES[state][0] }).click();
    }
    return posts;
  }
  const f = APP_FIXTURES.find((f) => f.label === state) ?? APP_FIXTURES[0];
  await page.route("**/api/check", async (r) => {
    posts.push(r.request().postDataJSON());
    if (state.endsWith("pending")) return; // held until the context closes, never a fabricated result
    if (state === "error-network") return r.abort("failed");
    if (state.startsWith("error-")) return r.fulfill({ status: state === "error-422" ? 422 : 503, json: { detail: "UNTRUSTED_SYNTHETIC_DETAIL" } });
    return r.fulfill({ json: f.report });
  });
  await page.click("#tab-app");
  if (state.startsWith("questionnaire") || ["suspicious", "likely", "no-warning", "unknown"].includes(state)) {
    await openQuestionnaire(page);   // D37: the removed APK chip's answers (test-local), reached through the lookup-miss route
    await page.selectOption("#app-source", "");
    await page.selectOption("#app-context", "");
    await page.fill("#app-file", "");
    if (state === "questionnaire-empty") return posts;
    await page.selectOption("#app-source", f.request.delivery_source ?? "whatsapp");
    await page.selectOption("#app-context", f.request.context ?? "other");
    if (f.request.file_name) await page.fill("#app-file", f.request.file_name);
    if (state === "questionnaire-ready") return posts;
  } else {
    if (state === "lookup") return posts;
    await page.fill("#app-name", "com.example.synthetic");
  }
  await page.locator("button.go").click();
  if (state.endsWith("pending")) { await page.waitForSelector(".steps"); return posts; }
  if (state.startsWith("error-")) { await page.waitForSelector('section[role="alert"]'); return posts; }
  await page.waitForSelector(".result .vline");
  if (state === "upload") {
    await page.getByRole("button", { name: "Upload the file", exact: true }).click();
    await page.getByRole("heading", { name: "Analyse an APK file", exact: true }).waitFor();
  }
  return posts;
}

async function checkBriefAndLab(page, state, report, width, ok) {
  const root = page.locator(".rv-apk");
  const sideBySide = async (left, right) => {
    const a = await root.locator(left).boundingBox(), b = await root.locator(right).boundingBox();
    return a.x + a.width <= b.x + 1 && a.y < b.y + b.height && b.y < a.y + a.height;
  };
  ok(await sideBySide(".apk-verdict", ".apk-identity") === (width >= 1024), `${state}: responsive Brief columns`);
  const warning = report.level === "suspicious" || report.level === "likely_scam";
  ok(await root.locator(".apk-help").isVisible() === warning, `${state}: warning verdicts show helpline`);
  if (warning) {
    ok(await sideBySide(".apk-steps", ".apk-help") === (width >= 1024), `${state}: responsive advice columns`);
    ok(await root.getByRole("link", { name: "Call 1930" }).getAttribute("href") === "tel:1930", `${state}: official call link`);
    ok(await root.getByRole("link", { name: "cybercrime.gov.in" }).getAttribute("href") === "https://cybercrime.gov.in", `${state}: official portal link`);
  }
  const checkControls = async () => {
    const issues = await root.evaluate((r) => [...r.querySelectorAll("*")].filter((e) => e.checkVisibility())
      .flatMap((e) => {
        const text = [...e.childNodes].some((n) => n.nodeType === Node.TEXT_NODE && n.textContent.trim());
        const smallText = text && parseFloat(getComputedStyle(e).fontSize) < 14;
        const { width, height } = e.getBoundingClientRect();
        const smallTarget = e.matches("button, a, summary") && (width < 44 || height < 44);
        return smallText || smallTarget ? [`${e.tagName}.${e.className}: ${smallText ? getComputedStyle(e).fontSize : width + "×" + height}`] : [];
      }));
    ok(issues.length === 0, `${state}: at least 14 px text and 44 px targets (${issues.join(", ")})`);
  };
  await checkControls();
  const toggle = root.getByRole("button", { name: "Full technical report", exact: true });
  const lab = root.locator(`[id="${await toggle.getAttribute("aria-controls")}"]`);
  const initiallyOpen = state === "apk-details" || state.endsWith("-lab-open") || Boolean(APK_TAB_STATES[state]);
  ok(await toggle.getAttribute("aria-expanded") === String(initiallyOpen), `${state}: correct Lab state`);
  ok(await lab.isVisible() === initiallyOpen, `${state}: aria-controls names the Lab panel`);
  if (!initiallyOpen) {
    ok(await root.locator("h1").evaluate((e) => e === document.activeElement), `${state}: verdict h1 receives focus on arrival`);
    await toggle.press("Enter");
  }
  ok(await toggle.getAttribute("aria-expanded") === "true" && await lab.isVisible(), `${state}: opening shows Lab`);
  const tabs = lab.getByRole("tab"), count = await tabs.count();
  ok(count === (report.details.facts.some((f) => f.key === "permissions") ? 4 : 2), `${state}: four tabs, or two for an unread file`);
  ok(await lab.getByRole("tablist").count() === 1, `${state}: one tablist`);
  const panelsOk = await lab.evaluate((r) => [...r.querySelectorAll('[role="tab"]')].every((t) => {
    const p = document.getElementById(t.getAttribute("aria-controls"));
    return p?.getAttribute("role") === "tabpanel" && p.getAttribute("aria-labelledby") === t.id && p.hidden === (t.getAttribute("aria-selected") !== "true");
  }));
  ok(panelsOk, `${state}: each tab controls its panel; only the selected panel shows`);
  const selected = () => lab.locator('[role="tab"][aria-selected="true"]');
  const originalTab = await selected().getAttribute("id");
  await tabs.first().click();
  await checkControls();

  if (["apk-suspicious", "apk-many-permissions"].includes(state)) {
    const focused = () => page.evaluate(() => document.activeElement?.getAttribute("role") === "tab" ? document.activeElement.textContent : null);
    await tabs.first().focus();
    const names = await tabs.allInnerTexts();
    await page.keyboard.press("ArrowRight"); ok(await selected().innerText() === names[1] && await focused() === names[1], `${state}: ArrowRight`);
    ok(await page.evaluate(() => { const s = getComputedStyle(document.activeElement); return s.outlineStyle !== "none" && parseFloat(s.outlineWidth) >= 2; }), `${state}: visible focus on the tab`);
    await page.keyboard.press("End"); ok(await selected().innerText() === names.at(-1) && await focused() === names.at(-1), `${state}: End`);
    await page.keyboard.press("ArrowRight"); ok(await selected().innerText() === names[0], `${state}: ArrowRight wraps`);
    await page.keyboard.press("ArrowLeft"); ok(await selected().innerText() === names.at(-1), `${state}: ArrowLeft wraps`);
    await page.keyboard.press("Home"); ok(await selected().innerText() === names[0] && await focused() === names[0], `${state}: Home`);
    await page.keyboard.press("Tab");
    ok(await page.evaluate(() => document.activeElement?.getAttribute("role") === "tabpanel" && !document.activeElement.hidden), `${state}: Tab moves into the visible panel`);
  }

  const visibleKeys = [];
  for (const t of await tabs.all()) {
    await t.click();
    const panel = lab.getByRole("tabpanel");
    const disclosure = panel.locator(".app-technical");
    if (await disclosure.count() && await disclosure.getAttribute("open") === null) await disclosure.locator("summary").click();
    visibleKeys.push(...await panel.locator("[data-fact-key]").evaluateAll(rows =>
      rows.filter(e => e.checkVisibility()).map(e => e.dataset.factKey)));
  }
  ok(isDeepStrictEqual(visibleKeys.sort(), report.details.facts.map(f => f.key).sort()), `${state}: all Lab fact keys are displayed exactly once`);
  if (state === "apk-many-permissions") {
    await lab.getByRole("tab", { name: "Permissions (6)" }).press("Enter");
    const lines = report.details.facts.find(f => f.key === "permissions").value.split("\n");
    ok(isDeepStrictEqual(await lab.getByRole("tabpanel").locator("li").allTextContents(), lines), "all six permissions in report order");
    ok(await root.locator(".apk-stats dd").nth(1).textContent() === "6", "the Brief counts all six permissions");
  }
  await lab.locator(`[id="${originalTab}"]`).click();
  if (!initiallyOpen) {
    await toggle.press("Space");
    ok(await toggle.getAttribute("aria-expanded") === "false" && !await lab.isVisible(), `${state}: closing hides Lab`);
    await toggle.press("Enter");
  }
}

async function run() {
  const output = process.env.SHIELD_APP_ARTIFACTS ?? mkdtempSync("/private/tmp/scam-shield-app-browser-");
  mkdirSync(output, { recursive: true });
  const variantShots = process.env.SHIELD_APK_SHOTS;
  const apkOnly = process.env.SHIELD_APK_ONLY === "1";
  const states = apkOnly ? APP_STATES.filter(state => state.startsWith("apk-")) : APP_STATES;
  if (variantShots) mkdirSync(variantShots, { recursive: true });
  const port = 4183, origin = `http://127.0.0.1:${port}`;
  const server = await preview({ root: join(HERE, ".."), preview: { host: "127.0.0.1", port, strictPort: true }, logLevel: "silent" });
  let browser, checks = 0;
  const screenshots = [];
  const ok = (condition, label) => { assert.ok(condition, label); checks++; };
  try {
    browser = await chromium.launch({ channel: "chrome", headless: true });
    for (const theme of ["dark", "light"]) for (const [width, height] of [[1440, 1150], [390, 844]]) {
      for (const state of states) {
        const ctx = await browser.newContext({ viewport: { width, height }, colorScheme: theme, reducedMotion: "reduce" });
        try {
          let external = 0, files = 0;
          await ctx.route((u) => u.origin !== origin, (r) => { external++; return r.abort(); });
          const page = await ctx.newPage();
          page.on("filechooser", () => files++);
          await page.goto(origin);
          const posts = await appState(page, state);
          await page.evaluate(() => document.fonts.ready);
          await page.waitForTimeout(180);
          ok(await page.evaluate(() => document.documentElement.dataset.theme) === theme, `${state} theme`);
          ok(await page.locator('input[type="file"]').count() === (["upload", "apk-ready", "apk-invalid", "apk-options"].includes(state) ? 1 : 0) && files === 0, `${state}: picker only in upload mode`);
          ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), `${state}: no horizontal overflow`);
          ok(external === 0, `${state}: no external requests`);
          ok(await page.evaluate(() => !location.search && !location.hash && sessionStorage.length === 0 && Object.keys(localStorage).every((k) => k === "scam-shield-theme")), `${state}: inputs absent from storage and URL`);
          if (["lookup", "questionnaire-empty", "questionnaire-ready"].includes(state)) ok(posts.length === 0, `${state}: no automatic submission`);
          if (state === "questionnaire-empty") {
            ok(await page.locator('#app-source option[value="telegram"]').count() === 1, "Telegram is available");
            for (const id of ["app-deposit", "app-advance-fee"])
              ok(!(await page.locator('#' + id).getAttribute('required')), id + " is optional");
            ok(await page.locator("button.go").isDisabled(), "both unanswered disables submit");
            await page.selectOption("#app-source", "unknown");
            ok(await page.locator("button.go").isDisabled(), "purpose still required");
            await page.selectOption("#app-context", "unknown");
            ok(await page.locator("button.go").isEnabled(), "explicit unknown enables submit without filename");
            await page.selectOption("#app-source", "");
            ok(await page.locator("button.go").isDisabled(), "source still required");
            await page.selectOption("#app-context", "");
          }
          if (state.endsWith("pending")) ok((await page.locator(".steps").innerText()).includes(state === "lookup-pending" ? "Checking RBI's directory" : state === "apk-pending" ? "Analysing without installing or running" : "Checking the supplied answers"), "mode-specific progress");
          if (state === "miss") {
            const dialog = await openAppDetails(page, APP_FIXTURES[0].report);
            ok((await dialog.locator(".g-why").innerText()).includes("RBI's directory not checked"), "RBI status copy");
            await dialog.getByRole("button", { name: "Close", exact: true }).click();
            ok(await page.getByRole("button", { name: "Upload the file", exact: true }).count() === 1, "upload internal action");
            await page.getByRole("button", { name: "Answer the questionnaire", exact: true }).click();
            ok(await page.locator("#app-source").evaluate((e) => e === document.activeElement), "questionnaire destination focused");
            await page.selectOption("#app-source", "whatsapp"); await page.selectOption("#app-context", "job");
            await page.getByRole("button", { name: "Look up an app", exact: true }).click();
            ok(await page.inputValue("#app-name") === "com.example.synthetic", "lookup draft retained");
            await page.locator("button.go").click(); await page.waitForSelector(".vline");
            await page.getByRole("button", { name: "Answer the questionnaire", exact: true }).click();
            ok(await page.inputValue("#app-source") === "whatsapp" && await page.inputValue("#app-context") === "job", "questionnaire draft retained");
            // Restore the actual miss for its screenshot through a fresh explicit lookup.
            await page.getByRole("button", { name: "Look up an app", exact: true }).click(); await page.locator("button.go").click(); await page.waitForSelector(".vline");
          }
          if (state === "rbi-unlisted-lending") {   // D38: a loan-app lookup found nowhere in RBI's directory
            const fixture = APP_FIXTURES.find((f) => f.label === state), text = await page.locator(".result").innerText();
            ok(fixture.report.level === "likely_scam" && text.includes("Likely scam"), "D38: Likely scam");
            ok((await page.locator(".vline").innerText()).trim() === "This loan app was not found in RBI's directory of digital lending apps.", "D38: RBI headline");
            for (const line of fixture.report.reasons) ok(text.includes(line), "D38: backend reason");
            ok(text.includes(fixture.report.evidence[0].detail), "D38: the reason's detail under it");
            ok(await page.getByRole("button", { name: "Answer the questionnaire", exact: true }).count() === 0, "D38: no questionnaire button");
            ok(!/\bfake\b|illegal|\bsafe\b/i.test(text), "D38: no fake / illegal / safe wording");
            const dialog = await openAppDetails(page, fixture.report);
            ok((await dialog.innerText()).includes("Your rights under RBI's Digital Lending Directions, 2025"), "D38: lending rights");
            await dialog.getByRole("button", { name: "Close", exact: true }).click();
          }
          if (["suspicious", "likely", "no-warning", "unknown"].includes(state)) {
            const fixture = APP_FIXTURES.find((f) => f.label === state);
            ok(JSON.stringify(posts[0]) === JSON.stringify(fixture.request), `${state}: exact request`);
            const dialog = await openAppDetails(page, fixture.report);
            const text = await page.locator(".result").innerText();
            ok((await dialog.innerText()).includes(fixture.report.details.note), `${state}: full backend limitation`);
            for (const line of fixture.report.reasons) ok(text.includes(line), `${state}: backend reason`);
            ok(await page.locator(".meter, .g-msg, .routed, .g-links").count() === 0, `${state}: no meter/message/link expansion`);
            ok(!/official app.s signature|file is read|verified official/i.test(text), `${state}: no unsupported claim`);
          }
          if (state === "upload") {
            ok(posts.length === 1, "upload navigation makes no request");
            ok(await page.locator("#apk-choose").evaluate((e) => e === document.activeElement), "upload picker focused");
            ok(await page.getByRole("button", { name: "Look up an app", exact: true }).count() === 1, "upload way back");
            ok(await page.locator(".app-mode").count() === 2 && await page.getByRole("button", { name: "How did you get it?", exact: true }).count() === 0, "only lookup and file tabs remain");
          }
          if (state.startsWith("error-")) {
            const text = await page.locator('[role="alert"]').innerText();
            ok(!text.includes("UNTRUSTED") && !text.includes("TypeError"), "fixed error copy");
            ok(await page.locator('[role="alert"] h2').evaluate((e) => e === document.activeElement), "error focus");
          }
          if (state.startsWith("apk-")) {
            if (["apk-ready", "apk-invalid", "apk-options"].includes(state)) {
              ok(posts.length === 0, "file selection never submits automatically");
              ok(await page.locator("button.go").isEnabled() === (["apk-ready", "apk-options"].includes(state)), "only accepted selection enables upload");
            } else {
              ok(posts.length === 1 && posts[0].includes('name="apk"') && posts[0].includes('"loan_access":"yes"'), "APK multipart includes file and loan answer");
              if (state === "apk-rejected") ok(!(await page.locator('[role="alert"]').innerText()).includes("UNTRUSTED"), "rejection uses fixed copy");
              else if (state !== "apk-pending") {
                const fixture = apkFixture(state);
                const isFileReport = fixture.report.details?.title === "App file";
                const dialog = await openAppDetails(page, fixture.report);
                const screenshotLabel = state.replace(/-lab-open$/, "");
                if (variantShots && ["apk-hidden", "apk-no-warning", "apk-packed"].includes(screenshotLabel)) {
                  await page.evaluate(() => window.scrollTo(0, 0));
                  const labState = state.endsWith("-lab-open") ? "open" : "closed";
                  const path = join(variantShots, `${screenshotLabel}-${width}-${theme}-lab-${labState}.png`);
                  await page.screenshot({ path, fullPage: true });
                }
                if (isFileReport) {
                  await checkBriefAndLab(page, state, fixture.report, width, ok);
                  await dialog.getByRole("tab", { name: "What it shows" }).click();
                }
                const text = await page.locator(".result").innerText();
                for (const reason of fixture.report.reasons) ok(text.includes(reason), "APK reason displayed");
                const { reasons, evidence } = fixture.report;
                const selected = evidence.filter(e => reasons.includes(e.title));
                const warningCount = selected.filter(e => e.effect === "danger" || e.effect === "caution").length;
                const advice = await dialog.locator(".steplist").allTextContents();
                for (const line of fixture.report.advice) ok(advice.some(steps => steps.includes(line)), "APK advice line displayed");
                ok((await dialog.getByText("The file is analysed without installing or running it and is not kept.", { exact: false }).count()) === 1, "APK privacy line appears once");
                const warnings = await dialog.getByText(/^\d+ warning signs?$/).allTextContents();
                const rowTitles = (section) => dialog.locator(`section[aria-label="${section}"] .reason`)
                  .evaluateAll(rows => rows.map(row => {
                    const title = row.querySelector(":scope > span:nth-child(2)")?.firstChild;
                    return title?.nodeType === Node.TEXT_NODE ? title.textContent : null;
                  }));
                ok(isDeepStrictEqual(warnings, warningCount ? [`${warningCount} warning sign${warningCount === 1 ? "" : "s"}`] : []),
                  "APK warning count matches the selected warning evidence");
                ok(isDeepStrictEqual(await rowTitles("Why"), reasons), "APK Why matches the exact reason titles and order");
                ok(isDeepStrictEqual((await rowTitles("Why")).concat(await rowTitles("Other observations")).sort(), evidence.map(e => e.title).sort()),
                  "each evidence title appears once in the Lab");
                ok(isDeepStrictEqual(await rowTitles("Other observations"), evidence.filter(e => !selected.includes(e)).map(e => e.title)),
                  "Other observations matches the exact remaining titles and order");
                if (fixture.report.details?.title === "App file") {
                  ok(await page.getByText("These are static clues from the file, not proof of how the app behaves.", { exact: true }).count() === 1, "APK static limitation appears once");
                  ok(!text.includes("This is a warning sign, not proof of behaviour.") && !text.includes("These static clues are warning signs, not proof of behaviour."), "APK findings omit repeated disclaimers");
                }
                ok(!text.includes("No file was analysed."), "file result never claims answer-only check");
                ok(await page.locator(".meter").count() === 0, "no fabricated numeric score");
                if (!isFileReport && state !== "apk-details") await dialog.getByRole("button", { name: "Close", exact: true }).click();
                if (state === "apk-brand-mismatch") {
                  const warning = evidence.find((item) => item.id === "apps.brand_package_mismatch");
                  const why = page.locator('section[aria-label="Why"]');
                  ok(fixture.report.level === "likely_scam" && (await why.innerText()).includes(warning.detail), "brand mismatch detail in Why");
                  ok(await page.getByText("Impersonation signs", { exact: true }).count() === 1, "brand mismatch category");
                  await page.getByRole("tab", { name: "What was read", exact: true }).click();
                  ok(await page.getByText("Completed. The comparison covers selected bank, payment and lending app names.", { exact: true }).isVisible(), "brand comparison coverage");
                }
              }
            }
          }
          const path = join(output, `app-${state}-${theme}-${width}.png`);
          await page.screenshot({ path, fullPage: true }); screenshots.push({ state, theme, width, path, integration: "mocked API, synthetic B1a fixture" });
          console.log(`ok ${theme} ${width}px ${state}`);
        } finally { await ctx.close(); }
      }
    }
    // Keyboard, sample, submitted-link handling and an explicitly held pending response.
    if (!apkOnly) {
      const ctx = await browser.newContext({ reducedMotion: "reduce" });
      try {
        let external = 0, posts = 0;
        await ctx.route((u) => u.origin !== origin, (r) => { external++; return r.abort(); });
        const page = await ctx.newPage(); await page.goto(origin);
        await page.route("**/api/check", (r) => { posts++; return r.fulfill({ json: APP_FIXTURES[0].report }); });
        await page.click("#tab-app");
        await openQuestionnaire(page);   // D37: was the "Challan APK on WhatsApp" chip; same answers, test-local
        ok(posts === 0 && await sampleRowMatches(page, "app", "sms", { appMode: "questionnaire" }) && await sampleRowHidden(page) && await page.locator("#tab-app").getAttribute("aria-selected") === "true" && await page.inputValue("#app-source") === "whatsapp" && await page.inputValue("#app-context") === "bill", "sample fills only, both answers");
        await page.getByRole("button", { name: "Look up an app", exact: true }).focus(); await page.keyboard.press("Enter");
        // The file tab immediately precedes the lookup input in keyboard order.
        await page.waitForFunction(() => document.activeElement?.id === "app-name");
        await page.keyboard.press("Shift+Tab");
        ok(await page.getByRole("button", { name: "App file", exact: true }).evaluate((e) => e === document.activeElement), "keyboard reaches file tab");
        await page.keyboard.press("Enter");
        ok(await page.locator("#apk-choose").evaluate((e) => e === document.activeElement), "keyboard mode switch focuses picker");
        await page.locator(".app-extra > summary").focus(); await page.keyboard.press("Enter"); await page.keyboard.press("Tab");
        ok(await page.locator("#app-source").evaluate((e) => e === document.activeElement), "optional source remains keyboard accessible");
        ok(posts === 0, "keyboard mode switching does not submit");
        const ring = await page.locator("#app-source").evaluate((e) => { const s = getComputedStyle(e); return s.outlineStyle !== "none" && parseFloat(s.outlineWidth) >= 2; });
        ok(ring, "immediate visible focus");
        await page.getByRole("button", { name: "Look up an app", exact: true }).click();
        await page.fill("#app-name", "https://example.invalid/synthetic-submitted-link"); await page.locator("button.go").click(); await page.waitForSelector(".vline");
        ok(posts === 1 && external === 0, "submitted link never fetched, one POST only");
        await page.getByRole("button", { name: "Upload the file", exact: true }).click();
        await page.locator(".app-extra > summary").click();
        ok(await page.inputValue("#app-source") === "whatsapp" && await page.inputValue("#app-context") === "bill", "upload retains optional answers");
        await page.getByRole("button", { name: "Look up an app", exact: true }).click(); await page.locator("button.go").click(); await page.waitForSelector(".vline");
        await page.getByRole("button", { name: "Answer the questionnaire", exact: true }).click();
        await page.fill("#app-file", "x".repeat(256)); ok(await page.locator("button.go").isDisabled(), "long filename disabled");
        await page.getByRole("button", { name: "Look up an app", exact: true }).click(); await page.fill("#app-name", "x".repeat(513)); ok(await page.locator("button.go").isDisabled(), "long lookup disabled");
        // A held response stays on Checking until the backend answers. The run-id guard in App.tsx is reviewed separately; this is not a stale-response race test.
        await page.fill("#app-name", "Example");
        let firstRoute;
        await page.route("**/api/check", (r) => { firstRoute = r; });
        await page.locator("button.go").click(); await page.waitForSelector(".steps");
        await firstRoute.fulfill({ json: { ...APP_FIXTURES[0].report, pending: [], reasons: ["Not in our list yet"] } });
        await page.waitForSelector(".vline");
        await page.getByRole("button", { name: "Answer the questionnaire", exact: true }).click();
        ok(await page.locator("#app-source").count() === 1, "completed result navigation remains stable");
      } finally { await ctx.close(); }
    }
    writeFileSync(join(output, "screenshots.json"), JSON.stringify(screenshots, null, 2));
    console.log(`${checks} App assertions passed; ${screenshots.length} actual App screenshots in ${output}`);
  } finally { await browser?.close(); await new Promise((r) => server.httpServer.close(r)); }
}
if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) await run();
