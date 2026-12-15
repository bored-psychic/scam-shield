import { describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Report } from "../types/report";
import Result from "../components/Result";
import { paymentHasMore, paymentPreviewRows, splitUpiId } from "./payment";
import payments from "./__fixtures__/payments.json";

// npm test. The Payment tile for a UPI ID previews Name part, Handle and Account owner, read from the ID string and the Report's own facts.
vi.mock("../components/Tip", () => ({ default: () => null }));
const FIX = payments as unknown as { label: string; text: string; report: Report }[];
const by = (label: string) => FIX.find((f) => f.label === label)!;
const surface = (html: string) => html.replace(/<dialog\b[\s\S]*?<\/dialog>/g, "");
const page = (report: Report, text: string) => renderToStaticMarkup(<Result report={report} text={text} onAgain={() => {}} tab="payment" noun="payment" />);
const tileOf = (html: string) => surface(html).split('class="rv-tile ').find((p) => p.includes("The payment request</h2>")) ?? "";
const rows = (tile: string) => [...tile.matchAll(/<dt>([^<]*)<\/dt><dd><span>([^<]*)<\/span>/g)].map((m) => [m[1], m[2].replace(/&#x27;/g, "'")]);
const OWNER = ["Account owner", "Only your payment app can show this"];

describe("P1 the UPI ID tile rows", () => {
  test("a normal ID with a known provider: Name part, Handle with provider, Account owner, in that order", () => {
    const f = by("mapped"), tile = tileOf(page(f.report, f.text));
    expect(rows(tile)).toEqual([["Name part", "testuser"], ["Handle", "@ybl · PhonePe"], OWNER]);
  });
  test("a handle the Report names no provider for: just @handle", () => {
    const f = by("unknown-handle");
    expect(rows(tileOf(page(f.report, f.text)))).toEqual([["Name part", "testuser"], ["Handle", "@zzbank"], OWNER]);
  });
  test("an ID that cannot be split: only the Account owner row", () => {
    for (const text of ["@@", "nohandle", "a@", "@b", "a b@ybl", "a@b@c"]) {
      expect(splitUpiId(text), text).toBeNull();
      expect(rows(tileOf(page(by("mapped").report, text))), text).toEqual([OWNER]);
    }
    expect(rows(tileOf(page(by("malformed").report, "@@")))).toEqual([OWNER]);
  });
  test("no ID text was sent: no preview", () => {
    expect(paymentPreviewRows(by("empty").report, "")).toEqual([]);
  });
  test("nothing is made up: no provider text unless the fact is ok", () => {
    const r = by("mapped").report;
    const skipped = { ...r, details: r.details && { ...r.details, facts: r.details.facts.map((x) => x.key === "handle" ? { ...x, status: "skipped" as const } : x) } };
    expect(paymentPreviewRows(skipped, "testuser@ybl")[1].value).toBe("@ybl");
  });
});

describe("P2 no preview for other inputs", () => {
  test("payment_request, payment_proof, qr and every non-payment fixture", () => {
    for (const f of FIX.filter((x) => x.report.input !== "upi_id")) {
      expect(paymentPreviewRows(f.report, f.text), f.label).toEqual([]);
      const html = surface(page(f.report, f.text));
      expect(html, f.label).not.toContain("Account owner");
      expect(html, f.label).not.toContain("rv-cue");
    }
  });
});

describe("P3 the cue", () => {
  test("shown, as plain text, when the dialog holds more than the tile", () => {
    const f = by("mapped"), html = page(f.report, f.text), tile = tileOf(html);
    expect(paymentHasMore(f.report)).toBe(true);
    expect(tile).toMatch(/<span class="rv-cue" id="([^"]+)">Details <span aria-hidden="true">›<\/span><\/span>/);
    const id = tile.match(/<span class="rv-cue" id="([^"]+)"/)![1];
    expect(tile).toContain(`aria-describedby="${id}"`);
    expect(tile).toContain("Checked on this device · nothing was stored");
    expect(html).toContain("Linked bank");   // the dialog still holds the full fact sheet
  });
  test("not shown when the dialog adds nothing", () => {
    const r = by("mapped").report;
    const only = { ...r, details: r.details && { ...r.details, facts: r.details.facts.filter((x) => x.key === "upi_id" || x.key === "handle") } };
    expect(paymentHasMore(only)).toBe(false);
    expect(tileOf(page(only, "testuser@ybl"))).not.toContain("rv-cue");
    expect(tileOf(page(only, "testuser@ybl"))).toContain("Account owner");
  });
  test("the tile's button is its only control", () => {
    const f = by("mapped"), tile = tileOf(page(f.report, f.text));
    expect(tile.match(/<button\b/g)).toHaveLength(1);
    expect(tile).not.toMatch(/<(a|input|select)\b/);
    const cue = tile.match(/<span class="rv-cue"[\s\S]*?<\/span><\/span>/)![0];
    expect(cue).not.toMatch(/<(a|button|input|select)\b/);
  });
});
