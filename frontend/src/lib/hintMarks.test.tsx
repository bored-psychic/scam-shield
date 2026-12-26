import { describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Evidence, Report } from "../types/report";
import Result from "../components/Result";
import { reasonHint } from "./resultHints";
import raw from "./__fixtures__/reports.json";

// The API marks names in a link's detail with backticks. The page shows the names without them; the API text itself does not change.
vi.mock("../components/Tip", () => ({ default: () => null }));
const FIXTURES = raw as unknown as { label: string; text: string; report: Report }[];
const linkEvidence = (r: Report) => r.children.flatMap((c) => c.evidence);
const MARKED = FIXTURES.filter((f) => linkEvidence(f.report).some((e) => e.detail.includes("`")));
const words = (s: string) => s.replace(/<[^>]+>/g, "|").replace(/\|+/g, "|").replace(/&#x27;/g, "'").replace(/&quot;/g, '"');

describe("no raw backticks in the small text under a reason", () => {
  test("the real reports include free hosting and shorteners", () => {
    const ids = new Set(MARKED.flatMap((f) => linkEvidence(f.report).filter((e) => e.detail.includes("`")).map((e) => e.id)));
    expect([...ids].some((id) => id.startsWith("link.free_hosting"))).toBe(true);
    expect(ids.has("link.shortener")).toBe(true);
  });
  for (const f of MARKED) for (const tab of ["link", "message"] as const)
    test(`${f.label}, ${tab} tab: the tiles and every opened tile`, () => {
      const page = renderToStaticMarkup(<Result report={f.report} text={f.text} onAgain={() => {}} tab={tab} />);
      expect(page).toContain("<dialog");
      expect(words(page)).not.toContain("`");
      for (const line of [...f.report.reasons, ...f.report.advice]) expect(words(page)).toContain(line);
    });
  test("only the marks go: the names and every other character stay, in the tile and in its opened view", () => {
    for (const id of ["link.free_hosting", "link.shortener"]) {
      const f = MARKED.find((x) => linkEvidence(x.report).some((e) => e.id === id))!;
      const child = f.report.children.find((c) => c.evidence.some((x) => x.id === id))!, e = child.evidence.find((x) => x.id === id)!;
      // The same link checked on its own: its finding is then the only reason.
      const lone: Report = { ...f.report, input: "link", level: "cant_judge", risk_score: null, score: null, lowered: null, evidence: [], reasons: [e.title],
        children: [{ ...child, evidence: child.evidence.map((x) => ({ ...x, quote: null, span: null })) }] };
      const page = words(renderToStaticMarkup(<Result report={lone} text={child.link!.url} onAgain={() => {}} tab="link" />));
      expect(page).not.toContain("`");
      expect(page.split(e.detail.replaceAll("`", "")).length - 1, id).toBe(2);
    }
  });
  test("details of other modules, unpaired marks and the fixed hints are left alone", () => {
    const ev = (module: Evidence["module"], detail: string) => ({ id: "x.y", module, effect: "unknown", title: "t", detail, quote: null, span: null, tag: "x", source: null, sent: null }) as Evidence;
    expect(reasonHint("t", ev("links", "on `a.dev` and `b`, not ` this"))).toBe("on a.dev and b, not ` this");
    expect(reasonHint("t", ev("messages", "`a`"))).toBe("`a`");
    expect(reasonHint("t", null)).toBe("See the details of this check.");
  });
});
