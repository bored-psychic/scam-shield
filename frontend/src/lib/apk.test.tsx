import { afterEach, describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { APK_ERRORS, APK_MAX_BYTES, appFailureText, CheckError, uploadApk, validateApk } from "../api";
import AppBox from "../components/AppBox";
import Checking from "../components/Checking";
import Result from "../components/Result";
import { clearChecked, NO_INPUTS, requestOf } from "./tabs";
import type { Report } from "../types/report";
import raw from "./__fixtures__/apk.json";
import { reasonTargets } from "./evidence";
import { appFindingText, appWarningTag } from "./appFindings";
vi.mock("../components/Tip", () => ({ default: () => null }));
const fixtures = raw as unknown as { label: string; report: Report }[];
const file = () => new File(["synthetic bytes"], "private-name.apk", { type: "application/octet-stream" });
afterEach(() => vi.unstubAllGlobals());

describe("APK input and metadata", () => {
  test.each([
    ["x.apk", 1, null], ["x.APK", APK_MAX_BYTES, null], ["x.apk", APK_MAX_BYTES + 1, APK_ERRORS.size],
    ["x.apk", 0, APK_ERRORS.empty], ["x.zip", 1, null], ["x.apk.exe", 1, null],
  ])("validates %s at %i bytes", (name, size, error) => expect(validateApk({ name, size })).toBe(error));
  test("file-only upload, complete optional answers, and loan-only metadata", () => {
    const i = { ...NO_INPUTS, appMode: "upload" as const, apkFile: file(), fileName: "stale-questionnaire.apk" };
    expect(requestOf("app", i)).toEqual({ kind: "apk" });
    expect(requestOf("app", { ...i, deliverySource: "whatsapp" })).toBeNull();
    expect(requestOf("app", { ...i, context: "kyc" })).toBeNull();
    expect(requestOf("app", { ...i, deliverySource: "whatsapp", context: "kyc", loanAccess: "yes" })).toEqual({ kind: "apk", delivery_source: "whatsapp", context: "kyc", loan_access: "yes" });
    expect(requestOf("app", { ...i, loanAccess: "no" })).toEqual({ kind: "apk", loan_access: "no" });
    expect(requestOf("app", { ...i, apkFile: null })).toBeNull();
    expect(clearChecked("app", i).apkFile).toBeNull();
  });
  test.each(["yes", "no", "not_sure"] as const)("%s loan answer is sent only for questionnaire/file, not lookup or other tabs", (loanAccess) => {
    const i = { ...NO_INPUTS, loanAccess, appMode: "questionnaire" as const, deliverySource: "unknown" as const, context: "unknown" as const };
    expect(requestOf("app", i)).toEqual({ kind: "apk", delivery_source: "unknown", context: "unknown", loan_access: loanAccess });
    expect(requestOf("app", { ...i, appMode: "name", appName: "Example" })).toEqual({ kind: "app", text: "Example" });
    expect(requestOf("message", { ...i, sms: "Example" })).toEqual({ kind: "message", text: "Example" });
    expect(requestOf("link", { ...i, link: "example.invalid" })).toEqual({ kind: "auto", text: "example.invalid" });
    expect(requestOf("payment", { ...i, upi: "example@ybl" })).toEqual({ kind: "upi_id", text: "example@ybl" });
  });
  test("unanswered loan is omitted; visible question is optional in both modes", () => {
    for (const appMode of ["questionnaire", "upload"] as const) {
      const inputs = { ...NO_INPUTS, appMode, apkFile: file(), deliverySource: "unknown" as const, context: "unknown" as const };
      expect(requestOf("app", inputs)).not.toHaveProperty("loan_access");
      const html = renderToStaticMarkup(<AppBox inputs={inputs} patch={() => {}} onSubmit={() => {}} />);
      expect(html).toContain("Did the app request your contacts, SMS or photos before approving a loan?");
      expect(html).toMatch(/<select id="app-loan"[^>]*>/);
      expect(html).not.toMatch(/<select id="app-loan"[^>]*required/);
      for (const answer of ["yes", "no", "not_sure"]) expect(html).toContain(`value="${answer}"`);
    }
  });
});

describe("APK multipart client", () => {
  test.each(["yes", "no", "not_sure"] as const)("keeps optional L1b %s answers in the multipart body", async (answer) => {
    vi.stubGlobal("fetch", vi.fn(async (path: string, init: RequestInit) => {
      expect(path).toBe("/api/check?kind=apk");
      const body = init.body as FormData;
      expect(JSON.parse(String(body.get("metadata")))).toEqual({
        declared_type: "apk", double_extension: false, deposit_to_play: answer, advance_fee: answer,
      });
      expect((body.get("apk") as File).name).toBe("upload.apk");
      return new Response(JSON.stringify(fixtures[0].report));
    }));
    await uploadApk(file(), { kind: "apk", deposit_to_play: answer, advance_fee: answer });
  });
  test("one local multipart POST, fixed filename, exact metadata, browser boundary", async () => {
    const fetcher = vi.fn(async (_path: string, _init: RequestInit) => new Response(JSON.stringify(fixtures[1].report)));
    vi.stubGlobal("fetch", fetcher);
    await uploadApk(file(), { kind: "apk", delivery_source: "whatsapp", context: "kyc", loan_access: "not_sure" });
    expect(fetcher).toHaveBeenCalledOnce();
    const [path, init] = fetcher.mock.calls[0];
    expect(path).toBe("/api/check?kind=apk");
    expect(init.method).toBe("POST");
    expect(init.headers).toBeUndefined();
    const body = init.body as FormData;
    expect([...body.keys()]).toEqual(["apk", "metadata"]);
    expect((body.get("apk") as File).name).toBe("upload.apk");
    expect(await (body.get("apk") as File).text()).toBe("synthetic bytes");
    expect(JSON.parse(String(body.get("metadata")))).toEqual({
      declared_type: "apk", double_extension: false, delivery_source: "whatsapp", context: "kyc", loan_access: "not_sure",
    });
  });
  test.each([
    ["a.apk", "apk", false], ["a.pdf.apk", "apk", true], ["a.PDF", "pdf", false],
    ["a.xapk", "xapk", false], ["archive.zip", "zip", false], ["noext", "none", false],
    ["x.tar.gz", "other", false], ["a.JPG.APKS", "apks", true], ["a.txt.xapk", "xapk", true],
    ["a.zip.apk", "apk", false],
  ])("sends only extension metadata for %s without optional answers", async (name, declared_type, double_extension) => {
    const fetcher = vi.fn(async (_path: string, _init: RequestInit) => new Response(JSON.stringify(fixtures[0].report)));
    vi.stubGlobal("fetch", fetcher);
    await uploadApk(new File(["synthetic bytes"], name, { type: "application/pdf" }),
      { kind: "apk", file_name: "stale-private-name.apk" });
    expect(fetcher).toHaveBeenCalledOnce();
    const [path, init] = fetcher.mock.calls[0];
    const body = init.body as FormData;
    expect(path).toBe("/api/check?kind=apk");
    expect([...body.keys()]).toEqual(["apk", "metadata"]);
    expect((body.get("apk") as File).name).toBe("upload.apk");
    expect((body.get("apk") as File).type).toBe("application/octet-stream");
    expect(JSON.parse(String(body.get("metadata")))).toEqual({ declared_type, double_extension });
  });
  test("empty and oversized inputs never reach fetch", async () => {
    const fetcher = vi.fn(); vi.stubGlobal("fetch", fetcher);
    for (const f of [new File([], "empty.apk"), { name: "large.apk", size: APK_MAX_BYTES + 1 } as File])
      await expect(uploadApk(f, { kind: "apk" })).rejects.toBeInstanceOf(CheckError);
    expect(fetcher).not.toHaveBeenCalled();
  });
  test.each([[413, APK_ERRORS.size], [415, APK_ERRORS.type], [400, APK_ERRORS.rejected], [422, APK_ERRORS.rejected]])("HTTP %i uses formal fixed copy", async (status, message) => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "UNTRUSTED" }), { status })));
    const error = await uploadApk(file(), { kind: "apk" }).catch((e: CheckError) => e);
    expect(error).toBeInstanceOf(CheckError);
    expect(appFailureText((error as CheckError).failure)).toBe(message);
  });
  test.each(["network", "timeout", "invalid-json", "wrong-schema"])("%s fails without a fabricated verdict", async (mode) => {
    vi.stubGlobal("fetch", vi.fn(async () => {
      if (mode === "network" || mode === "timeout") throw new DOMException("private error", mode === "timeout" ? "TimeoutError" : "NetworkError");
      return new Response(mode === "invalid-json" ? "bad" : JSON.stringify({ ...fixtures[0].report, schema_version: "5" }));
    }));
    await expect(uploadApk(file(), { kind: "apk" })).rejects.toBeInstanceOf(CheckError);
  });
});

describe("APK reports reuse the result page", () => {
  for (const f of fixtures) test(`${f.label}: unchanged backend report, visible findings and facts`, async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(f.report))));
    const report = await uploadApk(file(), { kind: "apk", loan_access: "yes" });
    expect(report).toEqual(f.report);
    const html = renderToStaticMarkup(<Result report={report} text="" tab="app" noun="app" onAgain={() => {}} />);
    for (const line of report.reasons) expect(html).toContain(line);
    // Lv1c copy has apostrophes ("the app's", "file's"), which the markup escapes; compare against the decoded text.
    const decoded = html.replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
    for (const fact of report.details!.facts) if (fact.value) {
      const value = appFindingText(fact.value);
      if (fact.key === "permissions" && value !== "None declared") {
        const permissionRows = decoded.replaceAll("<wbr/>", "");
        expect([...permissionRows.matchAll(/<li>(android\.permission\.[^<]+)<\/li>/g)].map(m => m[1])).toEqual(value.split("\n"));
      } else {
        expect(decoded).toContain(value);
      }
    }
    expect(html).toContain("The file is analysed without installing or running it and is not kept.");
    expect(html).not.toContain("No file was analysed.");
    expect(html).not.toMatch(/class="meter|g-msg|g-links/);
    const links = [...html.matchAll(/href="(https?:[^"]+)"/g)].map((m) => m[1]);
    expect(links.every((href) => href === "https://cybercrime.gov.in")).toBe(true);
    expect(html).not.toContain("The supplied answers triggered no warning signs.");
    if (report.level === "cant_judge") expect(html).not.toContain("No warning signs were found in this app.");
    if (f.label === "apk-no-warning") {
      expect(report.level).toBe("no_warning_signs");
      expect(report.reasons[0]).toBe("No warning signs found");
      expect(report.evidence.every((e) => e.effect === "neutral")).toBe(true);
      for (const key of ["manifest_no_launcher", "manifest_icon_label_metadata"]) {
        const fact = report.details!.facts.find((x) => x.key === key)!;
        expect(fact.effect).toBe("neutral");
        expect(fact.value).toContain("not proof of behaviour");
        expect(html).toContain(appFindingText(fact.value!));
      }
    }
    if (f.label === "apk-unreadable") {
      expect(report.level).toBe("cant_judge");
      expect(html).toContain("Can&#x27;t judge");
    } else {
      expect(html).toContain("Signer not readable here");
      if (f.label === "apk-brand-mismatch") {
        expect(html).toContain("Not found in the supplied RBI copy.");
        expect(report.details?.facts.find((f) => f.key === "rbi")?.status).toBe("ok");
      } else {
        expect(html).toContain("RBI list not checked");
      }
      expect(html).toContain("Requested permissions");
    }
    if (f.label === "apk-packed") {
      expect(html).toContain("The code appears protected. Only visible static metadata could be assessed.");
      expect(html).not.toContain("The file could not be read.");
    }
  });
  for (const f of fixtures) test(`${f.label}: Why follows reason order and retains all other findings`, () => {
    const before = JSON.stringify(f.report);
    const html = renderToStaticMarkup(<Result report={f.report} text="" tab="app" noun="app" onAgain={() => {}} />);
    const plain = (s: string) => s.replace(/<[^>]+>/g, "").replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, "&").replace(/&lt;/g, "<").replace(/&gt;/g, ">");
    const targets = reasonTargets(f.report);
    const warningCount = targets.filter(e => e?.effect === "danger" || e?.effect === "caution").length;
    const [why, observations = ""] = html.split('<section aria-label="Why">')[1].split('<section aria-label="Other observations">');
    const expectOrder = (section: string, titles: string[]) => {
      const indices = titles.map(title => plain(section).indexOf(title));
      expect(indices.every(index => index >= 0)).toBe(true);
      expect(indices).toEqual([...indices].sort((a, b) => a - b));
    };
    expect(targets.every(e => e !== null)).toBe(true);
    expect([...why.matchAll(/class="reason nospan"/g)]).toHaveLength(f.report.reasons.length);
    expectOrder(why, f.report.reasons);
    const other = f.report.evidence.filter(e => !targets.includes(e));
    expect([...observations.matchAll(/class="reason nospan"/g)]).toHaveLength(other.length);
    expectOrder(observations, other.map(e => e.title));
    for (const e of targets) {
      if (e?.detail) expect(plain(why)).toContain(appFindingText(e.detail));
    }
    if (warningCount > 0) expect(html).toContain(`${warningCount} warning sign${warningCount === 1 ? "" : "s"}`);
    else expect(html).not.toContain('class="apk-count"');
    if (f.report.details?.title === "App file") {
      expect(plain(html).split("These are static clues from the file, not proof of how the app behaves.")).toHaveLength(2);
      expect(plain(html)).not.toContain("This is a warning sign, not proof of behaviour.");
      expect(plain(html)).not.toContain("These static clues are warning signs, not proof of behaviour.");
    }
    expect(JSON.stringify(f.report)).toBe(before);
  });
  test("the upload displays three ranked reasons even when warnings share a tag", () => {
    const { report } = fixtures.find(f => f.label === "apk-likely")!;
    const evidence = report.evidence.map(item => ({ ...item, tag: "APK warning" }));
    const reasons = ["apps.sms", "apps.loan_profile", "apps.loan_answer"].map(id => evidence.find(item => item.id === id)!.title);
    const html = renderToStaticMarkup(<Result report={{ ...report, evidence, reasons }} text="" tab="app" noun="app" onAgain={() => {}} />);
    const why = html.split('<section aria-label="Why">')[1].split('</section>')[0];
    const other = html.split('<section aria-label="Other observations">')[1].split('</section>')[0];
    for (const reason of reasons) expect(why).toContain(reason);
    expect(why.indexOf(reasons[0])).toBeLessThan(why.indexOf(reasons[1]));
    expect(why.indexOf(reasons[1])).toBeLessThan(why.indexOf(reasons[2]));
    expect(html).toContain('<p class="apk-count">3 warning signs</p>');
    expect(other).toContain(evidence.find(item => item.id === "apps.contacts_sms")!.title);
  });
  test("the upload shows a single selected warning and keeps info findings in Other observations", () => {
    const { report } = fixtures.find(f => f.label === "apk-code")!;
    const warning = report.evidence.find(item => item.id === "apps.dex_telegram")!;
    const info = report.evidence.filter(item => item.id === "apps.no_launcher" || item.id === "apps.icon_label_metadata");
    const html = renderToStaticMarkup(<Result report={{ ...report, reasons: [warning.title] }} text="" tab="app" noun="app" onAgain={() => {}} />);
    const why = html.split('<section aria-label="Why">')[1].split('</section>')[0];
    const other = html.split('<section aria-label="Other observations">')[1].split('</section>')[0];
    expect(why).toContain(warning.title);
    expect(other).not.toContain(warning.title);
    expect(html).toContain('<p class="apk-count">1 warning sign</p>');
    expect(info).toHaveLength(2);
    for (const item of info) {
      expect(why).not.toContain(item.title);
      expect(other).toContain(item.title);
    }
  });
  test("the upload uses the existing empty Why message when no reasons are supplied", () => {
    const { report } = fixtures.find(f => f.label === "apk-unreadable")!;
    const html = renderToStaticMarkup(<Result report={{ ...report, reasons: [] }} text="" tab="app" noun="app" onAgain={() => {}} />);
    expect(html).toContain("Warning signs could not be assessed from the available information.");
    expect(html).not.toContain("No warning signs were found in this app.");
    expect(html).toContain('<section aria-label="Other observations">');
  });
  test("Why names the requested camera access in the loan profile", () => {
    const { report } = fixtures.find(f => f.label === "apk-likely")!;
    const render = (current: Report) => renderToStaticMarkup(<Result report={current} text="" tab="app" noun="app" onAgain={() => {}} />)
      .split('<section aria-label="Why">')[1].split('</section>')[0];
    expect(render(report)).toContain("Camera access is also requested.");
    const facts = report.details!.facts.map(f => f.key === "permissions"
      ? { ...f, value: f.value!.split("\n").filter(line => line !== "android.permission.CAMERA").join("\n") }
      : f);
    expect(render({ ...report, details: { ...report.details!, facts } })).not.toContain("Camera access is also requested.");
  });
  test("the no-category fallback points to both sections when warnings exceed the Why cap", () => {
    const { report } = fixtures.find(f => f.label === "apk-fallback")!;
    const evidence = [...report.evidence, ...["Signature warning", "Hash warning", "Filename warning"].map((title, index) => ({
      ...report.evidence.find(e => e.id === "apps.delivery")!, title, id: `apps.synthetic_${index}`,
    }))];
    const reasons = [report.reasons[0], "Signature warning", "Hash warning"];
    const render = (current: Report) => renderToStaticMarkup(<Result report={current} text="" tab="app" noun="app" onAgain={() => {}} />);
    expect(render(report)).toContain('<p class="apk-cat-none" data-fact-key="category_none">The warning signs found do not match a specific threat category. Each one is listed under Why.</p>');
    const html = render({ ...report, evidence, reasons });
    expect(html).toContain('<p class="apk-cat-none" data-fact-key="category_none">The warning signs found do not match a specific threat category. See Why and Other observations.</p>');
    const why = html.split('<section aria-label="Why">')[1].split("</section>")[0];
    const observations = html.split('<section aria-label="Other observations">')[1].split("</section>")[0];
    expect(why).not.toContain("Filename warning");
    expect(observations).toContain("<span>Filename warning</span>");
    expect(html).not.toContain("Each one is listed under Why.");
  });
  test("APK chips name the finding and the Why card starts without an empty heading", () => {
    const { report } = fixtures.find((f) => f.label === "apk-suspicious")!;
    const warning = report.evidence.find((e) => e.id === "apps.sms")!;
    const html = renderToStaticMarkup(<Result report={report} text="" tab="app" noun="app" onAgain={() => {}} />);
    expect(html).toContain(warning.title);
    expect(appWarningTag(warning)).toBe("Reads SMS");
    expect(html).not.toContain(">The app</h2>");
    expect(appWarningTag({ ...warning, tag: "Existing short tag" })).toBe("Existing short tag");
    expect(appWarningTag({ ...warning, id: "apps.other" })).toBe("APK warning");
  });
  test("loading describes static file analysis", () => {
    const html = renderToStaticMarkup(<Checking outcome="pending" noun="app" appMode="upload" onFinished={() => {}} />);
    expect(html).toContain("Analysing without installing or running");
    expect(html).not.toContain("Checking RBI's directory");
  });
});
