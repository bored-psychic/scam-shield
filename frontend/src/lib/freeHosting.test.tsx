import { describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Evidence, Report } from "../types/report";
import Result from "../components/Result";
import raw from "./__fixtures__/reports.json";

// D65: one free-hosted link that nothing raised. The API sends the headline as evidence "link.free_hosting_headline"; the page only shows it, and picks it by id.
vi.mock("../components/Tip", () => ({ default: () => null }));
const base = (raw as unknown as { label: string; text: string; report: Report }[]).find((f) => f.label === "defanged-link")!.report;
const LINK = "https://calm-otter.vercel.app/";
const HEADLINE = "This address does not show who runs the page.", OLD = "There isn't enough here to judge.";
const REASON = "Free hosting: anyone can publish on vercel.app without proving who they are";
const ADVICE = ["Do not enter a password, OTP, PIN, card number or bank details on this page.",
  "If the page claims to be a bank, government office, courier or known brand, close it and type the official address yourself.",
  "Do not install any app or file offered by this page."];
const ev = (id: string, title: string, quote: string | null): Evidence =>
  ({ id, module: "links", effect: "unknown", title, detail: "", quote, span: quote ? [0, quote.length] : null, tag: "Free hosting", source: null, sent: null });
const report = (over: Partial<Report> = {}, headline = true): Report => ({
  ...base, input: "link", level: "cant_judge", score: null, risk_score: null, lowered: null, category: null, evidence: [], reasons: [REASON], advice: ADVICE,
  children: [{ ...base.children[0], level: "cant_judge", evidence: [ev("link.free_hosting", REASON, LINK), ...(headline ? [ev("link.free_hosting_headline", HEADLINE, LINK)] : [])],
    link: { ...base.children[0].link!, url: LINK, host: "calm-otter.vercel.app", owner: "calm-otter.vercel.app",
      facts: [{ key: "lists", label: "Scam lists", value: "Not on OpenPhish or URLhaus. New pages are often not listed yet.", effect: "neutral", why: null, status: "ok", source: null, sent: null }] } }],
  ...over });
const html = (r: Report) => renderToStaticMarkup(<Result report={r} text={LINK} onAgain={() => {}} tab="link" />);
const words = (s: string) => s.replace(/<[^>]+>/g, "|").replace(/\|+/g, "|").replace(/&#x27;/g, "'");
const closed = (s: string) => s.replace(/<dialog\b[\s\S]*?<\/dialog>/g, "");
const h1 = (s: string) => words(/<h1[\s\S]*?<\/h1>/.exec(s)![0]);

describe("a lone free-hosted link", () => {
  test("headline, reason, advice and the list row, on the page and in the opened tiles", () => {
    const page = html(report()), surface = words(closed(page)), dialogs = words([...page.matchAll(/<dialog\b[\s\S]*?<\/dialog>/g)].map((m) => m[0]).join(""));
    expect(h1(page)).toBe(`|${HEADLINE}|`);
    for (const line of [REASON, ...ADVICE, "Not on OpenPhish or URLhaus. New pages are often not listed yet."]) {
      expect(surface).toContain(line);
      expect(dialogs).toContain(line);
    }
    expect(surface).toContain("Can't judge");
    expect(words(page)).not.toContain(OLD);
  });
  test("a level the checks raised later keeps its own headline, and without the evidence the old line stays", () => {
    expect(h1(html(report({ level: "likely_scam", risk_score: 80 })))).toBe("|This link has strong signs of a scam.|");
    expect(h1(html(report({}, false)))).toBe(`|${OLD}|`);
  });
});
