import { useEffect, useLayoutEffect, useRef, type KeyboardEvent } from "react";
import gsap from "gsap";
import { mayAnimate, onSwitchStart } from "../lib/motion";
import { TAB_NAME, TABS, type TabKey } from "../lib/tabs";
import Light from "./Light";
import TabIcon from "./TabIcon";

type Props = { tab: TabKey; onSelect: (k: TabKey) => void };

/* The four tabs, the WAI-ARIA tabs pattern (plan 6.1): a tablist of buttons with aria-selected and aria-controls, arrow keys move between the tabs
   and select them, Home / End jump, only the selected tab is in the Tab order. The selected pill is one element behind the buttons, moved with a
   transform. On phones the pill follows the selected tab across a two-column grid. */
export default function TabRow({ tab, onSelect }: Props) {
  const row = useRef<HTMLDivElement>(null), thumb = useRef<HTMLSpanElement>(null);
  const shown = useRef(tab), slide = useRef<gsap.core.Tween | null>(null);

  const button = (k: TabKey) => row.current?.querySelector<HTMLElement>(`#tab-${k}`) ?? null;
  const thumbBox = (on: HTMLElement) => ({ x: on.offsetLeft, y: on.offsetTop, width: on.offsetWidth, height: on.offsetHeight });
  const placeNow = (k: TabKey) => {   // no motion: the first paint, the fonts arriving, a new width
    const on = button(k);
    if (!thumb.current || !on) return;
    slide.current?.kill(); slide.current = null;
    gsap.set(thumb.current, thumbBox(on));
  };

  useLayoutEffect(() => {
    const was = shown.current;
    shown.current = tab;
    const on = button(tab);
    if (was === tab || !on || !thumb.current || !mayAnimate()) { placeNow(tab); return; }
    slide.current?.kill();
    slide.current = gsap.to(thumb.current, { ...thumbBox(on), duration: .55, ease: "power4.out", onComplete: () => { slide.current = null; } });
  }, [tab]);

  useEffect(() => {
    const el = row.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    const ro = new ResizeObserver(() => placeNow(shown.current));   // the fonts or the width change the tabs' sizes
    ro.observe(el);
    for (const b of el.querySelectorAll(".tab")) ro.observe(b);
    const off = onSwitchStart(() => { if (slide.current) placeNow(shown.current); });   // a theme switch starting: straight to the end
    return () => { ro.disconnect(); off(); slide.current?.kill(); };
  }, []);

  const onKeyDown = (e: KeyboardEvent, i: number) => {
    const next = e.key === "ArrowRight" ? TABS[(i + 1) % TABS.length] : e.key === "ArrowLeft" ? TABS[(i - 1 + TABS.length) % TABS.length]
      : e.key === "Home" ? TABS[0] : e.key === "End" ? TABS[TABS.length - 1] : null;
    if (!next) return;
    e.preventDefault();
    onSelect(next);
    button(next)?.focus();
  };

  return (
    <div className="tabs" ref={row} role="tablist" aria-label="What do you want to check?">
      <span className="tabthumb" ref={thumb} aria-hidden="true" />
      {TABS.map((k, i) => (
        <button key={k} type="button" role="tab" id={`tab-${k}`} aria-controls={`panel-${k}`} aria-selected={k === tab} tabIndex={k === tab ? 0 : -1}
          className="tab" onClick={() => onSelect(k)} onKeyDown={(e) => onKeyDown(e, i)}>
          <Light />
          <TabIcon tab={k} />
          <span className="wgt" data-label={TAB_NAME[k]}>{TAB_NAME[k]}</span>
        </button>
      ))}
    </div>
  );
}
