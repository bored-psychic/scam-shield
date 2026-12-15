import { beforeEach, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import Result from "../components/Result";
import ResultDetails from "../components/ResultDetails";
import type { Fact, Report } from "../types/report";
import raw from "./__fixtures__/reports.json";

const layout = vi.hoisted(() => ({ desktop: false, open: false }));
vi.mock("./useMedia", () => ({ useMedia: () => layout.desktop }));
vi.mock("../components/Tip", () => ({ default: () => null }));
vi.mock("react", async (original) => {
  const react = await original<typeof import("react")>();
  return { ...react, useState: (initial: unknown) => react.useState(typeof initial === "boolean" ? layout.open : initial) };
});
beforeEach(() => { layout.desktop = false; layout.open = false; });
const fixture = raw.find((f) => f.label === "demo-d02")! as unknown as { report: Report; text: string };
const page = () => renderToStaticMarkup(<Result report={fixture.report} text={fixture.text} onAgain={() => {}} />);

const surface = (html: string) => html.replace(/<dialog\b[\s\S]*?<\/dialog>/g, "");

test("reading order follows verdict, reasons, input, advice and helpline", () => {
  const html = surface(page());
  const markers = ['class="rv-head"', 'class="rv-reasons"', 'aria-label="Open Your message"', 'aria-label="Open What to do"', 'aria-label="Open If you already acted"'];
  const positions = markers.map(marker => html.indexOf(marker));
  expect(positions.every(p => p >= 0)).toBe(true);
  expect(positions).toEqual([...positions].sort((a,b) => a-b));
});

test("U1: the help tile's Call now link carries the one-hour hint as its aria-label and title, in the tile and its dialog", () => {
  const html = page();
  const hint = "If money was lost, call within one hour so the bank can hold the funds.";
  const calls = [...html.matchAll(/<a href="tel:1930"[^>]*>Call now<\/a>/g)].map((m) => m[0]);
  expect(calls.length).toBeGreaterThanOrEqual(2);   // the tile and its dialog (and the What to do dialog)
  for (const call of calls) {
    expect(call).toContain(`aria-label="Call now. ${hint}"`);
    expect(call).toContain(`title="${hint}"`);
  }
});

test("every reason and lower-row tile has its own named dialog", () => {
  const html = page();
  const controls = [...html.matchAll(/aria-haspopup="dialog" aria-controls="([^"]+)"/g)].map(m => m[1]);
  expect(new Set(controls).size).toBe(fixture.report.reasons.length + 4);
  for (const id of controls) expect(html).toContain(`<dialog id="${id}" class="rv-dialog" aria-label=`);
});

test("reason-linked marks and their Why entries carry identical numbers", () => {
  const html = surface(page());
  const marks = [...surface(html).matchAll(/<mark\b[^>]*>[\s\S]*?<\/mark>/g)].map((m) => m[0]);
  const numbers = marks.flatMap((m) => [...m.matchAll(/aria-label="Reason (\d+)"/g)].map((n) => n[1]));
  expect(numbers.length).toBeGreaterThan(0);
  const why = html.split('class="rv-row"')[1].split('class="rv-lower')[0];
  for (const n of numbers) expect(why).toContain(`aria-label="Reason ${n}"`);
  expect(new Set(numbers).size).toBe(numbers.length);
  const unnumbered = marks.filter((m) => m.includes("unnumbered"));
  for (const mark of unnumbered) expect(mark).not.toContain("<sup");
});

test("a mark with no corresponding Why reason remains faint and unnumbered", () => {
  const exemplar = fixture.report.evidence[0];
  const first = { ...exemplar, id: "rule.first", title: "First reason", span: [0, 3] as [number, number], quote: "one", effect: "danger" as const };
  const second = { ...first, id: "rule.second", title: "Additional evidence", span: [4, 7] as [number, number], quote: "two" };
  const report = { ...fixture.report, children: [], evidence: [first, second], reasons: [first.title] };
  const html = renderToStaticMarkup(<Result report={report} text="one two" onAgain={() => {}} />);
  const marks = [...surface(html).matchAll(/<mark\b[^>]*>[\s\S]*?<\/mark>/g)].map((m) => m[0]);
  expect(marks).toHaveLength(2);
  expect(marks[0]).toContain('aria-label="Reason 1"');
  expect(marks[1]).toContain("unnumbered");
  expect(marks[1]).not.toContain("<sup");
});

const facts: Fact[] = Array.from({ length: 6 }, (_, i) => ({ key: `fact${i}`, label: `Fact ${i}`, value: `Value ${i}`, effect: "neutral", status: "ok", why: null, source: null, sent: null }));
test("details default to collapsed with exactly four preview facts and an accessible button", () => {
  const html = renderToStaticMarkup(<ResultDetails title="Website details" facts={facts}><p>All details</p></ResultDetails>);
  expect(html).toContain('type="button" aria-expanded="false"');
  const controls = html.match(/aria-controls="([^"]+)"/)![1];
  expect(html).toContain(`id="${controls}" hidden=""`);
  expect(html.match(/class="frow /g)).toHaveLength(4);
  expect(html).toContain("Value 3");
  expect(html).not.toContain("Value 4");
});
test("expanded details show their full content, update aria-expanded and remove the preview", () => {
  layout.open = true;
  const html = renderToStaticMarkup(<ResultDetails title="App details" facts={facts}><p>All details</p></ResultDetails>);
  expect(html).toContain('aria-expanded="true"');
  expect(html).not.toContain('hidden=""');
  expect(html).not.toContain("details-preview");
  expect(html).toContain("All details");
});
