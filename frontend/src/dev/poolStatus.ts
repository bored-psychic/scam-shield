/* Lv4b development view of the App file worker pool (docs/plans/apk_lv4b_design.md section 7, OD1 A). The pure logic; the view is
   PoolStatus.tsx and the page is frontend/dev.html.
   - Development only. Vite's dev server serves /dev.html; `vite build` builds index.html only (vite.config.ts names no other input), so the
     built app has no development page, and nothing in the app links to it.
   - Read-only. One GET to the development endpoint on load and one per press of Refresh, no timer, each with a 5 s timeout. It never
     requests any other path.
   - Integer counts only. The endpoint answers 404 unless the API runs with SHIELD_DEV_ENDPOINTS=1; a value that is not a non-negative
     integer is never shown. No file data reaches this page. */

export const POOL_STATUS_PATH = "/api/dev/apk-pool";
export const TIMEOUT_MS = 5_000;

export type PoolKey =
  | "pool_size" | "started" | "finished" | "timed_out" | "memory_killed" | "crashed"
  | "cancelled_running" | "cancelled_waiting" | "rejected_as_busy" | "workers_restarted";

// The rows in the design's order (tests/test_apk_lv4b.py K22 reads the keys from this list).
export const ROWS: ReadonlyArray<readonly [PoolKey, string]> = [
  ["pool_size", "Worker processes alive"],
  ["started", "Jobs started"],
  ["finished", "Jobs finished"],
  ["timed_out", "Stopped at the time limit"],
  ["memory_killed", "Stopped at the memory limit"],
  ["crashed", "Worker failures"],
  ["cancelled_running", "Cancelled while running"],
  ["cancelled_waiting", "Cancelled while waiting"],
  ["rejected_as_busy", "Refused as busy"],
  ["workers_restarted", "Workers replaced"],
];

// Copy ids DEV-H1, DEV-INTRO, DEV-REFRESH, DEV-LOADING, DEV-OFF, DEV-DOWN, DEV-ODD.
export const COPY = {
  heading: "App file workers",
  intro: "Development view. Counts since the API started. No file data is shown.",
  refresh: "Refresh",
  loading: "Reading the counts.",
  off: "Development endpoints are off. Start the API with SHIELD_DEV_ENDPOINTS=1 to see the counts.",
  down: "The API did not answer.",
  odd: "The API sent counts this page cannot read.",
} as const;

export type PoolRow = { key: PoolKey; label: string; value: number };
export type PoolState =
  | { kind: "loading" }
  | { kind: "off" }    // 404: the development endpoints are off
  | { kind: "down" }   // any other status, a network error or the timeout
  | { kind: "odd" }    // a 200 this page cannot read
  | { kind: "ok"; rows: PoolRow[] };

type Answer = Pick<Response, "status" | "json">;
export type FetchFn = (path: string, init: { signal: AbortSignal; cache: RequestCache }) => Promise<Answer>;

/** The ten rows in order, or null unless every known key holds a non-negative integer. Other keys are ignored. */
export function poolRows(value: unknown): PoolRow[] | null {
  if (typeof value !== "object" || value === null || Array.isArray(value)) return null;
  const counts = value as Record<string, unknown>;
  const rows: PoolRow[] = [];
  for (const [key, label] of ROWS) {
    const count = Object.hasOwn(counts, key) ? counts[key] : undefined;
    if (typeof count !== "number" || !Number.isSafeInteger(count) || count < 0) return null;
    rows.push({ key, label, value: count });
  }
  return rows;
}

/** One request to the development endpoint, read into a page state. Never throws. */
export async function readPoolStatus(fetchFn: FetchFn = (path, init) => fetch(path, init), timeoutMs = TIMEOUT_MS): Promise<PoolState> {
  const signal = AbortSignal.timeout(timeoutMs);
  let answer: Answer;
  try {
    answer = await fetchFn(POOL_STATUS_PATH, { signal, cache: "no-store" });
  } catch {
    return { kind: "down" };
  }
  if (answer.status === 404) return { kind: "off" };
  if (answer.status !== 200) return { kind: "down" };
  let body: unknown;
  try {
    body = await answer.json();
  } catch {
    return { kind: signal.aborted ? "down" : "odd" };   // the timeout while the body arrives, else a body that is not JSON
  }
  const rows = poolRows(body);
  return rows ? { kind: "ok", rows } : { kind: "odd" };
}
