import { describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Report } from "../types/report";
import Result from "../components/Result";
import { rbiDetailsFacts, rbiEvidence, rbiHeadline, rbiLookupState } from "./rbiLookup";
import apps from "./__fixtures__/apps.json";

// npm test. App-name lookup talks only about RBI's directory; the API's own strings stay as they are.
vi.mock("../components/Tip", () => ({ default: () => null }));
const FIX = apps as unknown as { label: string; report: Report }[];
const by = (label: string) => FIX.find((f) => f.label === label)!.report;
const page = (r: Report) => renderToStaticMarkup(<Result report={r} text="" tab="app" noun="app" onAgain={() => {}} onAppNavigate={() => {}} />);
const plain = (html: string) => html.replace(/<[^>]+>/g, "").replaceAll("&#x27;", "'");

describe("rbiLookupState", () => {
  test("all four states", () => {
    expect(rbiLookupState(by("rbi-listed"))).toBe("listed_name");
    expect(rbiLookupState(by("rbi-package"))).toBe("listed_package");
    expect(rbiLookupState(by("rbi-unlisted"))).toBe("not_listed");
    expect(rbiLookupState(by("miss"))).toBe("unchecked");
  });
  test("D38: a loan-app miss is its own state", () => {
    expect(rbiLookupState(by("rbi-unlisted-lending"))).toBe("not_listed_lending");
  });
  test("not a lookup: null", () => {
    expect(rbiLookupState(by("suspicious"))).toBeNull();
  });
});

describe("lookup page wording", () => {
  test("first card shows the RBI status, the buttons stay, no catalogue wording", () => {
    const want: Record<string, string> = {
      miss: "RBI's directory not checked", "rbi-listed": "Listed in RBI's directory (name match only)", "rbi-unlisted": "Not found in RBI's directory",
    };
    for (const [label, card] of Object.entries(want)) {
      const html = page(by(label)), text = plain(html);
      expect(text, label).toContain(card);
      expect(text, label).not.toMatch(/Not in our list yet|Catalog lookup|local (app )?list|our list/i);
      expect(html, label).toContain("Answer the questionnaire");
      expect(html, label).toContain("Upload the file");
    }
  });
  test("details: the Catalog row is hidden, the RBI row is named RBI directory", () => {
    const text = plain(page(by("rbi-unlisted")));
    expect(text).toContain("Lookup input type");
    expect(text).toContain("RBI directory");
    expect(text).not.toContain("Local RBI list");
    const facts = rbiDetailsFacts([{ key: "catalog", label: "Catalog lookup" }, { key: "query_type", label: "Lookup input type" }, { key: "rbi", label: "Local RBI list" }]);
    expect(facts).toEqual([{ key: "query_type", label: "Lookup input type" }, { key: "rbi", label: "RBI directory" }]);
  });
  test("recognised package keeps its existing headline", () => {
    expect(plain(page(by("rbi-package")))).toContain("The supplied package is listed in the RBI directory copy. App identity has not been verified.");
  });
});

describe("D50 a package on the takedown list", () => {
  const SENTENCE = "Named in a takedown direction by I4C (30 Mar 2026).";
  const hit = { ...by("rbi-unlisted").evidence[0], id: "apps.takedown_package", title: SENTENCE, detail: "", effect: "danger", tag: "Takedown list" };
  const listed = (label: string) => ({ ...by(label), level: "likely_scam", evidence: [...by(label).evidence, hit] }) as Report;
  const h1 = (r: Report) => plain(page(r).match(/<h1[^>]*>([\s\S]*?)<\/h1>/)![1]);
  test("the headline names the list, with no questionnaire or file wording", () => {
    for (const label of ["rbi-unlisted", "miss"]) {
      const r = { ...listed(label), reasons: [SENTENCE] };
      expect(h1(r), label).toBe("This app is named in a takedown direction.");
      const text = plain(page(r));
      expect(text, label).toContain(SENTENCE);
      expect(text, label).not.toMatch(/supplied answers|app-file scam/i);
    }
  });
  test("with an RBI miss as well, the RBI headline stays", () => {
    expect(h1(listed("rbi-unlisted-lending"))).toBe("This loan app was not found in RBI's directory of digital lending apps.");
  });
});

describe("D38 a loan app that is not in RBI's directory", () => {
  const REASON = "Not found in RBI's directory of digital lending apps.";
  const DETAIL = "RBI asks borrowers to check this directory before using a loan app; an unlisted loan app is a major warning sign.";
  test("Likely scam, the RBI headline, and the reason line with its detail", () => {
    const r = by("rbi-unlisted-lending"), html = page(r), text = plain(html);
    expect(r.level).toBe("likely_scam");
    expect(r.reasons).toEqual([REASON]);
    expect(text).toContain("Likely scam");
    expect(plain(html.match(/<h1[^>]*>([\s\S]*?)<\/h1>/)![1])).toBe("This loan app was not found in RBI's directory of digital lending apps.");
    expect(text).toContain("Do not install it, borrow through it or share documents with it.");
    expect(text).toContain(REASON);
    expect(text).toContain(DETAIL);   // the decision's reason line: the reason, then its detail under it
    expect(text).toContain("Serious");
    expect(text).toContain("Do not borrow through this app, or share documents, contacts or photos with it, unless you find it in RBI's directory of digital lending apps.");
  });
  test("no questionnaire / upload buttons, no catalogue wording, no repeated 'Not found' card", () => {
    const html = page(by("rbi-unlisted-lending")), text = plain(html);
    expect(html).not.toContain("Answer the questionnaire");
    expect(html).not.toContain("Upload the file");
    expect(text).not.toMatch(/Not in our list yet|Catalog lookup|our list/i);
    expect(rbiEvidence(by("rbi-unlisted-lending"), by("rbi-unlisted-lending").evidence).map((e) => e.id)).toEqual(["apps.rbi_unlisted_lending"]);
    expect(rbiHeadline(by("rbi-unlisted-lending"))?.headline).toBe("This loan app was not found in RBI's directory of digital lending apps.");
  });
  test("the lending-rights panel is shown; the copy calls nothing fake, illegal or safe", () => {
    const text = plain(page(by("rbi-unlisted-lending")));
    expect(text).toContain("Your rights under RBI's Digital Lending Directions, 2025");
    expect(text).not.toContain("Listed in RBI's Digital Lending Apps directory");
    expect(text).not.toMatch(/\bfake\b|illegal|\bsafe\b/i);
  });
  test("a non-lending miss keeps Can't judge, its buttons and the new formal sub-line", () => {
    const r = by("rbi-unlisted"), html = page(r), text = plain(html);
    expect(r.level).toBe("cant_judge");
    expect(text).toContain("This name was not found in RBI's directory of lending apps.");
    expect(text).toContain("RBI's directory lists digital lending apps only. If this app offers loans, its absence from the directory is a major warning sign.");
    expect(text).not.toMatch(/not proof of a problem/i);
    expect(html).toContain("Answer the questionnaire");
  });
});
