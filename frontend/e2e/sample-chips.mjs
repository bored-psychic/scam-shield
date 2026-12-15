import { readFileSync } from "node:fs";

const { chips } = JSON.parse(readFileSync(new URL("../src/lib/__fixtures__/samples_by_level.json", import.meta.url), "utf8"));
export const sampleTabs = ["message", "link", "payment", "app"];
// D37: the SMS / Email tab shows the chips of the selected kind only; the page starts on SMS.
// Payment: "type" shows the non-QR chips, "qr" only the QR chips. App: "name" shows the lookup chips, any file mode none. Defaults are the modes a fresh page opens in.
export const samplesFor = (tab, kind = "sms", mode = {}) => chips.filter((chip) => chip.tab === tab &&
  (tab === "message" ? chip.message_kind === kind
    : tab === "payment" ? (chip.request.kind === "qr") === ((mode.payMode ?? "type") === "qr")
    : tab === "app" ? (mode.appMode ?? "name") === "name" && chip.request.kind === "app" : true));
export const sampleById = (id) => {
  const chip = chips.find((entry) => entry.id === id);
  if (!chip) throw new Error(`Missing audited sample: ${id}`);
  return chip;
};
export const sampleButton = (page, id) => page.locator(".ex").getByRole("button", { name: sampleById(id).label, exact: true });
export const sampleLabels = async (page) => (await page.locator(".ex button").allTextContents()).map((label) => label.trim());
export const sampleRowMatches = async (page, tab, kind = "sms", mode = {}) =>
  JSON.stringify(await sampleLabels(page)) === JSON.stringify(samplesFor(tab, kind, mode).map((chip) => chip.label));
export const sampleRowHidden = async (page) => (await page.locator(".ex").count()) === 0;

// D37 removed the three APK chips. The browser checks that used "Challan APK on WhatsApp" keep its answers as this test-local fixture
// (docs/demo/samples_by_level_v2.json, app_likely_scam) and reach the answer-only form by its own follow-up route: an app lookup that the
// API answers "Not in our list yet", then "Answer the questionnaire". The lookup is answered by this helper's own stub (the "miss" report of
// src/lib/__fixtures__/apps.json), registered last so it runs before the caller's routes, and removed before the answers are filled in:
// the caller's request counts never see it.
export const APK_CHALLAN = { kind: "apk", delivery_source: "whatsapp", context: "bill", file_name: "RTO Challan Details.apk" };
const MISS = JSON.parse(readFileSync(new URL("../src/lib/__fixtures__/apps.json", import.meta.url), "utf8")).find((f) => f.label === "miss").report;
export async function openQuestionnaire(page, answers = APK_CHALLAN) {
  const stub = (route) => route.fulfill({ json: MISS });
  await page.route("**/api/check", stub);
  try {
    await page.click("#tab-app");
    await page.getByRole("button", { name: "Look up an app", exact: true }).click();
    await page.fill("#app-name", "Synthetic questionnaire route");
    await page.locator("button.go").click();
    await page.getByRole("button", { name: "Answer the questionnaire", exact: true }).click();
    await page.waitForSelector("#app-source");
  } finally {
    await page.unroute("**/api/check", stub);
  }
  await page.selectOption("#app-source", answers.delivery_source);
  await page.selectOption("#app-context", answers.context);
  await page.fill("#app-file", answers.file_name);
}
