import { afterEach, describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import AppBox from "../components/AppBox";
import WhyPanel from "../components/WhyPanel";
import { appFindingGroups, appFindingText, appWarningTag, APP_FINDING_HEADINGS } from "./appFindings";
import { NO_INPUTS, requestOf, clearChecked } from "./tabs";
import { uploadApk, type LoanAccess } from "../api";
import type { Evidence } from "../types/report";
import raw from "./__fixtures__/apk.json";
const file = () => new File(["synthetic only"], "synthetic.apk");
afterEach(() => vi.unstubAllGlobals());

describe("F1 optional answers and consent", () => {
  test.each(["questionnaire", "upload"] as const)("%s exposes independent optional questions and Telegram", (appMode) => {
    const inputs = { ...NO_INPUTS, appMode };
    const html = renderToStaticMarkup(<AppBox inputs={inputs} patch={() => {}} onSubmit={() => {}} />);
    for (const id of ["app-deposit", "app-advance-fee"]) {
      expect(html).toContain(`id="${id}"`);
      expect(html).not.toMatch(new RegExp(`<select id="${id}"[^>]*required`));
    }
    expect(html).toContain('value="telegram"');
    expect(html).toContain("Were you asked to deposit money to play, earn or withdraw?");
    expect(html).toContain("before receiving a loan?");
    if (appMode === "upload") {
      expect(html).toContain('type="checkbox"');
      expect(html).not.toMatch(/type="checkbox"[^>]*checked/);
      expect(html).toContain("Only the SHA-256 is sent to VirusTotal");
    } else expect(html).not.toContain('type="checkbox"');
  });
  test.each(["yes", "no", "not_sure"] as LoanAccess[])("%s answers are sent only to App questionnaire/upload", (answer) => {
    const inputs = { ...NO_INPUTS, appMode: "upload" as const, apkFile: file(), depositToPlay: answer, advanceFee: answer, hashLookup: true };
    expect(requestOf("app", inputs)).toEqual({ kind: "apk", deposit_to_play: answer, advance_fee: answer, hash_lookup: true });
    expect(requestOf("app", { ...inputs, appMode: "questionnaire", deliverySource: "telegram", context: "other" }))
      .toEqual({ kind: "apk", delivery_source: "telegram", context: "other", deposit_to_play: answer, advance_fee: answer });
    expect(requestOf("app", { ...inputs, appMode: "name", appName: "Example" })).toEqual({ kind: "app", text: "Example" });
    expect(requestOf("message", { ...inputs, sms: "Example" })).toEqual({ kind: "message", text: "Example" });
    expect(clearChecked("app", inputs).hashLookup).toBe(false);
  });
  test("blank answers stay omitted and hash consent is default off", () => {
    const inputs = { ...NO_INPUTS, appMode: "upload" as const, apkFile: file() };
    expect(requestOf("app", inputs)).toEqual({ kind: "apk" });
  });
  test("hash consent is metadata-only and a hash-sent report is narrowly accepted", async () => {
    const fixture = structuredClone(raw[0].report);
    fixture.details.facts.push({ key: "hash_reputation", label: "Optional hash reputation", value: "Reputation lookup not available",
      effect: "neutral", why: null, source: "VirusTotal file-hash report", status: "failed",
      sent: "Only the file SHA-256; never the file or answers." } as never);
    const fetcher = vi.fn(async (url: string, init: RequestInit) => {
      expect(url).toBe("/api/check?kind=apk");
      expect(JSON.parse(String((init.body as FormData).get("metadata")))).toEqual({
        declared_type: "apk", double_extension: false, hash_lookup: true,
      });
      return new Response(JSON.stringify(fixture));
    });
    vi.stubGlobal("fetch", fetcher);
    await expect(uploadApk(file(), { kind: "apk", hash_lookup: true })).resolves.toBeTruthy();
    expect(fetcher).toHaveBeenCalledOnce();
  });
});

describe("F1 grouped findings", () => {
  test("only the two repeated static disclaimers are removed from display copy", () => {
    expect(appFindingText("A declared capability. This is a warning sign, not proof of behaviour.")).toBe("A declared capability.");
    expect(appFindingText("A code clue. These static clues are warning signs, not proof of behaviour.")).toBe("A code clue.");
    expect(appFindingText("No transfer was observed. Source: static metadata.")).toBe("No transfer was observed. Source: static metadata.");
  });
  const finding = (id: string): Evidence => ({ id: "apps." + id, module: "apps", effect: "caution", title: id,
    detail: "A warning sign, not proof of behaviour.", source: null, quote: null, span: null, tag: "Synthetic", sent: null });
  const evidence = ["copycat", "sms", "no_launcher", "dex_telegram", "gambling_keywords", "delivery"].map(finding);
  test("all six groups preserve every finding in order", () => {
    expect(appFindingGroups([finding("permission_profile")])[0].title).toBe("Access requested");
    const groups = appFindingGroups(evidence);
    expect(groups.map((g) => g.title)).toEqual(APP_FINDING_HEADINGS);
    expect(groups.flatMap((g) => g.findings)).toEqual(evidence);
    const html = renderToStaticMarkup(<WhyPanel reasons={[]} targets={[]} pointable={[]} onPoint={() => {}} appEvidence={evidence} noun="app" />);
    for (const heading of APP_FINDING_HEADINGS) expect(html).toContain(heading);
    for (const e of evidence) expect(html).toContain(e.title);
    expect(html).not.toContain('href=');
  });
  test("permission flood appears under Access requested with its own tag", () => {
    const flood = { ...finding("permission_flood"), tag: "APK warning" };
    expect(appFindingGroups([flood])).toEqual([{ title: "Access requested", findings: [flood] }]);
    expect(appWarningTag(flood)).toBe("Very long permission list");
  });
  test("ordinary message reasons retain the original rendering", () => {
    const html = renderToStaticMarkup(<WhyPanel reasons={["Example reason"]} targets={[null]} pointable={[false]} onPoint={() => {}} />);
    expect(html).toContain("Example reason");
    expect(html).not.toContain("app-findings");
  });
});
