import { afterEach, describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Report } from "../types/report";
import { analyse, check, liveOptions } from "../api";
import { factText, markLiveFailed, NOT_CHECKED_TEXT, OFFLINE_TEXT, openByDefault, raisedByLive } from "./facts";
import { linkBlocks } from "./links";
import LinkPanel from "../components/LinkPanel";
import WebsiteDetails from "../components/WebsiteDetails";
import raw from "./__fixtures__/reports.json";

// npm test. D23 "Website details" on real offline Reports (frontend/scripts/dump_fixture.py: analyse() without live checks, so the network
// rows are "pending"), plus the live / expand request bodies.
//   F1 unavailable facts say "Not checked here", a hidden destination "Hidden"   F2 a failed live call settles each pending row
//   F3 the verdict note only when the live checks raised the level   F4 the sheet: open on a red flag, the Jio owner line, the short-link button
//   F5 api.analyse(): {text} first, then {text, live: true}, and expand only with live   F6 the link panel lists a sheet per link and its note
type Fixture = { label: string; text: string; report: Report };
const FIXTURES = raw as unknown as Fixture[];
const fx = (label: string) => {
  const f = FIXTURES.find((x) => x.label === label);
  if (!f) throw new Error(`fixture ${label} missing: rerun frontend/scripts/dump_fixture.py`);
  return f;
};
const linkOf = (label: string, i = 0) => fx(label).report.children[i].link!;

afterEach(() => vi.unstubAllGlobals());

describe("F1 fact values", () => {
  test("pending and offline -> Not checked here; hidden destination -> Hidden", () => {
    const jio = linkOf("jio-no-sender");
    const age = jio.facts.find((f) => f.key === "age")!;
    expect(age.status).toBe("pending");
    expect(factText(age)).toBe(NOT_CHECKED_TEXT);
    expect(factText({ ...age, status: "failed", value: OFFLINE_TEXT })).toBe(NOT_CHECKED_TEXT);
    expect(factText({ ...age, status: "skipped", value: "Not checked (live checks are off)" })).toBe(NOT_CHECKED_TEXT);
    const dest = linkOf("shortener-keywords").facts.find((f) => f.key === "destination")!;
    expect(dest.value).toBeNull();
    expect(factText(dest)).toBe("Hidden");
  });
});

describe("F2 a failed live call never shows a pending row as safe", () => {
  test("every pending row becomes Couldn't verify (offline), effect unknown", () => {
    const r = fx("jio-no-sender").report;
    expect(r.pending).toEqual(["links"]);
    const after = markLiveFailed(r);
    expect(after.pending).toEqual([]);
    for (const c of after.children) {
      expect(c.pending).toEqual([]);
      for (const f of c.link!.facts) expect(f.status).not.toBe("pending");
    }
    const age = after.children[0].link!.facts.find((f) => f.key === "age")!;
    expect([age.status, age.value, age.effect]).toEqual(["failed", OFFLINE_TEXT, "unknown"]);
    expect(r.children[0].link!.facts.find((f) => f.key === "age")!.status).toBe("pending");   // a copy: the original is untouched
  });
});

describe("F3 raised after the website checks", () => {
  test("only an increase counts", () => {
    const base = fx("jio-no-sender").report;
    expect(raisedByLive(base, { ...base, level: "likely_scam" })).toBe(true);
    expect(raisedByLive(base, base)).toBe(false);
    expect(raisedByLive(base, { ...base, level: "no_warning_signs" })).toBe(false);
    expect(raisedByLive({ ...base, level: "cant_judge" }, base)).toBe(false);
  });
});

describe("F4 the Website details sheet", () => {
  test("the Jio link: Jio is the owner, unavailable network rows have a neutral marker", () => {
    const html = renderToStaticMarkup(<WebsiteDetails info={linkOf("jio-no-sender")} expanding={false} expandFailed={false} />);
    expect(html).toContain("Website details");
    expect(html).toMatch(/Jio \(\.jio is its own domain ending\)/);
    expect(html).toMatch(/<dt>Registered<\/dt><dd><span class="fval"><i aria-hidden="true" style="color:var\(--grey\)">○<\/i><span>Not checked here<\/span>/);
    expect(html).not.toContain("Checking…");
    expect(html).not.toContain("Where does this short link go?");
  });
  test("a lookalike link opens on its red flag and says why", () => {
    const kyc = fx("kyc-promotional").report.children.find((c) => c.link?.owner === "sbi-kyc-update.top")!.link!;
    expect(openByDefault(kyc)).toBe(true);
    const html = renderToStaticMarkup(<WebsiteDetails info={kyc} expanding={false} expandFailed={false} />);
    expect(html).toMatch(/<details[^>]* open=""/);
    expect(html).toContain("Not SBI");
    expect(html).toContain("Scammers put a brand");
  });
  test("a short link offers retry only after a failed expansion and discloses that it may count as a click", () => {
    const info = linkOf("shortener-keywords");
    expect(info.shortener && info.expandable).toBe(true);
    const reveal = () => {};
    const markup = (expandFailed: boolean, expanding = false, link = info) =>
      renderToStaticMarkup(<WebsiteDetails info={link} onExpand={reveal} expanding={expanding} expandFailed={expandFailed} />);
    expect(markup(false)).not.toContain("Where does this short link go?");
    const failed = { ...info, expandable: false, facts: info.facts.map((f) =>
      f.key === "destination" ? { ...f, status: "failed" as const, value: "Couldn't reveal (timed out)" } : f) };
    expect(markup(false, false, failed)).toContain("Where does this short link go?");
    expect(markup(false, false, failed)).toMatch(/may count it as a click\. The destination is not opened\./);
    expect(markup(true)).toContain("Where does this short link go?");
    expect(markup(true, true)).toMatch(/Asking [^<]+…/);
    expect(markup(false, false, { ...info, expandable: false, destination: "https://example.invalid/" }))
      .not.toContain("Where does this short link go?");
  });
});

describe("F5 request bodies", () => {
  const answer = () => vi.fn(async () => new Response(JSON.stringify(fx("jio-no-sender").report), { status: 200, headers: { "Content-Type": "application/json" } }));
  const bodyOf = (f: ReturnType<typeof answer>) => JSON.parse((f.mock.calls[0] as unknown as [string, RequestInit])[1].body as string);
  test("live re-check sends up to three distinct eligible short links in report order", async () => {
    const offline = fx("shortener-keywords").report;
    const [short] = offline.children;
    const normal = fx("jio-no-sender").report.children[0];
    const withUrl = (url: string, expandable = true): Report => ({
      ...short, link: { ...short.link!, url, expandable },
    });
    const urls = ["bit.ly/a", "https://tinyurl.com/b", "https://t.co/c", "https://bit.ly/d"];
    const children = [normal, withUrl(urls[0]), withUrl(urls[0]), withUrl("https://bit.ly/disabled", false),
      ...urls.slice(1).map((url) => withUrl(url))];
    const request = { kind: "message" as const, text: urls.join(" ") };
    for (const [links, expected] of [[children, { expand: urls.slice(0, 3) }], [[normal], {}]] as const) {
      const fetchMock = answer();
      vi.stubGlobal("fetch", fetchMock);
      await check(request, liveOptions({ ...offline, children: [...links] }));
      expect(bodyOf(fetchMock)).toEqual({ ...request, live: true, ...expected });
    }
  });
  test("offline {text}, live {text, live}, expand only with live", async () => {
    let f = answer();
    vi.stubGlobal("fetch", f);
    await analyse("hi");
    expect(bodyOf(f)).toEqual({ text: "hi" });
    f = answer();
    vi.stubGlobal("fetch", f);
    await analyse("hi", { live: true });
    expect(bodyOf(f)).toEqual({ text: "hi", live: true });
    f = answer();
    vi.stubGlobal("fetch", f);
    await analyse("hi https://bit.ly/x", { live: true, expand: ["https://bit.ly/x"] });
    expect(bodyOf(f)).toEqual({ text: "hi https://bit.ly/x", live: true, expand: ["https://bit.ly/x"] });
    f = answer();
    vi.stubGlobal("fetch", f);
    await analyse("hi", { expand: ["https://bit.ly/x"] });
    expect(bodyOf(f)).toEqual({ text: "hi" });
  });
});

describe("F6 the link panel", () => {
  test("one sheet per link with a readable host; the not-opened note", () => {
    for (const f of FIXTURES.filter((x) => x.report.children.length)) {
      const html = renderToStaticMarkup(<LinkPanel report={f.report} expanding={null} expandFailed={null} />);
      const sheets = (html.match(/<summary>Website details<\/summary>/g) ?? []).length;
      expect(sheets, f.label).toBe(linkBlocks(f.report).filter((b) => b.info).length);
      expect(html, f.label).toMatch(/The links? (was|were) not opened\./);
      expect(html, f.label).not.toContain("Only the website's name was looked up");   // offline Reports: nothing was sent
    }
  });
});
