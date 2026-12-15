import { describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import Result from "../components/Result";
import type { Report } from "../types/report";
import apkRaw from "./__fixtures__/apk.json";
import appsRaw from "./__fixtures__/apps.json";
import reportsRaw from "./__fixtures__/reports.json";
import { apkFacts, CAT_H, CAT_I, COV_H, COV_I, TAB_ABOUT, tabAfterKey, TAB_READ, TAB_SHOWS, tabPermissions, V_NOCODE } from "./apkCopy";
import { APK_CATEGORIES, APK_PLAIN } from "./apkPlain";
import { reasonTargets } from "./evidence";
import { appFindingText } from "./appFindings";
import { CALL_URL, CYBERCRIME_URL } from "./helpline";
vi.mock("../components/Tip", () => ({ default: () => null }));

// SSR checks the content and ARIA relationships. Browser focus and keyboard behavior are covered in e2e/apps.mjs.
const APK = apkRaw as unknown as { label: string; report: Report }[];
const by = (label: string) => APK.find((f) => f.label === label)!.report;
const page = (report: Report) => renderToStaticMarkup(<Result report={report} text="" tab="app" noun="app" onAgain={() => {}} />);
const decode = (s: string) => s.replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/&amp;/g, "&");
const tabs = (html: string) => [...html.matchAll(/<button[^>]*role="tab"[^>]*>([^<]*)<\/button>/g)].map((m) => m[0]);
const label = (tab: string) => tab.replace(/<[^>]+>/g, "");
const attr = (tag: string, name: string) => tag.match(new RegExp(`${name}="([^"]*)"`))?.[1];
const READABLE = APK.filter((f) => f.label !== "apk-unreadable");

describe("App file Brief and Lab: structure and ARIA", () => {
  for (const f of APK) test(`${f.label}: one tablist, each tab controls a real tabpanel labelled by it`, () => {
    const html = page(f.report);
    expect(html).toContain('class="result rv rv-apk"');
    expect([...html.matchAll(/role="tablist"/g)]).toHaveLength(1);
    const list = tabs(html);
    expect(list.length).toBeGreaterThanOrEqual(2);
    expect(list.map((t) => attr(t, "aria-selected"))).toEqual(["true", ...list.slice(1).map(() => "false")]);
    expect(list.map((t) => attr(t, "tabindex"))).toEqual(["0", ...list.slice(1).map(() => "-1")]);
    for (const t of list) {
      const panel = html.match(new RegExp(`<div role="tabpanel" id="${attr(t, "aria-controls")}"[^>]*>`))?.[0];
      expect(panel).toBeDefined();
      expect(attr(panel!, "aria-labelledby")).toBe(attr(t, "id"));
      expect(attr(panel!, "tabindex")).toBe("0");
      expect(panel!.includes("hidden")).toBe(attr(t, "aria-selected") === "false");
    }
    expect(label(list[0])).toBe(TAB_SHOWS);
    expect(label(list[list.length - 1])).toBe(TAB_ABOUT);
  });

  for (const f of READABLE) test(`${f.label}: four tabs in the owner's order, permission count in the label`, () => {
    const { lines } = apkFacts(f.report);
    expect(tabs(page(f.report)).map(label)).toEqual([TAB_SHOWS, TAB_READ, tabPermissions(lines.length), TAB_ABOUT]);
  });

  test("an unreadable file has no coverage or permissions to show, so only What it shows and About this check", () => {
    expect(tabs(page(by("apk-unreadable"))).map(label)).toEqual([TAB_SHOWS, TAB_ABOUT]);
  });

  for (const f of APK) test(`${f.label}: Brief, advice and collapsed Lab in order, with evidence under What it shows`, () => {
    const html = page(f.report);
    const at = (needle: string) => { const i = html.indexOf(needle); expect(i, needle).toBeGreaterThan(-1); return i; };
    const order = [
      at('class="apk-verdict"'), at('class="apk-identity"'), at('class="apk-advice"'), at('class="apk-lab-toggle"'),
      at('role="tablist"'), at('role="tabpanel"'), at('<section aria-label="Why">'),
    ];
    expect([...order].sort((a, b) => a - b)).toEqual(order);
    const prioritized = ["suspicious", "likely_scam", "cant_judge"].includes(f.report.level);
    const categories = html.indexOf('class="apk-risks"');
    const lending = html.indexOf('class="box lending-rights"');
    const action = at('class="apk-advice"');
    if (prioritized && categories >= 0) expect(action).toBeLessThan(categories);
    if (prioritized && lending >= 0) expect(action).toBeLessThan(lending);
    if (f.report.level === "cant_judge" && html.includes('data-fact-key="gambling_assessment"')) {
      expect(action).toBeLessThan(at('data-fact-key="gambling_assessment"'));
    }
    const button = html.match(/<button[^>]*class="apk-lab-toggle"[^>]*>/)![0];
    const panel = html.match(new RegExp(`<div id="${attr(button, "aria-controls")}"[^>]*>`))?.[0];
    expect(attr(button, "aria-expanded")).toBe("false");
    expect(panel).toMatch(/ hidden=""/);
    expect(html).not.toMatch(/class="rv-tile|<dialog/);
    expect(html).toContain('class="vline" tabindex="-1"');
    const evidenceTitles = [...decode(html).matchAll(/class="reason nospan"><span[^>]*><\/span><span>([^<]+)/g)].map((m) => m[1]);
    expect(evidenceTitles.sort()).toEqual(f.report.evidence.map(e => e.title).sort());
  });

  test("other results are untouched: no App file result markup on message, link, payment or app-lookup reports", () => {
    const others = [...(reportsRaw as unknown as { report: Report; text: string }[]).slice(0, 25).map((f) => ({ report: f.report, text: f.text })),
                    ...(appsRaw as unknown as { report: Report }[]).map((f) => ({ report: f.report, text: "" }))];
    expect(others.length).toBeGreaterThan(25);
    for (const { report, text } of others) {
      const html = renderToStaticMarkup(<Result report={report} text={text} onAgain={() => {}} tab={report.input === "app" ? "app" : "message"} noun={report.input === "app" ? "app" : "message"} />);
      expect(html).not.toMatch(/rv-apk|role="tablist"|apk-lab/);
      expect(html).toContain('class="result rv"');
    }
  });
});

describe("App file Lab: panels", () => {
  test("What it shows: one line per category with the backend name and basis, danger or caution marker", () => {
    const report = by("apk-hidden");
    const html = decode(page(report));
    const cats = report.details!.facts.filter((f) => f.key.startsWith("category_"));
    expect(cats.length).toBe(3);
    expect(html).toContain(`<section class="apk-cats" aria-label="${CAT_H}"><h3>${CAT_H}</h3><p class="note">${CAT_I}</p>`);
    for (const f of cats) {
      expect(html).toContain(`<b>${f.label}</b><span class="apk-basis">${f.value}</span>`);
      expect(html).toMatch(new RegExp(`color:var\\(--${f.effect === "danger" ? "red" : "amber"}\\)">${f.effect === "danger" ? "✕" : "!"}</i><span><b>${f.label}`));
    }
    expect([...html.matchAll(/class="apk-cat"/g)]).toHaveLength(3);
    expect(html.indexOf(CAT_H)).toBeLessThan(html.indexOf("Technical details"));
  });

  test("the fallback line replaces the list when the level is raised without a category", () => {
    const report = by("apk-fallback");
    const none = report.details!.facts.find((f) => f.key === "category_none")!;
    const html = decode(page(report));
    expect(html).toContain(`<p class="apk-cat-none" data-fact-key="category_none">${none.value}</p>`);
    expect(html).not.toContain('class="apk-cat"');
    expect(html).not.toContain(none.label);   // CAT-F-L is for API readers only
  });

  for (const label of ["apk-no-warning", "apk-packed", "apk-unreadable", "apk-no-code-cant-judge"]) test(`${label}: no category block`, () => {
    expect(page(by(label))).not.toContain(CAT_H);
  });

  for (const f of READABLE) test(`${f.label}: What was read lists the nine coverage facts in order, outside Technical details`, () => {
    const html = decode(page(f.report));
    const { coverage } = apkFacts(f.report);
    expect(coverage).toHaveLength(9);
    expect(coverage.at(-1)?.key).toBe("coverage_brand_package");
    expect(html).toContain(`<section class="apk-cov" aria-label="${COV_H}"><h3>${COV_H}</h3><p class="note">${COV_I}</p>`);
    let last = -1;
    for (const c of coverage) {
      const i = html.indexOf(`${c.label}</dt><dd>${c.value}</dd>`);
      expect(i, c.key).toBeGreaterThan(last);
      last = i;
    }
    const technical = html.slice(html.indexOf("<summary>Technical details</summary>"), html.indexOf("</details>", html.indexOf("<summary>Technical details</summary>")));
    for (const c of [...coverage, ...apkFacts(f.report).categories]) expect(technical).not.toContain(c.value!);
  });

  test("the brand comparison warning, category and coverage use the engine copy", () => {
    const report = by("apk-brand-mismatch");
    const html = decode(page(report));
    const warning = report.evidence.find((item) => item.id === "apps.brand_package_mismatch")!;
    expect(report.reasons).toEqual([warning.title]);
    expect(html).toContain(warning.title);
    expect(html).toContain(warning.detail);
    expect(html).toContain("Impersonation signs");
    expect(html).toContain("Completed. The comparison covers selected bank, payment and lending app names.");
    expect(decode(page(by("apk-no-warning")))).toContain("Not checked. A required local reference is unavailable.");
  });

  test("the no-code file says so in What was read", () => {
    const html = decode(page(by("apk-no-code")));
    expect(html).toContain("This file contains no code files (DEX), so no code text was read.");
    expect(html).toContain("This file contains no code files (DEX), so no code references were read.");
  });

  for (const f of APK) test(`${f.label}: About this check holds the note once; no fact is lost`, () => {
    const rendered = decode(page(f.report));
    const paragraphs = [...rendered.matchAll(/<p class="apk-note">([^<]+)<\/p>/g)];
    expect(paragraphs.length).toBeGreaterThan(1);
    expect(paragraphs.map((paragraph) => paragraph[1]).join(" ")).toBe(f.report.details!.note);
    expect(paragraphs[0].index).toBeGreaterThan(rendered.indexOf(`<h3>${TAB_ABOUT}</h3>`));
    const html = rendered.replaceAll("<wbr/>", "");
    const keys = [...html.matchAll(/data-fact-key="([^"]+)"/g)].map((m) => m[1]).sort();
    expect(keys).toEqual(f.report.details!.facts.map((fact) => fact.key).sort());
    for (const fact of f.report.details!.facts) {
      if (!fact.value) continue;
      if (fact.key === "permissions" && apkFacts(f.report).lines.length) {
        for (const line of apkFacts(f.report).lines) expect(html).toContain(`<li>${line}</li>`);
      } else {
        expect(html).toContain(appFindingText(fact.value));
      }
    }
  });
});

describe("App file Brief: identity and permissions", () => {
  const many = (report: Report, n: number): Report => {
    const value = Array.from({ length: n }, (_, i) => `android.permission.SYNTHETIC_${String.fromCharCode(65 + i)}`).join("\n");
    return { ...report, details: { ...report.details!, facts: report.details!.facts.map((f) => f.key === "permissions" ? { ...f, value } : f) } };
  };
  test("the Brief counts all permissions and the Lab lists each line once in report order", () => {
    const report = many(by("apk-suspicious"), 7);
    const html = page(report);
    const brief = html.slice(html.indexOf('class="apk-identity"'), html.indexOf('class="apk-risks"'));
    expect(brief).toContain("<dt>Permissions</dt><dd>7</dd>");
    expect(brief).not.toContain("android.permission.");
    expect(html).not.toContain("apk-more");
    const permsTab = tabs(html).find((t) => label(t) === tabPermissions(7))!;
    const panel = html.slice(html.indexOf(`id="${attr(permsTab, "aria-controls")}"`));
    expect(panel).toContain("android.<wbr/>permission.<wbr/>SYNTHETIC_A");
    const lines = [...panel.slice(0, panel.indexOf("</ol>")).replaceAll("<wbr/>", "").matchAll(/<li>([^<]*)<\/li>/g)].map((m) => m[1]);
    expect(lines).toEqual(apkFacts(report).lines);
    expect(lines).toHaveLength(7);
    for (const line of lines) expect(html.replaceAll("<wbr/>", "").split(line)).toHaveLength(2);
  });
  test("zero through three permissions keep the report order with no preview cue", () => {
    for (const n of [0, 1, 2, 3]) {
      const report = many(by("apk-suspicious"), n);
      const html = page(report);
      expect(html).not.toContain("apk-more");
      expect(html).toContain(`<dt>Permissions</dt><dd>${n || "None"}</dd>`);
      const lines = [...html.replaceAll("<wbr/>", "").matchAll(/<li>(android\.permission\.SYNTHETIC_[A-Z]+)<\/li>/g)].map((m) => m[1]);
      expect(lines).toEqual(apkFacts(report).lines);
    }
    const report = by("apk-hidden");
    const lines = apkFacts(report).lines;
    const html = page(report).replaceAll("<wbr/>", "");
    expect(html.indexOf(`<li>${lines[0]}</li>`)).toBeLessThan(html.indexOf(`<li>${lines[1]}</li>`));
  });
  test("None declared shows the value and Permissions (0)", () => {
    const html = page(by("apk-no-warning"));
    expect(tabs(html).map(label)).toContain(tabPermissions(0));
    expect(html).toContain("None declared");
  });
});

describe("App file Brief: verdict, categories and advice", () => {
  const expected = {
    likely_scam: ["Do not install this app.", "Its file shows the warning signs of a scam app. Here is what it could do."],
    suspicious: ["Be careful with this app.", "Its file shows warning signs. Install it only if you trust where it came from."],
    no_warning_signs: ["No warning signs in this file.", "We read the file without installing it. This check cannot prove the app is genuine. Use the Play Store to get apps."],
    cant_judge: ["We could not judge this app.", "Part of this file could not be read, so this is not a clean result."],
    promotional: [],
  };
  for (const { label: name, report } of APK) test(`${name}: has the right headline, sub, identity stats, privacy, advice and helpline`, () => {
    const html = decode(page(report));
    const [headline, sub] = expected[report.level];
    expect(html).toContain(`<h1 class="vline" tabindex="-1">${headline}</h1>`);
    expect(html).toContain(`<p class="apk-sub">${name === "apk-no-code-cant-judge" ? V_NOCODE : sub}</p>`);
    const { categories, lines } = apkFacts(report);
    const warningCount = reasonTargets(report).filter((e) => e?.effect === "danger" || e?.effect === "caution").length;
    expect(html).toContain(`<dt>Warning signs</dt><dd>${warningCount}</dd>`);
    expect(html).toContain(`<dt>Permissions</dt><dd>${lines.length || "None"}</dd>`);
    expect(html).toContain(`<dt>Threat categories</dt><dd>${categories.filter(f => f.key !== "category_none").length}</dd>`);
    expect(html.split("The file is analysed without installing or running it and is not kept.")).toHaveLength(2);
    const steps = html.slice(html.indexOf('class="steplist"'), html.indexOf('class="apk-lab"'));
    for (const line of report.advice) expect(steps).toContain(line);
    const showsHelp = report.level === "suspicious" || report.level === "likely_scam";
    for (const copy of [APK_PLAIN.helpHeading, APK_PLAIN.helpLine, "Call 1930", `href="${CALL_URL}"`, `href="${CYBERCRIME_URL}"`]) {
      expect(html.includes(copy)).toBe(showsHelp);
    }
    const fact = (key: string) => report.details!.facts.find(f => f.key === key)?.value;
    if (fact("label")) expect(html).toContain(`<p>${fact("label")}</p>`);
    if (fact("package") && fact("version")) expect(html).toContain(`<p class="apk-mono">${fact("package")} · ${fact("version")}</p>`);
  });

  for (const { label: name, report } of APK) test(`${name}: one plain card per category in fact order, or the fallback line`, () => {
    const html = decode(page(report));
    const { categories } = apkFacts(report);
    const none = categories.some((f) => f.key === "category_none");
    const cards = [...html.matchAll(/class="apk-risk">([\s\S]*?)<\/li>/g)].map(m => m[1]);
    expect(html.includes(APK_PLAIN.riskHeading)).toBe(categories.length > 0);
    expect(html.includes(APK_PLAIN.riskLimit)).toBe(categories.length > 0);
    expect(html.includes(APK_PLAIN.noCategory)).toBe(none);
    expect(cards).toHaveLength(none ? 0 : categories.length);
    if (!none) categories.forEach((f, i) => {
      const copy = APK_CATEGORIES.get(f.key.slice("category_".length))!;
      expect(cards[i]).toContain(`<h3>${copy.title}</h3><p>${copy.line}</p>`);
      const [color, severity] = f.effect === "danger" ? ["red", "Serious"] : f.effect === "caution" ? ["amber", "Caution"] : ["grey", "Noted"];
      expect(cards[i]).toContain(`color:var(--${color})`);
      expect(cards[i]).toContain(`<span>${severity}</span>`);
    });
  });

  test("an unknown category keeps its own label and value as a Noted card and one Lab fact", () => {
    const report = by("apk-suspicious");
    const unknown = { ...apkFacts(report).categories[0], key: "category_future-2", label: "New category", value: "A new basis.", effect: "unknown" as const };
    const html = decode(page({ ...report, details: { ...report.details!, facts: [...report.details!.facts, unknown] } }));
    expect(html).toMatch(/class="apk-risk">(?:(?!<\/li>)[\s\S])*?color:var\(--grey\)(?:(?!<\/li>)[\s\S])*?<span>Noted<\/span><\/div><h3>New category<\/h3><p>A new basis\.<\/p>/);
    expect(html.split('data-fact-key="category_future-2"')).toHaveLength(2);
    expect(html).toContain('<b>New category</b><span class="apk-basis">A new basis.</span>');
  });

  test("no-code copy moves to the Brief subheading and the Lab retains protected and unreadable explanations", () => {
    expect(decode(page(by("apk-no-code-cant-judge")))).toContain(`<p class="apk-sub">${V_NOCODE}</p>`);
    expect(page(by("apk-packed"))).toContain("The code appears protected. Only visible static metadata could be assessed.");
    expect(page(by("apk-unreadable"))).toContain("The file could not be read. Its warning signs could not be assessed.");
    expect(page(by("apk-no-code"))).not.toContain(V_NOCODE);
  });
});

describe("App file Lab keyboard navigation", () => {
  test("arrow keys wrap, Home and End jump, other keys do nothing", () => {
    expect(tabAfterKey(4, 0, "ArrowRight")).toBe(1);
    expect(tabAfterKey(4, 3, "ArrowRight")).toBe(0);
    expect(tabAfterKey(4, 0, "ArrowLeft")).toBe(3);
    expect(tabAfterKey(4, 2, "Home")).toBe(0);
    expect(tabAfterKey(4, 1, "End")).toBe(3);
    for (const key of ["Enter", " ", "Tab", "ArrowDown", "a"]) expect(tabAfterKey(4, 1, key)).toBeNull();
    expect(tabAfterKey(2, 1, "ArrowRight")).toBe(0);
  });
});

const fs = (await import(/* @vite-ignore */ "node:" + "fs")) as { readFileSync: (path: URL, encoding: "utf8") => string };
const css = fs.readFileSync(new URL("../styles/apk-result.css", import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");
describe("App file styles", () => {
  test("tokens only (Y5 rule), no text under 14 px, and one reduced-motion-gated entrance", () => {
    expect(css.match(/#[0-9a-f]{3,8}\b|\brgba?\(\s*[\d.]|\bhsla?\(\s*[\d.]/gi) ?? []).toEqual([]);
    const sizes = [...css.matchAll(/(?:font-size:\s*|font:[^;]*?\b)(\d+(?:\.\d+)?)px/g)].map((m) => Number(m[1]));
    expect(sizes.length).toBeGreaterThan(10);
    expect(sizes.filter((s) => s < 14)).toEqual([]);
    expect(css.match(/animation:\s*[^;]+/g)).toEqual(["animation: none", "animation: apk-rise .5s cubic-bezier(.2,.7,.2,1) both"]);
    expect(css).toMatch(/@media \(prefers-reduced-motion: no-preference\)\s*\{[^}]*animation: apk-rise/);
    expect(css.match(/@keyframes \S+/g)).toEqual(["@keyframes apk-rise"]);
    expect(css).not.toMatch(/transition:/);
  });
});
