import { useCallback, useEffect, useRef, useState } from "react";
import { COPY, readPoolStatus, type PoolState } from "./poolStatus.ts";

/* Lv4b development view (dev.html only; logic and rules in poolStatus.ts). Existing tokens and classes only: no colour literal, no new
   font. */

type ViewProps = { state: PoolState; onRefresh: () => void };

export function PoolStatusView({ state, onRefresh }: ViewProps) {
  const message = state.kind === "loading" ? COPY.loading : state.kind === "off" ? COPY.off : state.kind === "down" ? COPY.down
    : state.kind === "odd" ? COPY.odd : null;
  return (
    <main>
      <div className="col">
        <section className="box grid gap-4 p-6">
          <h1 className="text-left text-2xl">{COPY.heading}</h1>
          <p className="m-0 text-muted">{COPY.intro}</p>
          <p className="m-0" role="status">{message}</p>
          {state.kind === "ok" && (
            <table className="w-full border-collapse">
              <tbody>
                {state.rows.map((row) => (
                  <tr key={row.key}>
                    <th scope="row" className="py-1 pr-4 text-left font-normal text-muted">{row.label}</th>
                    <td className="py-1 text-right font-mono tabular-nums">{row.value}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <div>
            <button type="button" className="ghost" onClick={onRefresh} disabled={state.kind === "loading"}>{COPY.refresh}</button>
          </div>
        </section>
      </div>
    </main>
  );
}

/** Reads the counts once on load and once per Refresh; an answer to an older request is dropped. */
export default function PoolStatus({ read = readPoolStatus }: { read?: () => Promise<PoolState> }) {
  const [state, setState] = useState<PoolState>({ kind: "loading" });
  const latest = useRef(0);
  const load = useCallback(() => {
    const id = ++latest.current;
    setState({ kind: "loading" });
    void read().then((next) => {
      if (id === latest.current) setState(next);
    });
  }, [read]);
  useEffect(load, [load]);
  return <PoolStatusView state={state} onRefresh={load} />;
}
