import { describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Fact, Report } from "../types/report";
import Result from "../components/Result";
import { linkPreviewFacts } from "./links";
import raw from "./__fixtures__/reports.json";

// npm test. The Link result tile previews up to four of the link's own facts and says it opens "Website details".
vi.mock("../components/Tip", () => ({ default: () => null }));
const FIXTURES = raw as unknown as { label: string; text: string; report: Report }[];
const base = FIXTURES.find((f) => f.label === "defanged-link")!;
const surface = (html: string) => html.replace(/<dialog\b[\s\S]*?<\/dialog>/g, "");
const text = (html: string) => html.replace(/<[^>]+>/g, "|").replace(/\|+/g, "|").replace(/&#x27;/g, "'");

const fact = (key: string, label: string, value: string | null, extra: Partial<Fact> = {}): Fact =>
  ({ key, label, value, effect: "neutral", why: null, status: "ok", source: null, sent: null, ...extra });
// The weflix.org example: registered 9 months ago, on neither list, outside the top million, registrar Tucows (plus rows the tile does not preview).
const FULL: Fact[] = [
  fact("server", "Server", "On Example Hosting (AS64500)"),
  fact("registrar", "Registrar", "Tucows"),
  fact("age", "Registered", "9 months ago (14 Feb 2026)"),
  fact("popularity", "Popularity", "Not in the top 1 million websites"),
  fact("lists", "Scam lists", "Not on OpenPhish or URLhaus"),
  fact("certificate", "First certificate", "9 months ago (14 Feb 2026)"),
];
const withFacts = (facts: Fact[], report: Report = base.report): Report => ({
  ...report, children: report.children.map((c, i) => i === 0 ? { ...c, link: c.link && { ...c.link, facts } } : c) });
const page = (report: Report, tab: "link" | "message" = "link", t = base.text) =>
  renderToStaticMarkup(<Result report={report} text={t} onAgain={() => {}} tab={tab} />);
const tileOf = (html: string) => surface(html).split('class="rv-tile ').find((p) => p.includes('The link you checked</h2>')) ?? "";

describe("the Link tile preview", () => {
  test("a full fixture shows lists, popularity, registered, registrar in that order, whatever the order of the facts", () => {
    const tile = tileOf(page(withFacts(FULL)));
    const labels = [...tile.matchAll(/<dt>([^<]*)<\/dt>/g)].map((m) => m[1]);
    expect(labels).toEqual(["Scam lists", "Popularity", "Registered", "Registrar"]);
    expect(text(tile)).toContain("Not on OpenPhish or URLhaus");
    expect(text(tile)).toContain("Not in the top 1 million websites");
    expect(text(tile)).toContain("9 months ago (14 Feb 2026)");
    expect(text(tile)).toContain("Tucows");
    expect(tile).not.toContain("Server");
    expect(tile).not.toContain("First certificate");
  });
  test("rows that do not exist are skipped, nothing is invented", () => {
    const tile = tileOf(page(withFacts([FULL[1], FULL[4]])));
    expect([...tile.matchAll(/<dt>([^<]*)<\/dt>/g)].map((m) => m[1])).toEqual(["Scam lists", "Registrar"]);
    expect(linkPreviewFacts(withFacts([FULL[0], FULL[5]]))).toEqual([]);
    expect(tileOf(page(withFacts([FULL[0]])))).not.toContain("rv-linkfacts");
  });
  test("a lookup that did not answer uses the dialog's neutral marker and wording", () => {
    const report = withFacts([
      fact("lists", "Scam lists", "Couldn't verify (offline)", { status: "failed", effect: "unknown" }),
      fact("popularity", "Popularity", null, { status: "pending", effect: "unknown" }),
      fact("age", "Registered", "Couldn't verify (the registry did not answer)", { status: "failed", effect: "unknown" }),
      fact("registrar", "Registrar", "Tucows"),
    ]);
    const tile = tileOf(page(report));
    expect(text(tile)).toContain("Not checked here");          // factText for an unavailable lookup, as in FactRows
    expect(tile).not.toContain("Couldn't verify (offline)");
    expect(text(tile)).toContain("Couldn't verify (the registry did not answer)");
    expect(tile).toContain('>○</i>');                           // the neutral marker
  });
  test("more than one link, or no link facts: only the address and the cue", () => {
    const two = { ...withFacts(FULL), children: [withFacts(FULL).children[0], withFacts(FULL).children[0]] };
    const noInfo = { ...base.report, children: base.report.children.map((c) => ({ ...c, link: null })) };
    for (const report of [two, noInfo]) expect(linkPreviewFacts(report)).toEqual([]);
    expect(tileOf(page(two))).not.toContain("rv-linkfacts");
    expect(tileOf(page(two))).toContain("rv-cue");
    expect(tileOf(page(noInfo))).not.toContain("rv-linkfacts");
  });
  test("the cue is plain text, the privacy line stays, and the tile's button is the only control", () => {
    const html = page(withFacts(FULL));
    const tile = tileOf(html);
    expect(tile).toMatch(/<span class="rv-cue" id="([^"]+)">Website details <span aria-hidden="true">›<\/span><\/span>/);
    const id = tile.match(/<span class="rv-cue" id="([^"]+)"/)![1];
    expect(tile).toContain(`aria-describedby="${id}"`);
    expect(tile).toContain("Checked on this device · nothing was stored");
    const cue = tile.match(/<span class="rv-cue"[\s\S]*?<\/span><\/span>/)![0];
    expect(cue).not.toMatch(/<(a|button|input|select)\b/);
    expect(tile.match(/<button\b/g)).toHaveLength(1);
    expect(tile).toContain('aria-label="Open The link you checked"');
  });
  test("the dialog's content is unchanged: its own rows are still there", () => {
    const html = page(withFacts(FULL));
    expect(html).toContain("<summary>Website details</summary>");
    expect(html).toContain("First certificate");
  });
});

describe("no preview and no cue on the other tiles", () => {
  test("message, email, payment and app results", () => {
    const seen = new Set<string>();
    for (const f of FIXTURES) {
      if (f.report.input === "link" || seen.has(String(f.report.input))) continue;
      seen.add(String(f.report.input));
      const html = surface(page(f.report, "message", f.text));
      expect(html, String(f.report.input)).not.toContain("rv-linkfacts");
      expect(html, String(f.report.input)).not.toContain("rv-cue");
    }
    expect(seen.size).toBeGreaterThan(0);
  });
  test("a message that contains a link keeps its message tile, even from the Link tab", () => {
    const m = FIXTURES.find((f) => f.report.input === "message" && f.report.children.length === 1 && f.report.children[0].link)!;
    const html = surface(page(m.report, "link", m.text));
    expect(html).not.toContain("rv-linkfacts");
    expect(html).not.toContain("rv-cue");
  });
  test("payment, app and email fixtures are covered when present", async () => {
    const extra = [(await import("./__fixtures__/payments.json")).default, (await import("./__fixtures__/apps.json")).default].flat() as unknown as { report?: Report }[];
    for (const f of extra) if (f.report) {
      const html = surface(page(f.report, "message", ""));
      expect(html).not.toContain("rv-linkfacts");
      expect(html).not.toContain("rv-cue");
    }
  });
});
