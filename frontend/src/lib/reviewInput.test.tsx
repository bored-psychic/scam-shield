import { Children, isValidElement, useLayoutEffect, type ReactNode } from "react";
import { afterEach, expect, test, vi } from "vitest";
import { check } from "../api";
import LinkBox from "../components/LinkBox";
import type { Report } from "../types/report";
import { automaticLiveOptions, useReviewPolling } from "./reviews";
import { NO_INPUTS, requestOf, SAMPLES, type Inputs, type TabKey } from "./tabs";
import apps from "./__fixtures__/apps.json";
import apk from "./__fixtures__/apk.json";
import rawReports from "./__fixtures__/reports.json";
import rawReviews from "./__fixtures__/reviews.json";

// Exercise the LinkBox handlers and real OCR client in Node, with effects inert and fetch mocked.
vi.mock("react", async importOriginal => ({
  ...await importOriginal<typeof import("react")>(),
  useRef: (current: unknown) => ({ current }),
  useState: (value: unknown) => [value, vi.fn()],
  useEffect: vi.fn(),
  useLayoutEffect: vi.fn(),
}));

const URL_TEXT = "https://shop.example/";
const base = rawReports.find(f => f.label === "defanged-link")!.report as unknown as Report;
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); vi.restoreAllMocks(); });

function mockApi() {
  const fetch = vi.fn(async (path: string, init: RequestInit) => {
    if (path === "/api/ocr") return Response.json({ text: URL_TEXT, dropped: 0, lines: [URL_TEXT] });
    const { kind } = JSON.parse(String(init.body));
    return Response.json(kind === "app" ? apps[0].report : kind === "apk" ? apk[0].report : base);
  });
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

function input(tree: ReactNode, type: "file" | "text"): { onChange: (event: unknown) => void } | undefined {
  if (!isValidElement<{ type?: string; onChange: (event: unknown) => void; children?: ReactNode }>(tree)) return;
  if (tree.type === "input" && tree.props.type === type) return tree.props;
  return Children.toArray(tree.props.children).map(node => input(node, type)).find(Boolean);
}

function linkBox() {
  let inputs = NO_INPUTS;
  const render = () => LinkBox({ inputs, patch: change => { inputs = { ...inputs, ...change }; },
    onSubmit() {}, inputRef: { current: null }, autoFocus: false });
  return { render, inputs: () => inputs };
}

function checkBodies(fetch: ReturnType<typeof mockApi>) {
  return fetch.mock.calls.filter(([path]) => path === "/api/check").map(([, init]) => JSON.parse(String(init.body)));
}

async function runChecks(tab: TabKey, inputs: Inputs, report = base) {
  const request = requestOf(tab, inputs)!;
  await check(request);
  await check(request, automaticLiveOptions(tab, inputs, report));
}

test.each(["insertText", "insertFromPaste"])("only the automatic live Link check opts in after %s", async inputType => {
  const fetch = mockApi(), box = linkBox();
  input(box.render(), "text")!.onChange({ target: { value: URL_TEXT }, nativeEvent: { inputType } });
  expect(box.inputs().linkSource).toBe("typed");
  await runChecks("link", box.inputs());
  await check(requestOf("link", box.inputs())!, { live: true, expand: [URL_TEXT] });
  expect(checkBodies(fetch)).toEqual([
    { kind: "auto", text: URL_TEXT },
    { kind: "auto", text: URL_TEXT, live: true, review_lookup: true },
    { kind: "auto", text: URL_TEXT, live: true, expand: [URL_TEXT] },
  ]);
  expect(fetch.mock.calls.map(([path]) => path)).toEqual(Array(3).fill("/api/check"));
});

test("OCR on Link keeps screenshot provenance until a subsequent hand edit", async () => {
  const fetch = mockApi(), box = linkBox();
  vi.spyOn(URL, "createObjectURL").mockReturnValue("blob:fixture");
  input(box.render(), "file")!.onChange({ target: { files: [new File(["fixture"], "fixture.png", { type: "image/png" })], value: "" } });
  await vi.waitFor(() => expect(box.inputs().linkSource).toBe("screenshot"));
  expect(box.inputs()).toMatchObject({ link: URL_TEXT, linkMode: "type" });
  await runChecks("link", box.inputs());
  input(box.render(), "text")!.onChange({ target: { value: URL_TEXT + "edited" }, nativeEvent: { inputType: "insertText" } });
  expect(box.inputs().linkSource).toBe("typed");
  await runChecks("link", box.inputs());
  expect(checkBodies(fetch).map(body => body.review_lookup)).toEqual([undefined, undefined, undefined, true]);
});

test("every other flow, Link samples and Link-tab prose omit the flag", async () => {
  const fetch = mockApi(), typed: Inputs = { ...NO_INPUTS, link: URL_TEXT, linkSource: "typed" };
  for (const [tab, changes] of [
    ["message", { sms: URL_TEXT }],
    ["message", { kind: "email", email: "Subject: Example\n\n" + URL_TEXT }],
    ["payment", { upi: "sample@ybl" }],
    ["app", { appName: "Example app" }],
    ["app", { appMode: "questionnaire", deliverySource: "website", context: "website" }],
    ["link", SAMPLES.find(sample => sample.tab === "link")!.set],
    ["link", { link: "Please check " + URL_TEXT }],
    ["link", { link: URL_TEXT + " https://elsewhere.example/" }],
  ] as [TabKey, Partial<Inputs>][]) {
    await runChecks(tab, { ...typed, ...changes });
  }
  expect(requestOf("payment", { ...typed, payMode: "qr" })).toBeNull();
  await check({ kind: "qr" }, { live: true, reviewLookup: true });
  await check({ kind: "payment_proof" }, { live: true, reviewLookup: true });
  expect(checkBodies(fetch).every(body => !("review_lookup" in body))).toBe(true);
});

test.each(["new check", "leaving the result", "unmount"])("review effect stops on %s and ignores a late response", async action => {
  vi.useFakeTimers();
  vi.stubGlobal("document", Object.assign(new EventTarget(), { hidden: false }));
  let complete!: (response: Response) => void;
  const fetch = vi.fn<(_path: string, _init: RequestInit) => Promise<Response>>()
    .mockImplementationOnce(() => new Promise<Response>(resolve => { complete = resolve; }))
    .mockResolvedValue(Response.json(rawReviews.no_warning));
  vi.stubGlobal("fetch", fetch);
  const updateReport = vi.fn(), run = { current: 1 };
  const effect: { cleanup?: () => void } = {};
  const cutoff = Date.now() + 45_000;
  function commit(ticket?: string, active = true, deadline = cutoff) {
    useReviewPolling(ticket, run, updateReport, active, deadline);
    effect.cleanup?.();
    effect.cleanup = vi.mocked(useLayoutEffect).mock.lastCall![0]() || undefined;
  }
  commit("first-ticket");
  await vi.advanceTimersByTimeAsync(3_000);
  const deliverLate = complete;
  if (action === "new check") {
    run.current++;
    commit();
    commit("replacement-ticket", true, Date.now() + 45_000);
  } else if (action === "leaving the result") commit("first-ticket", false);
  else effect.cleanup?.();
  expect(fetch.mock.calls[0][1].signal!.aborted).toBe(true);
  deliverLate(Response.json({ ...rawReviews.warning, advice: ["Suspicious-link advice."] }));
  await vi.advanceTimersByTimeAsync(3_000);
  if (action === "new check") {
    expect(fetch).toHaveBeenCalledTimes(2);
    expect(JSON.parse(String(fetch.mock.calls[1][1].body))).toEqual({ ticket: "replacement-ticket" });
    expect(updateReport).toHaveBeenCalledTimes(1);
  } else {
    expect(fetch).toHaveBeenCalledTimes(1);
    expect(updateReport).not.toHaveBeenCalled();
  }
});
