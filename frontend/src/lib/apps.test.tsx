import { rbiNote, rbiReasons } from "./rbiLookup";
import { afterEach, describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import AppBox from "../components/AppBox";
import Checking from "../components/Checking";
import Result from "../components/Result";
import { appFailureText, APP_ANSWERS_ERROR, APP_LOOKUP_ERROR, check, CheckError, type AppContext, type CheckRequest, type DeliverySource } from "../api";
import { NO_INPUTS, requestOf, sampleOf, SAMPLES, type AuditChip, type Inputs } from "./tabs";

// The removed app_likely_scam chip (docs/demo/samples_by_level_v2.json), test-local since D37.
const APK_CHALLAN_CHIP: AuditChip = { id: "app_likely_scam", tab: "app", label: "Challan APK on WhatsApp", screenshot_fixture: null,
  request: { kind: "apk", delivery_source: "whatsapp", context: "bill", file_name: "RTO Challan Details.apk" } };
import { INPUT_SUMMARY } from "./levels";
import type { Report } from "../types/report";
import raw from "./__fixtures__/apps.json";

vi.mock("../components/Tip", () => ({ default: () => null }));
const fixtures = raw as unknown as { label: string; request: CheckRequest; report: Report }[];
const i = (set: Partial<Inputs> = {}): Inputs => ({ ...NO_INPUTS, ...set });
const answers = (set: Partial<Inputs> = {}) => i({ appMode: "questionnaire", deliverySource: "whatsapp", context: "other", ...set });
const box = (set: Partial<Inputs> = {}) => renderToStaticMarkup(<AppBox inputs={i(set)} patch={() => {}} onSubmit={() => {}} />);
const page = (r: Report, text = "") => renderToStaticMarkup(<Result report={r} text={text} tab="app" noun="app" onAgain={() => {}} onAppNavigate={() => {}} />);
const plain = (html: string) => html.replace(/<[^>]+>/g, "");
afterEach(() => vi.unstubAllGlobals());

describe("B2a request contract", () => {
  test("all accepted source and purpose values remain independent in request construction", () => {
    const sources: DeliverySource[] = ["play_store", "message", "whatsapp", "telegram", "external_link", "website", "unknown"];
    const purposes: AppContext[] = ["invite", "bill", "kyc", "parcel", "reward", "job", "other", "website", "unknown"];
    for (const deliverySource of sources) for (const context of purposes)
      expect(requestOf("app", answers({ deliverySource, context }))).toEqual({ kind: "apk", delivery_source: deliverySource, context });
  });
  test("lookup sends only kind and trimmed text, despite questionnaire drafts", async () => {
    const req = requestOf("app", answers({ appMode: "name", appName: " com.example.synthetic ", fileName: "Example.apk" }));
    expect(req).toEqual({ kind: "app", text: "com.example.synthetic" });
    const fetcher = vi.fn(async () => new Response(JSON.stringify(fixtures[0].report)));
    vi.stubGlobal("fetch", fetcher);
    await check(req!, { live: true, expand: ["https://example.invalid/synthetic"] });
    expect(fetcher).toHaveBeenCalledOnce();
    expect(fetcher.mock.calls[0]).toBeDefined();
    const [url, init] = fetcher.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("/api/check");
    expect(JSON.parse(String(init.body))).toEqual(req);
  });
  test("both answers and file_name reach POST, with no legacy text alias", async () => {
    const req = requestOf("app", answers({ context: "kyc", fileName: " Example KYC.apk " }));
    const want = { kind: "apk", delivery_source: "whatsapp", context: "kyc", file_name: "Example KYC.apk" };
    expect(req).toEqual(want);
    const fetcher = vi.fn(async (_url: string, init: RequestInit) => {
      expect(JSON.parse(String(init.body))).toEqual(want);
      return new Response(JSON.stringify(fixtures.find((f) => f.label === "likely")!.report));
    });
    vi.stubGlobal("fetch", fetcher);
    expect((await check(req!)).level).toBe("likely_scam");
    expect(fetcher).toHaveBeenCalledOnce();
  });
  test("an absent or blank optional filename is omitted, never null", () => {
    for (const fileName of ["", "   "]) expect(requestOf("app", answers({ fileName }))).toEqual({ kind: "apk", delivery_source: "whatsapp", context: "other" });
  });
  test("explicit unknown answers are valid; each unanswered question blocks submission", () => {
    expect(requestOf("app", answers({ deliverySource: "unknown", context: "unknown" }))).toEqual({ kind: "apk", delivery_source: "unknown", context: "unknown" });
    for (const set of [{ deliverySource: "" }, { context: "" }, { deliverySource: "", context: "" }] as Partial<Inputs>[]) {
      expect(requestOf("app", answers(set))).toBeNull();
      expect(box(answers(set))).toMatch(/type="submit" disabled=""/);
    }
    expect(box(answers({ deliverySource: "unknown", context: "unknown" }))).not.toMatch(/type="submit" disabled/);
  });
  test("lookup rejects blank and over 512; filename rejects over 255, with visible errors", () => {
    for (const appName of [" ", "x".repeat(513)]) expect(requestOf("app", i({ appName }))).toBeNull();
    expect(requestOf("app", i({ appName: "x".repeat(512) }))).not.toBeNull();
    expect(requestOf("app", answers({ fileName: "x".repeat(256) }))).toBeNull();
    expect(requestOf("app", answers({ fileName: "x".repeat(255) }))).not.toBeNull();
    expect(box({ appName: "x".repeat(513) })).toContain(APP_LOOKUP_ERROR);
    expect(box(answers({ fileName: "x".repeat(256) }))).toContain('aria-invalid="true"');
  });
  test("lengths use Unicode code points as B1a does", () => {
    expect(requestOf("app", i({ appName: "😀".repeat(512) }))).not.toBeNull();
    expect(requestOf("app", answers({ fileName: "😀".repeat(255) }))).not.toBeNull();
  });
  test("App fields never leak into message, email, link or payment", () => {
    const draft = answers({ fileName: "Example.apk", sms: "Synthetic SMS", link: "https://example.invalid/synthetic", upi: "example@ybl", email: "Subject: Synthetic subject\n\nSynthetic body" });
    expect(requestOf("message", draft)).toEqual({ kind: "message", text: "Synthetic SMS" });
    expect(requestOf("message", { ...draft, kind: "email" })).toEqual({ kind: "email", subject: "Synthetic subject", body: "Synthetic body" });
    expect(requestOf("link", draft)).toEqual({ kind: "auto", text: "https://example.invalid/synthetic" });
    expect(requestOf("payment", draft)).toEqual({ kind: "upi_id", text: "example@ybl" });
  });
  test("WhatsApp sample fills two independent answers and never implies file analysis", () => {
    // D37 removed the APK chips from the page; the removed "Challan APK on WhatsApp" chip is kept here as a test-local fixture.
    // D38 added the four loan-app lookup chips before "Unlisted app name" (was ["app_cant_judge"]); every App chip is a lookup.
    expect(SAMPLES.filter((sample) => sample.tab === "app").map(({ id }) => id)).toEqual(["app_listed_kreditbee", "app_listed_gocredit", "app_listed_stashfin", "app_unlisted_ganesh", "app_cant_judge"]);
    expect(SAMPLES.filter((sample) => sample.tab === "app").every((sample) => sample.set.appMode === "name")).toBe(true);
    const s = sampleOf(APK_CHALLAN_CHIP);
    expect(s.set).toMatchObject({ appMode: "questionnaire", deliverySource: "whatsapp", context: "bill", fileName: "RTO Challan Details.apk" });
    expect(box(s.set)).toContain("No file was analysed.");
  });
});

describe("B2a backend results and internal destinations", () => {
  test("synthetic B1a contracts retain the representative verdicts and displayed labels", () => {
    const expected = [
      ["miss", "cant_judge", "Can&#x27;t judge"], ["suspicious", "suspicious", "Suspicious"],
      ["likely", "likely_scam", "Likely scam"], ["no-warning", "no_warning_signs", "No warning signs found"],
      ["unknown", "no_warning_signs", "No warning signs found"],
    ];
    for (const [label, level, heading] of expected) {
      const f = fixtures.find((f) => f.label === label)!;
      expect(f.report.level).toBe(level);
      expect(plain(page(f.report))).toContain(heading);
    }
  });
  for (const f of fixtures) test(`${f.label}: renders backend verdict, reasons, advice and full limitation`, async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(f.report))));
    const report = await check(f.request);
    expect(report).toEqual(f.report);
    const html = page(report, "Example.apk"), text = plain(html);
    for (const line of [...rbiReasons(f.report, f.report.reasons), ...f.report.advice, rbiNote(f.report.details!.note)!]) expect(text).toContain(line.replaceAll("'", "&#x27;"));
    expect(text).toContain("No file was analysed.");
    expect(html).not.toMatch(/class="meter|g-msg|<mark|g-links/);
    expect(text).not.toMatch(/official app.s signature|file is read|permissions were|verified official/);
  });
  test("miss retains exact copy and both internal navigation buttons", () => {
    const html = page(fixtures[0].report);
    expect(plain(html)).toContain("RBI&#x27;s directory not checked");
    expect(plain(html)).not.toContain("Not in our list yet");
    expect(plain(html)).not.toContain("This app is not in the list held on this device");
    expect(plain(html)).toContain("RBI list not checked");
    expect(plain(html)).not.toContain("Empty local catalog v1");
    for (const label of ["Answer the questionnaire", "Upload the file"]) expect(html).toMatch(new RegExp(`<button[^>]*type="button"[^>]*>${label}</button>`));
    expect(html).not.toContain('href="https://'); // no submitted link action
  });
  describe("modified-app wording on an unlisted app (apps.piracy_wording)", () => {
    const miss = fixtures.find((f) => f.label === "miss")!.report;
    const missEv = miss.evidence[0];
    const PIRACY = "The app name or package contains cracked or modified app wording.";
    const GAMBLING = "The app name or package contains gambling wording.";
    const ev = (id: string, title: string) => ({ ...missEv, id, title, effect: "caution" as const });
    const piracyEv = ev("apps.piracy_wording", PIRACY), gamblingEv = ev("apps.gambling_keywords", GAMBLING);
    const rbiEv = ev("apps.rbi_unlisted_lending", "Not found in RBI's directory of digital lending apps.");
    const variant = (level: Report["level"], reasons: string[], evidence: Report["evidence"]): Report => ({ ...miss, level, reasons, evidence });
    const buttons = (r: Report) => { const html = page(r); return ["Answer the questionnaire", "Upload the file"].map((label) => new RegExp(`<button[^>]*type="button"[^>]*>${label}</button>`).test(html)); };
    test("buttons show for an unlisted app with modified wording rated Suspicious", () => {
      const r = variant("suspicious", [PIRACY], [piracyEv, missEv]);
      expect(buttons(r)).toEqual([true, true]);
      expect(plain(page(r))).toContain("Suspicious");
    });
    test("buttons stay hidden for a modified loan-app name rated Likely scam", () => {
      const r = variant("likely_scam", [rbiEv.title, PIRACY], [rbiEv, piracyEv, missEv]);
      expect(buttons(r)).toEqual([false, false]);
    });
    test("buttons stay hidden whenever gambling wording is present, with or without modified wording", () => {
      expect(buttons(variant("suspicious", [GAMBLING], [gamblingEv, missEv]))).toEqual([false, false]);
      expect(buttons(variant("suspicious", [GAMBLING, PIRACY], [gamblingEv, piracyEv, missEv]))).toEqual([false, false]);
    });
    test("modified wording on a listed package (no catalogue miss) shows no buttons", () => {
      expect(buttons(variant("suspicious", [PIRACY], [piracyEv]))).toEqual([false, false]);
    });
  });
  test.each(["rbi-listed", "rbi-unlisted", "rbi-dated"])("%s displays the neutral RBI fact and retains next steps", (label) => {
    const report = fixtures.find((f) => f.label === label)!.report;
    const text = plain(page(report));
    expect(report.level).toBe("cant_judge");
    expect(text).toContain("Can&#x27;t judge");
    const fact = report.details!.facts.find((f) => f.key === "rbi")!;
    expect(fact.effect).toBe("neutral");
    if (fact.value === null) throw new Error("RBI fact must contain display text");
    expect(text).toContain(fact.value.replaceAll("'", "&#x27;"));
    expect(text).toContain("Answer the questionnaire");
    expect(text).toContain("Upload the file");
  });
  test("recognised package uses the backend level and a lookup summary", () => {
    const report = fixtures.find((f) => f.label === "rbi-package")!.report;
    const text = plain(page(report));
    expect(report.level).toBe("no_warning_signs");
    expect(text).toContain("No warning signs found");
    expect(text).toContain("Recognised: listed in RBI&#x27;s directory of lending apps deployed by regulated entities.");
    expect(text).toContain("Source: RBI directory copy");
    expect(text).toContain("The supplied package is listed in the RBI directory copy. App identity has not been verified.");
    expect(text).not.toContain("The supplied answers triggered");
    expect(report.schema_version).toBe("6");
  });
  test("name recognition shows publisher advice, stronger package hint and validated source date", () => {
    const text = plain(page(fixtures.find((f) => f.label === "rbi-dated")!.report));
    expect(text).toContain("Can&#x27;t judge");
    expect(text).toContain("Confirm that the publisher name on the Play Store matches the lender before installing.");
    expect(text).toContain("Entering the package name gives a stronger check than the app name alone.");
    expect(text).toContain("Source: RBI directory, updated 2026-11-07");
    expect(text).not.toContain("Listing is not a guarantee");
  });
  test("upload destination has a picker, limits and ways back; no submission without a file", () => {
    const html = box({ appMode: "upload" });
    expect(plain(html)).toContain("The file is analysed without installing or running it and is not kept.");
    expect(plain(html)).toContain("Look up an app");
    expect(plain(html)).not.toContain("How did you get it?");
    expect(html).toMatch(/<input[^>]*id="apk-upload"[^>]*type="file"/);
    expect(html).toContain('data-drop="apk"');
    expect(html).toMatch(/type="submit" disabled=""/);
    expect(requestOf("app", i({ appMode: "upload", appName: "Example" }))).toBeNull();
  });
  test("lookup and answer-only modes have no picker, screenshot, drop target or obsolete placeholder", () => {
    for (const appMode of ["name", "questionnaire"] as const) expect(box({ appMode })).not.toMatch(/type="file"|Screenshot|data-drop|not built yet|file is read/);
  });
  test("questionnaire controls have visible required labels; filename is optional", () => {
    const html = box({ appMode: "questionnaire" });
    for (const id of ["app-source", "app-context", "app-file"]) expect(html).toContain(`for="${id}"`);
    expect(html.match(/<select[^>]*required=""/g)).toHaveLength(2);
    expect(html).toContain("(optional)");
    expect(html).toContain('autoComplete="off"');
  });
  test("App summaries describe only answers or the local list, never signatures", () => {
    expect(INPUT_SUMMARY.app.no_warning_signs).toBe("The supplied answers triggered no warning signs. This result applies only to those answers.");
    expect(Object.values(INPUT_SUMMARY.app).join(" ")).not.toMatch(/signature|certificate|safe|once installed|file check/i);
  });
  for (const appMode of ["name", "questionnaire"] as const) test(`${appMode} progress describes the actual check`, () => {
    const text = plain(renderToStaticMarkup(<Checking outcome="pending" noun="app" appMode={appMode} onFinished={() => {}} />));
    expect(text).toContain(appMode === "name" ? "Checking RBI&#x27;s directory" : "Checking the supplied answers");
    expect(text).not.toMatch(/APK|manifest|permissions|certificate|signature|Reading the app details/);
  });
});

describe("B2a errors reject unvalidated payloads", () => {
  for (const [status, expected] of [[422, "rejected"], [501, "unavailable"], [503, "unavailable"], [500, "unreachable"]] as const) test(`fixed ${status} App copy never echoes server input`, async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "UNTRUSTED_PAYLOAD" }), { status })));
    for (const f of fixtures.slice(0, 2)) {
      const e = await check(f.request).catch((e: CheckError) => e);
      expect(e).toBeInstanceOf(CheckError);
      expect((e as CheckError).failure.kind).toBe(expected);
      const text = appFailureText((e as CheckError).failure);
      expect(text).not.toContain("UNTRUSTED_PAYLOAD");
      if (status === 422) expect(text).toBe(f.request.kind === "app" ? APP_LOOKUP_ERROR : APP_ANSWERS_ERROR);
    }
  });
  test("network errors use fixed formal copy", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new Error("UNTRUSTED_PAYLOAD"); }));
    const e = await check(fixtures[0].request).catch((e: CheckError) => e);
    expect(appFailureText((e as CheckError).failure)).toContain("Please try again.");
    expect(appFailureText((e as CheckError).failure)).not.toContain("UNTRUSTED");
  });
  test("malformed App successes, pending links and fabricated scores fail closed", async () => {
    for (const patch of [{ advice: [123] }, { reasons: [] }, { details: null }, { evidence: [{}] }, { risk_score: 70 }, { pending: ["links"] }, { input: "message" }]) {
      vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ ...fixtures[0].report, ...patch }))));
      await expect(check(fixtures[0].request)).rejects.toMatchObject({ failure: { kind: "schema" } });
    }
  });
});

test("only an APK upload requests the longer deadline", async () => {
  const { uploadApk } = await import("../api");
  const timeout = vi.spyOn(AbortSignal, "timeout");
  try {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(fixtures.find((f) => f.request.kind === "apk")!.report))));
    await uploadApk(new File(["example"], "example.apk"), { kind: "apk" });
    expect(timeout).toHaveBeenLastCalledWith(75_000);
    await check({ kind: "apk" });
    expect(timeout).toHaveBeenLastCalledWith(30_000);
  } finally {
    timeout.mockRestore();
  }
});

test("App file picker accepts any filename and does not display the selected name", () => {
  const html = box({ appMode: "upload", apkFile: new File(["synthetic bytes"], "private-name.PDF") });
  const picker = html.match(/<input[^>]*id="apk-upload"[^>]*>/)?.[0];
  expect(picker).toContain('type="file"');
  expect(picker).not.toContain("accept=");
  expect(html).toContain("Choose file");
  expect(html).toContain("An Android app file (.apk, .xapk or .apks), up to 100 MiB. Files with other names are checked by their contents.");
  expect(html).toContain("File selected. Ready to analyse.");
  expect(html).not.toContain("private-name");
});

test("only App file progress explains the longer wait", () => {
  for (const appMode of ["upload", "questionnaire", "name"] as const) {
    for (const noun of ["app", "message", "link", "email", "payment"] as const) {
      const html = renderToStaticMarkup(<Checking outcome="pending" noun={noun} appMode={appMode} onFinished={() => {}} />);
      expect(html.includes("Large app files can take up to a minute to check.")).toBe(noun === "app" && appMode === "upload");
    }
  }
});
