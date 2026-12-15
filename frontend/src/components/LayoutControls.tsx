import { useState } from "react";
import type { Theme } from "../lib/theme";
import InboxOpacitySlider from "./InboxOpacitySlider";

export type Placement = { x: number; y: number; size: number };
type Layout = { earth: Placement; checker: Placement; inboxOpacity: number };
export const basePlacement: Placement = { x: 0, y: 0, size: 100 };
const minInboxOpacity = 0;
const maxInboxOpacity = 100;
const defaults: Layout = { earth: basePlacement, checker: basePlacement, inboxOpacity: 20 };
const storageKey = "scam-shield-home-layout-v1";
const axes = ["x", "y", "size"] as const;

function limits(axis: keyof Placement) {
  return axis === "size" ? [40, 180] : [-100, 100];
}

function load(): Layout {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) ?? "null");
    const result: Layout = { ...defaults, earth: { ...defaults.earth }, checker: { ...defaults.checker } };
    for (const group of ["earth", "checker"] as const) {
      for (const axis of axes) {
        const value = saved?.[group]?.[axis];
        const [min, max] = limits(axis);
        if (Number.isFinite(value)) result[group][axis] = Math.max(min, Math.min(max, value));
      }
    }
    // Older saved layouts inherit the new opacity while retaining their placements.
    if (Number.isFinite(saved?.inboxOpacityPercent)) {
      result.inboxOpacity = Math.max(minInboxOpacity, Math.min(maxInboxOpacity, saved.inboxOpacityPercent));
    }
    return result;
  } catch { return defaults; }
}

export function useHomeLayout() {
  const [layout, setLayout] = useState(load);
  function changeLayout(next: Layout) {
    setLayout(next);
    try {
      if (next === defaults) localStorage.removeItem(storageKey);
      else {
        const { inboxOpacity, ...placement } = next;
        localStorage.setItem(storageKey, JSON.stringify({ ...placement, inboxOpacityPercent: inboxOpacity }));
      }
    } catch { /* Storage may be blocked. */ }
  }
  return [layout, changeLayout] as const;
}

export default function LayoutControls({ layout, change, theme }: { layout: Layout; change: (value: Layout) => void; theme: Theme }) {
  const [opened, setOpened] = useState(false);
  return <details className="layout-controls" onToggle={event => { if (event.currentTarget.open) setOpened(true); }}>
    <summary>Layout</summary>
    <div className="layout-panel">
      {theme === "light" && <InboxOpacitySlider value={layout.inboxOpacity} min={minInboxOpacity} max={maxInboxOpacity} renderGlass={opened}
        onChange={inboxOpacity => change({ ...layout, inboxOpacity })} />}
      {(["earth", "checker"] as const).map(group => {
        const title = group === "earth" ? "Earth" : "Text box";
        return <fieldset key={group}><legend>{title}</legend>
          {axes.map(axis => {
            const [min, max] = limits(axis);
            const label = axis === "size" ? "Size" : axis.toUpperCase();
            const value = layout[group][axis];
            const unit = axis === "size" ? "%" : axis === "x" ? "vw" : "vh";
            return <label key={axis}><span>{label}</span>
              <input type="range" aria-label={title + " " + label} min={min} max={max} value={value}
                aria-valuetext={value + unit} onChange={event => change({ ...layout,
                  [group]: { ...layout[group], [axis]: event.target.valueAsNumber } })} />
              <output>{value}{unit}</output></label>;
          })}
        </fieldset>;
      })}
      <button type="button" onClick={() => change(defaults)}>Reset layout</button>
    </div>
  </details>;
}
