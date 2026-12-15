import { afterEach, beforeEach, describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import Result from "../components/Result";
import type { Report, ReviewStatus, WebReviews } from "../types/report";
import { applyReviewStatus, ensureReviewTicket, useReviewPolling, pendingReviewTicket, pollReviews } from "./reviews";
import rawReviews from "./__fixtures__/reviews.json";
import rawReports from "./__fixtures__/reports.json";

const states = rawReviews as Record<keyof typeof rawReviews, ReviewStatus>;
const base = (rawReports.find(f => f.label === "defanged-link")!.report as unknown as Report);
const ticket = "fixture-review-ticket";
const domain = "shop.example";
const url = `https://${domain}/`;
const disclosure = `Google search via DataForSEO: '${domain} reviews'`;
const advice = ["Suspicious-link advice from the status endpoint."];
const warning = { ...states.warning, advice };

function withReviews(review?: WebReviews, reasons: string[] = []): Report {
  const child = base.children[0];
  return {
    ...base, level: "no_warning_signs", risk_score: 0, reasons, advice: ["Advice from the original check."],
    children: [{ ...child, level: "no_warning_signs", link: { ...child.link!, sent: [], web_reviews: review } }],
  };
}

const pending = (reasons?: string[], token = ticket) => withReviews({ ...states.pending, ticket: token }, reasons);
const view = (report: Report) => renderToStaticMarkup(<Result report={report} text={url} tab="link" onAgain={() => {}} />);
const visible = (html: string) => html.replace(/<dialog\b[\s\S]*?<\/dialog>/g, "").replace(/<span class="sr-only">[^<]*<\/span>/g, "");
const noteText = (html: string) => html.replace(/<!--.*?-->/g, "").replace(/&#x27;/g, "'");
const answer = (s: ReviewStatus, sent?: string) => Response.json(s, { headers: sent ? { "X-Shield-Review-Sent": sent } : {} });

describe("review status polling", () => {
  class Page extends EventTarget {
    hidden = false;
    hide(hidden: boolean) { this.hidden = hidden; this.dispatchEvent(new Event("visibilitychange")); }
  }
  let page: Page;
  beforeEach(() => {
    vi.useFakeTimers();
    page = new Page();
    vi.stubGlobal("document", page);
  });
  afterEach(() => {
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  test("polls every three seconds, in a fixed POST URL with only the ticket in the body", async () => {
    const fetch = vi.fn()
      .mockImplementationOnce(async () => answer(states.pending, disclosure))
      .mockImplementationOnce(async () => answer(warning, disclosure));
    vi.stubGlobal("fetch", fetch);
    const consoleCalls = (["log", "info", "debug", "warn", "error"] as const).map(name => vi.spyOn(console, name));
    const update = vi.fn();
    pollReviews(ticket, update);
    await vi.advanceTimersByTimeAsync(2_999);
    expect(fetch).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(update).toHaveBeenLastCalledWith(expect.objectContaining({ state: "pending" }), disclosure);
    await vi.advanceTimersByTimeAsync(2_999);
    expect(fetch).toHaveBeenCalledTimes(1);
    await vi.advanceTimersByTimeAsync(1);
    expect(update).toHaveBeenLastCalledWith(warning, disclosure);
    expect(fetch).toHaveBeenCalledTimes(2);
    for (const [path, init] of fetch.mock.calls as [string, RequestInit][]) {
      expect(path).toBe("/api/review-status");
      expect(path).not.toContain(ticket);
      expect(path).not.toContain(domain);
      expect(init.method).toBe("POST");
      expect(JSON.parse(String(init.body))).toEqual({ ticket });
    }
    for (const consoleCall of consoleCalls) expect(consoleCall).not.toHaveBeenCalled();
  });

  test("ends at 45 seconds and aborts a stuck request without overlapping it", async () => {
    const fetch = vi.fn((_path: string, _init: RequestInit) => new Promise<Response>(() => {}));
    vi.stubGlobal("fetch", fetch);
    const update = vi.fn();
    pollReviews(ticket, update);
    await vi.advanceTimersByTimeAsync(44_999);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(update).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(update).toHaveBeenCalledExactlyOnceWith(null, null);
    expect(fetch.mock.calls[0][1].signal!.aborted).toBe(true);
    await vi.advanceTimersByTimeAsync(30_000);
    expect(fetch).toHaveBeenCalledTimes(1);
  });

  test.each(["warning", "no_warning", "limited", "error", "disabled", "ineligible"] as const)("stops on %s", async key => {
    const fetch = vi.fn(async () => answer(key === "warning" ? warning : states[key]));
    vi.stubGlobal("fetch", fetch);
    const update = vi.fn();
    pollReviews(ticket, update);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(update).toHaveBeenCalledExactlyOnceWith(expect.objectContaining({ state: states[key].state }), null);
  });

  test.each([404, 422, 502])("ends with the fixed error on HTTP %i", async status => {
    const fetch = vi.fn(async () => Response.json({ state: "unknown" }, { status }));
    vi.stubGlobal("fetch", fetch);
    const update = vi.fn();
    pollReviews(ticket, update);
    await vi.advanceTimersByTimeAsync(60_000);
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(update).toHaveBeenCalledExactlyOnceWith(null, null);
  });

  test("pauses while hidden, aborts the in-flight request and resumes inside the same window", async () => {
    let complete!: (response: Response) => void;
    const fetch = vi.fn((_path: string, _init: RequestInit) => new Promise<Response>(resolve => { complete = resolve; }));
    vi.stubGlobal("fetch", fetch);
    page.hide(true);
    const update = vi.fn();
    const stop = pollReviews(ticket, update);
    await vi.advanceTimersByTimeAsync(6_000);
    expect(fetch).not.toHaveBeenCalled();
    page.hide(false);
    await vi.advanceTimersByTimeAsync(3_000);
    page.hide(true);
    expect(fetch.mock.calls[0][1].signal!.aborted).toBe(true);
    complete(answer(warning));
    await vi.advanceTimersByTimeAsync(6_000);
    expect(update).not.toHaveBeenCalled();
    expect(fetch).toHaveBeenCalledTimes(1);
    page.hide(false);
    await vi.advanceTimersByTimeAsync(3_000);
    expect(fetch).toHaveBeenCalledTimes(2);
    stop();
  });

});

describe("review result on a link", () => {
  test("polling needs a pending ticket on a standalone link, and cannot update another check", () => {
    const old = pending(), current = pending([], "another-ticket");
    expect(pendingReviewTicket(old)).toBe(ticket);
    expect(pendingReviewTicket(withReviews(states.pending))).toBeUndefined();
    expect(pendingReviewTicket(withReviews({ ...states.warning, ticket }))).toBeUndefined();
    expect(pendingReviewTicket({ ...old, input: "message" })).toBeUndefined();
    expect(pendingReviewTicket({ ...old, children: [...old.children, ...old.children] })).toBeUndefined();
    expect(applyReviewStatus(current, ticket, warning, disclosure)).toBe(current);
  });

  test("raises a clean result and the link child to Suspicious with the server's advice", () => {
    const report = pending(["Existing reason"]);
    const updated = applyReviewStatus(report, ticket, warning, disclosure);
    expect([updated.level, updated.children[0].level, updated.risk_score]).toEqual(["suspicious", "suspicious", 30]);
    expect(updated.advice).toEqual(advice);
    expect(updated.reasons).toEqual(["Existing reason", ...states.warning.reasons]);
    expect(updated.children[0].link!.web_reviews).not.toHaveProperty("ticket");
    expect(report.level).toBe("no_warning_signs");
    expect(report.reasons).toEqual(["Existing reason"]);
    expect(noteText(visible(view(updated)))).toContain('aria-valuenow="30"');
  expect(noteText(view(updated))).toContain("Trustpilot: 1.9 from 25 reviews");
  expect(noteText(visible(view(updated)))).not.toContain("Trustpilot: 1.9 from 25 reviews");
  });

  test.each([["suspicious", 48], ["likely_scam", 81]] as const)("preserves the %s verdict, meter and advice", (level, risk_score) => {
    const start = pending();
    const report = { ...start, level, risk_score, children: [{ ...start.children[0], level }] };
    const updated = applyReviewStatus(report, ticket, warning, disclosure);
    expect([updated.level, updated.children[0].level, updated.risk_score]).toEqual([level, level, risk_score]);
    expect(updated.advice).toBe(report.advice);
  });

  test.each([2, 3])("uses only free reason slots with %i existing reasons and shows overflow inside Website details", count => {
    const original = ["First reason", "Second reason", "Third reason"].slice(0, count);
    const updated = applyReviewStatus(pending(original), ticket, warning, disclosure);
    const html = view(updated), surface = visible(html);
    expect(updated.reasons).toEqual([...original, ...states.warning.reasons.slice(0, 3 - count)]);
    for (const line of states.warning.reasons.slice(0, 3 - count)) expect(surface).toContain(`<h3>${line}</h3>`);
    for (const line of states.warning.reasons.slice(3 - count)) {
      expect(surface).not.toContain(line);
      expect(html).toMatch(/<details class="facts" open="">/);
      expect(html).toMatch(/<details class="facts" open="">[\s\S]*?<strong>Public reviews<\/strong>/);
      expect(html).toContain(`<div>${line}</div>`);
    }
  });

  test("records the exact disclosure once when first returned, even across multiple pending responses", () => {
    const first = applyReviewStatus(pending(), ticket, states.pending, disclosure);
    expect(first.children[0].link!.sent).toEqual([disclosure]);
    const again = applyReviewStatus(first, ticket, states.pending, disclosure);
    expect(again).toBe(first);
    const ready = applyReviewStatus(again, ticket, warning, disclosure);
    expect(ready.children[0].link!.sent).toEqual([disclosure]);
    expect(noteText(view(ready))).toContain(`Sent off this device: ${disclosure}`);
    expect(view(ready)).not.toContain(ticket);
  });

  test.each([
    [states.pending, "Checking public reviews for this website…", ""],
    [states.no_warning, states.no_warning.reasons[0], "Public reviews checked."],
    [states.warning, states.warning.reasons[0], "Public reviews checked."],
    [states.limited, "Review checks have reached today's limit.", "Review checks have reached today's limit."],
    [states.error, "The review check could not be completed.", "The review check could not be completed."],
    [states.disabled, "", ""],
    [states.ineligible, "", ""],
    [undefined, "", ""],
  ] as const)("keeps the registrar preview and confines the full %s section to Website details", (status, copy, preview) => {
    const report = withReviews(status);
    report.children[0].link!.facts = [
      ["lists", "Scam lists", "No listing"],
      ["popularity", "Popularity", "Outside the top million"],
      ["age", "Registered", "9 months ago"],
      ["registrar", "Registrar", "Example registrar"],
    ].map(([key, label, value]) => ({
      key, label, value, status: "ok",
      effect: "neutral", why: null, sent: null, source: null,
    }));
    const html = noteText(view(report)), surface = visible(html);
    expect([...surface.matchAll(/<dt>([^<]*)<\/dt>/g)].map(match => match[1])).toEqual(["Scam lists", "Popularity", "Registered", "Registrar"]);
    expect(surface).not.toContain("<strong>Public reviews</strong>");
    expect(surface).not.toContain("Trustpilot:");
    const statuses = [...surface.matchAll(/<div class="note" role="status">([^<]*)<\/div>/g)];
    expect(statuses.map(match => match[1])).toEqual(preview ? [preview] : []);
    if (preview) expect(statuses[0].index).toBeGreaterThan(surface.indexOf("<dt>Registrar</dt>"));
    if (copy) {
      expect(html).toMatch(/<details class="facts" open="">[\s\S]*?<div class="note" role="status" aria-live="polite" aria-atomic="true"><strong>Public reviews<\/strong>/);
      expect(html).toContain(`<div>${copy}</div>`);
      if (preview !== copy) expect(surface).not.toContain(copy);
    } else expect(html).not.toContain("<strong>Public reviews</strong>");
    if (status?.state === "ready") {
      for (const line of status.reasons) expect(html).toContain(`<div>${line}</div>`);
    }
  });

  test("maps a timeout to the same error state and leaves the original verdict intact", () => {
    const updated = applyReviewStatus(pending(), ticket, null, null);
    expect(updated.level).toBe("no_warning_signs");
    expect(noteText(visible(view(updated)))).toContain("The review check could not be completed.");
  });

  test.each([states.disabled, states.ineligible, undefined])("renders no review UI for %s", status => {
    expect(view(withReviews(status))).toBe(view(withReviews()));
  });
});

const reviewEffects = vi.hoisted(() => ({ capture: null as null | ((effect: () => void | (() => void)) => void) }));
vi.mock("react", async importOriginal => {
  const react = await importOriginal<typeof import("react")>();
  return {
    ...react,
    useEffect: (effect: () => void | (() => void), deps?: readonly unknown[]) =>
      reviewEffects.capture ? reviewEffects.capture(effect) : react.useEffect(effect, deps),
    useLayoutEffect: (effect: () => void | (() => void), deps?: readonly unknown[]) =>
      reviewEffects.capture ? reviewEffects.capture(effect) : react.useLayoutEffect(effect, deps),
    useRef: <T,>(value: T) => reviewEffects.capture ? { current: value } : react.useRef(value),
  };
});

describe("review deadline from the first answer", () => {
  const checking = "Checking public reviews for this website…";
  const failure = "The review check could not be completed.";
  let page: EventTarget & { hidden: boolean };

  beforeEach(() => {
    vi.useFakeTimers();
    page = Object.assign(new EventTarget(), { hidden: false });
    vi.stubGlobal("document", page);
    vi.stubGlobal("window", new EventTarget());
  });
  afterEach(() => {
    reviewEffects.capture = null;
    vi.clearAllTimers();
    vi.useRealTimers();
    vi.unstubAllGlobals();
  });

  function assertFailure(report: Report) {
    expect(report.children[0].link!.web_reviews?.state).toBe("error");
    const markup = noteText(view(report));
    expect(visible(markup)).toContain(failure);
    expect(markup).toContain("<div>" + failure + "</div>");
    expect(markup).not.toContain(checking);
  }

  function bind(report: Report, active: boolean, deadline: number, run = { current: 1 }) {
    let current = report;
    let cleanup: void | (() => void);
    reviewEffects.capture = effect => { cleanup = effect(); };
    useReviewPolling(pendingReviewTicket(report), run, update => {
      current = (typeof update === "function" ? update(current) : update)!;
    }, active, deadline);
    reviewEffects.capture = null;
    return {
      report: () => current,
      replace: (replacement: Report) => { current = replacement; },
      stop: () => { cleanup?.(); },
    };
  }

  test("completes a first answer received after navigation without sending status requests", async () => {
    const fetch = vi.fn(async () => answer(states.pending));
    vi.stubGlobal("fetch", fetch);
    const bound = bind(pending(), false, Date.now() + 45_000);
    await vi.advanceTimersByTimeAsync(44_999);
    expect(bound.report().children[0].link!.web_reviews?.state).toBe("pending");
    expect(fetch.mock.calls.length).toBe(0);
    await vi.advanceTimersByTimeAsync(1);
    assertFailure(bound.report());
  });

  test("restoring a pending report after its cutoff finishes before it can be shown", async () => {
    const deadline = Date.now() + 45_000;
    const fetch = vi.fn(async () => answer(states.pending));
    vi.stubGlobal("fetch", fetch);
    await vi.advanceTimersByTimeAsync(46_000);
    const bound = bind(pending(), true, deadline);
    assertFailure(bound.report());
    expect(fetch).not.toHaveBeenCalled();
  });

  test("a hidden page keeps the deadline, and a superseded answer cannot affect a new check", async () => {
    const fetch = vi.fn(() => new Promise<Response>(() => {}));
    vi.stubGlobal("fetch", fetch);
    page.hidden = true;
    const original = bind(pending(), true, Date.now() + 45_000);
    await vi.advanceTimersByTimeAsync(45_000);
    assertFailure(original.report());
    expect(fetch).not.toHaveBeenCalled();

    const run = { current: 1 };
    const abandoned = bind(pending(), true, Date.now() + 45_000, run);
    const replacement = pending([], "replacement");
    ++run.current;
    abandoned.replace(replacement);
    await vi.advanceTimersByTimeAsync(45_000);
    expect(abandoned.report()).toBe(replacement);
  });

  test("page restoration checks the elapsed wall time even if timers were suspended", () => {
    const fetch = vi.fn(async () => answer(states.pending));
    vi.stubGlobal("fetch", fetch);
    const deadline = Date.now() + 45_000;
    const bound = bind(pending(), true, deadline);
    vi.setSystemTime(deadline + 1);
    window.dispatchEvent(new Event("pageshow"));
    assertFailure(bound.report());
    expect(fetch).not.toHaveBeenCalled();
  });

  test.each([
    ["404", () => Response.json({ state: "unknown" }, { status: 404 })],
    ["unknown state", () => Response.json({ ...states.pending, state: "unknown" })],
    ["invalid counts on pending", () => Response.json({ ...states.pending, counts: "invalid" })],
    ["disabled after pending", () => answer(states.disabled)],
    ["ineligible after pending", () => answer(states.ineligible)],
  ])("%s replaces Checking in the tile and dialog on the first poll", async (_name, response) => {
    vi.stubGlobal("fetch", vi.fn(async () => response()));
    const bound = bind(pending(), true, Date.now() + 45_000);
    expect(view(bound.report())).toContain(checking);
    await vi.advanceTimersByTimeAsync(3_000);
    assertFailure(bound.report());
  });

  test("a pending first answer without a usable ticket draws the shared failure state", () => {
    const report = withReviews({ ...states.pending, ticket: "" });
    assertFailure(ensureReviewTicket(report));
  });
});
