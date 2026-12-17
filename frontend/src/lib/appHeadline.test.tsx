import { describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Report } from "../types/report";
import Result from "../components/Result";
import apk from "./__fixtures__/apk.json";
import apps from "./__fixtures__/apps.json";
import { APK_HEADLINES } from "./apkPlain";

// npm test. App file headline: the finding first, the method in a quiet sub-line. Lookups and questionnaires keep their lines.
vi.mock("../components/Tip", () => ({ default: () => null }));
type F = { label: string; report: Report };
const APK = apk as unknown as F[], APPS = apps as unknown as F[];
const page = (r: Report) => renderToStaticMarkup(<Result report={r} text="" onAgain={() => {}} tab="app" noun="app" />);
const unesc = (s: string) => s.replace(/&#x27;/g, "'").replace(/&amp;/g, "&");
const h1 = (html: string) => unesc(html.match(/<h1[^>]*>([\s\S]*?)<\/h1>/)![1]);
const sub = (html: string) => { const m = html.match(/<p class="(?:rv-reassure|apk-sub)">([\s\S]*?)<\/p>/); return m ? unesc(m[1]) : null; };
const by = (list: F[], label: string) => list.find((f) => f.label === label)!.report;
const METHOD = "This result uses static file metadata and any supplied answers. It cannot establish how the app behaves.";

describe("A1 the App file headline and sub-line", () => {
  test.each([
    ["apk-likely", "likely_scam", "Do not install this app.", "Its file shows the warning signs of a scam app. Here is what it could do."],
    ["apk-suspicious", "suspicious", "Be careful with this app.", "Its file shows warning signs. Install it only if you trust where it came from."],
    ["apk-no-warning", "no_warning_signs", "No warning signs in this file.", "We read the file without installing it. This check cannot prove the app is genuine. Use the Play Store to get apps."],
  ])("%s", (label, level, headline, line) => {
    const r = by(APK, label), html = page(r);
    expect(r.level).toBe(level);
    expect(h1(html)).toBe(headline);
    expect(sub(html)).toBe(line);
    expect(html).not.toContain("Nothing is installed unless you install it");
    expect(html).not.toContain(METHOD);
  });
  test("every other likely / suspicious / no-warning App file fixture uses its level's pair", () => {
    for (const { label, report } of APK) {
      if (report.level === "cant_judge" || report.level === "promotional") continue;
      const html = page(report);
      expect(h1(html), label).toBe(APK_HEADLINES[report.level].headline);
      expect(sub(html), label).toBe(APK_HEADLINES[report.level].sub);
      expect(html, label).toContain("App file · read, not installed");
    }
  });
  test("the Brief avoids safety assurances and contractions", () => {
    for (const { label, report } of APK) {
      const html = page(report);
      expect(h1(html) + sub(html), label).not.toMatch(/\bsafe\b|approved|n['’]t\b|['’](?:re|ll|ve|d|m)\b/i);
    }
  });
  test("unreadable and protected files use the Can't judge Brief and retain their distinct Lab explanations", () => {
    for (const [label, explanation] of [
      ["apk-unreadable", "The file could not be read. Its warning signs could not be assessed."],
      ["apk-packed", "The code appears protected. Only visible static metadata could be assessed."],
    ]) {
      const html = page(by(APK, label));
      expect(h1(html)).toBe("We could not judge this app.");
      expect(sub(html)).toBe("Part of this file could not be read, so this is not a clean result.");
      expect(html.slice(html.indexOf('class="apk-lab"'))).toContain(explanation);
    }
  });
});

describe("A2 app lookup and questionnaire copy", () => {
  test("RBI-directory package match keeps its line, with no sub-line", () => {
    const html = page(by(APPS, "rbi-package"));
    expect(h1(html)).toBe("The supplied package is listed in the RBI directory copy. App identity has not been verified.");
    expect(sub(html)).toBeNull();
  });
  test("other lookups keep the level's summary", () => {
    const want: Record<string, string> = {
      miss: "RBI's directory could not be checked for this app.",
      "rbi-listed": "RBI's directory lists this name. A name alone cannot confirm the app.",
      "rbi-dated": "RBI's directory lists this name. A name alone cannot confirm the app.",
      "rbi-unlisted": "This name was not found in RBI's directory of lending apps.",
    };
    for (const label of Object.keys(want)) expect(h1(page(by(APPS, label))), label).toBe(want[label]);
    // D38: was "This is not proof of a problem. The directory covers digital lending apps only, and names can be copied."
    expect(sub(page(by(APPS, "rbi-unlisted")))).toBe("RBI's directory lists digital lending apps only. If this app offers loans, its absence from the directory is a major warning sign.");
    expect(sub(page(by(APPS, "rbi-listed")))).toBeNull();
  });
  // A name or package lookup has no questionnaire answers and no file: its Suspicious headline and sub-line must not refer to either.
  // Built from the "miss" fixture (input "app", App lookup); the gambling variant adds the evidence the engine adds for gambling wording.
  test.each([
    ["a name lookup", false],
    ["a name lookup with gambling wording", true],
  ])("Suspicious %s uses name-lookup wording, with no mention of answers or a file", (_name, gambling) => {
    const miss = by(APPS, "miss");
    const r: Report = { ...miss, level: "suspicious", evidence: gambling
      ? [{ ...miss.evidence[0], id: "apps.gambling_keywords", tag: "Gambling wording" }, ...miss.evidence] : miss.evidence };
    const html = page(r);
    expect(r.input).toBe("app");
    expect(h1(html)).toBe("This app name shows warning signs.");
    expect(sub(html)).toBe("Install apps only from the official store. This is a warning sign, not proof that the app is harmful.");
    expect(h1(html) + " " + sub(html)).not.toMatch(/answers|file/i);
  });
  test("questionnaire results (no file) keep the supplied-answers summaries and the install reassurance", () => {
    const s = page(by(APPS, "suspicious")), l = page(by(APPS, "likely"));
    expect(h1(s)).toBe("The supplied answers contain warning signs. Do not install the file.");
    expect(sub(s)).toBe("Nothing is installed unless you install it. Do not install this file.");
    expect(h1(l)).toBe("The supplied answers have strong signs of an app-file scam.");
    expect(sub(l)).toBe("Nothing is installed unless you install it. Do not install this file.");
    expect(h1(page(by(APPS, "no-warning")))).toBe("The supplied answers triggered no warning signs. This result applies only to those answers.");
    expect(sub(page(by(APPS, "no-warning")))).toBeNull();
  });
});
