import { describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { COPY, POOL_STATUS_PATH, ROWS, TIMEOUT_MS, poolRows, readPoolStatus, type FetchFn, type PoolState } from "./poolStatus.ts";
import PoolStatus, { PoolStatusView } from "./PoolStatus.tsx";
import devHtml from "../../dev.html?raw";
import viteConfig from "../../vite.config.ts?raw";

// npm test. K23 (docs/plans/apk_lv4b_design.md sections 7 and 13.4): the development view of the App file worker pool. Rendered in node with
// renderToStaticMarkup, no DOM. Every request goes to a fake fetch; nothing here reaches the network.
const KEYS = ["pool_size", "started", "finished", "timed_out", "memory_killed", "crashed", "cancelled_running", "cancelled_waiting",
  "rejected_as_busy", "workers_restarted"];
const counts = (extra: Record<string, unknown> = {}) => ({ ...Object.fromEntries(KEYS.map((key, i) => [key, i * 3])), ...extra });

type Call = { path: string; signal: AbortSignal; cache: RequestCache };
function fakeFetch(answer: (call: Call) => Promise<{ status: number; json: () => Promise<unknown> }>) {
  const calls: Call[] = [];
  const fn: FetchFn = (path, init) => {
    const call = { path, ...init };
    calls.push(call);
    return answer(call);
  };
  return { fn, calls };
}
const answering = (status: number, body: unknown) => fakeFetch(async () => ({ status, json: async () => body }));
const onAbort = (signal: AbortSignal) => new Promise<never>((_, reject) => signal.addEventListener("abort", () => reject(signal.reason)));
const view = (state: PoolState) => renderToStaticMarkup(<PoolStatusView state={state} onRefresh={() => {}} />);
const plain = (html: string) => html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();

describe("K23 rows", () => {
  test("a 200 with the ten integer counts gives ten rows in the design's order", async () => {
    const { fn } = answering(200, counts());
    const state = await readPoolStatus(fn);
    expect(state.kind).toBe("ok");
    if (state.kind !== "ok") return;
    expect(state.rows.map((r) => r.key)).toEqual(KEYS);
    expect(state.rows.map((r) => r.value)).toEqual(KEYS.map((_, i) => i * 3));
    expect(state.rows.map((r) => r.label)).toEqual(["Worker processes alive", "Jobs started", "Jobs finished", "Stopped at the time limit",
      "Stopped at the memory limit", "Worker failures", "Cancelled while running", "Cancelled while waiting", "Refused as busy",
      "Workers replaced"]);
    const html = view(state);
    expect(html.match(/<tr>/g)).toHaveLength(10);
    const text = plain(html);
    let at = -1;
    for (const row of state.rows) {   // in order, each label followed by its own value
      const next = text.indexOf(`${row.label} ${row.value}`);
      expect(next).toBeGreaterThan(at);
      at = next;
    }
  });
  test("zeros show as zeros; extra keys are ignored", async () => {
    const zeros = Object.fromEntries(KEYS.map((key) => [key, 0]));
    const { fn } = answering(200, { ...zeros, queued_now: 7, note: "anything", nested: { a: 1 } });
    const state = await readPoolStatus(fn);
    expect(state).toEqual({ kind: "ok", rows: ROWS.map(([key, label]) => ({ key, label, value: 0 })) });
    const html = view(state);
    expect(html).not.toContain("queued_now");
    expect(html).not.toContain("anything");
  });
});

describe("K23 the other states", () => {
  test("a 404 gives DEV-OFF and no table", async () => {
    const { fn } = answering(404, { detail: "Not Found" });
    const state = await readPoolStatus(fn);
    expect(state).toEqual({ kind: "off" });
    const html = view(state);
    expect(html).toContain(COPY.off);
    expect(html).not.toContain("<table");
  });
  test("a 500, any other status, a network error or a timeout gives DEV-DOWN", async () => {
    for (const status of [500, 502, 201, 204, 403]) expect(await readPoolStatus(answering(status, counts()).fn)).toEqual({ kind: "down" });
    expect(await readPoolStatus(fakeFetch(async () => { throw new TypeError("Failed to fetch"); }).fn)).toEqual({ kind: "down" });
    // the timeout, real: the request never answers and the page's own signal ends it
    expect(await readPoolStatus(fakeFetch((call) => onAbort(call.signal)).fn, 20)).toEqual({ kind: "down" });
    // the timeout while the body is still arriving
    expect(await readPoolStatus(fakeFetch(async (call) => ({ status: 200, json: () => onAbort(call.signal) })).fn, 20)).toEqual({ kind: "down" });
    const html = view({ kind: "down" });
    expect(html).toContain(COPY.down);
    expect(html).not.toContain("<table");
  });
  test("a string, negative, fractional, missing or otherwise unreadable value gives DEV-ODD", async () => {
    const odd: unknown[] = [
      counts({ started: "3" }), counts({ finished: -1 }), counts({ crashed: 1.5 }), counts({ pool_size: null }), counts({ timed_out: true }),
      counts({ workers_restarted: 2 ** 53 }), counts({ cancelled_running: [1] }),
      Object.fromEntries(KEYS.slice(1).map((key) => [key, 0])),   // pool_size missing
      [], null, "counts", 42,
    ];
    for (const body of odd) expect(await readPoolStatus(answering(200, body).fn)).toEqual({ kind: "odd" });
    expect(await readPoolStatus(fakeFetch(async () => ({ status: 200, json: async () => { throw new SyntaxError("not JSON"); } })).fn))
      .toEqual({ kind: "odd" });
    expect(poolRows(Object.create({ started: 1 }))).toBeNull();   // only the object's own keys count
    const html = view({ kind: "odd" });
    expect(html).toContain(COPY.odd);
    expect(html).not.toContain("<table");
  });
  test("loading shows DEV-LOADING; the heading, the intro and the Refresh button are on every state", () => {
    expect(view({ kind: "loading" })).toContain(COPY.loading);
    expect(view({ kind: "loading" })).toMatch(/<button[^>]*disabled=""[^>]*>Refresh<\/button>/);
    for (const state of [{ kind: "off" }, { kind: "down" }, { kind: "odd" }, { kind: "ok", rows: [] }] as PoolState[]) {
      const html = view(state);
      expect(html).toContain(`>${COPY.heading}</h1>`);
      expect(html).toContain(COPY.intro);
      expect(html).toMatch(/<button type="button" class="ghost">Refresh<\/button>/);
    }
  });
});

describe("K23 requests", () => {
  test("readPoolStatus requests only the development endpoint, once per call, with a timeout and no cache", async () => {
    const { fn, calls } = answering(200, counts());
    await readPoolStatus(fn);
    expect(calls.map((c) => c.path)).toEqual([POOL_STATUS_PATH]);
    expect(POOL_STATUS_PATH).toBe("/api/dev/apk-pool");
    await readPoolStatus(fn);   // Refresh
    expect(calls.map((c) => c.path)).toEqual([POOL_STATUS_PATH, POOL_STATUS_PATH]);
    expect(calls.every((c) => c.signal instanceof AbortSignal && c.cache === "no-store")).toBe(true);
    expect(TIMEOUT_MS).toBe(5_000);
  });
  test("the page renders loading first and sends nothing until it is mounted (no request during a render, no timer)", () => {
    const read = vi.fn(async (): Promise<PoolState> => ({ kind: "off" }));
    const html = renderToStaticMarkup(<PoolStatus read={read} />);
    expect(html).toContain(COPY.loading);
    expect(read).not.toHaveBeenCalled();
  });
});

describe("K23 development only", () => {
  const SOURCES: Record<string, string> = {
    ...import.meta.glob<string>(["./*.ts", "./*.tsx", "!./*.test.*"], { query: "?raw", import: "default", eager: true }),
    "dev.html": devHtml,
  };
  const APP: Record<string, string> = {
    ...import.meta.glob<string>(["../*.ts", "../*.tsx", "../components/*.tsx", "../lib/*.ts", "../lib/*.tsx", "!../**/*.test.*"],
      { query: "?raw", import: "default", eager: true }),
  };
  test("the build input is index.html alone, and nothing in the app links to the development page or its endpoint", () => {
    expect(viteConfig).not.toMatch(/\binput\b|dev\.html|rollupOptions|rolldownOptions/);
    expect(Object.keys(APP).length).toBeGreaterThan(30);
    const hits = Object.entries(APP).filter(([, text]) => /dev\.html|\/api\/dev|src\/dev\//.test(text)).map(([file]) => file);
    expect(hits).toEqual([]);
  });
  test("the page: its own title, no inline style or script, no colour literal anywhere in its files, formal copy", () => {
    expect(Object.keys(SOURCES).sort()).toEqual(["./PoolStatus.tsx", "./main.tsx", "./poolStatus.ts", "dev.html"]);
    expect(devHtml).toContain("<title>Scam Shield development view</title>");
    expect(devHtml).toContain('<html lang="en">');
    expect(devHtml).toContain('<script type="module" src="/src/dev/main.tsx"></script>');
    expect(devHtml).not.toMatch(/<style|style=|<script>/);
    const COLOUR = /#[0-9a-f]{3,8}\b|\brgba?\(\s*[\d.]|\bhsla?\(\s*[\d.]|\b0x[0-9a-f]{6}\b|\boklch\(|\bstyle=\{/gi;   // vitest Y5's pattern, plus inline styles
    const hits = Object.entries(SOURCES).flatMap(([file, text]) => (text.match(COLOUR) ?? []).map((m) => `${file}: ${m}`));
    expect(hits).toEqual([]);
    for (const text of [...Object.values(COPY), ...ROWS.map(([, label]) => label)]) expect(text).not.toMatch(/['’]/);   // no contractions
  });
});
