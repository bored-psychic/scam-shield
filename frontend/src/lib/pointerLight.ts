import { onSwitchEnd, onSwitchStart } from "./motion";

/* One pointermove listener and one frame callback for the page. The light's spot and rim are positioned
   in local coordinates, so they move with the glass. Result geometry is cached independently of tilt
   and lift. Home widgets retain their frame-by-frame tracking during GSAP motion. */
export const REACH = 247;   // px: the gradient's radius
export const POINTER_LIGHT_MEDIA = "(hover: hover) and (width > 640px)";
export const RESULT_TILT_MEDIA = `${POINTER_LIGHT_MEDIA} and (prefers-reduced-motion: no-preference)`;

export const DEFAULT_TILT = { strength: 4.5, smoothing: 0.1, perspective: 900 } as const;   // degrees per axis, seconds, px
type TiltConfig = { -readonly [K in keyof typeof DEFAULT_TILT]: number };
const tiltConfig: TiltConfig = { ...DEFAULT_TILT };
const SETTLED = 0.01;   // degrees

export function setTiltConfig(values: TiltConfig) {
  Object.assign(tiltConfig, values);
  if (have) schedule();
}

type Tilt = { box: HTMLElement; x: number; y: number };
type Widget = {
  host: HTMLElement; spot: HTMLElement; rim: HTMLElement; wedge: HTMLElement; shown: boolean; size: number;
  result: HTMLElement | null; rect?: DOMRect; tilt: Tilt | null;
};
const byBox = new Map<HTMLElement, Widget>();
const onScreen = new Set<Widget>();
let seen: IntersectionObserver | null = null;
let layout: ResizeObserver | null = null, content: MutationObserver | null = null, resultCount = 0;
let stopEnd: (() => void) | null = null, stopStart: (() => void) | null = null;
let px = 0, py = 0, have = false, queued = 0;
let frameTime: number | null = null;
let geometryDirty = false, lightDirty = false;

const schedule = () => {
  if (queued) return;
  frameTime ??= performance.now();
  queued = requestAnimationFrame(frame);
};
const invalidate = () => { geometryDirty = lightDirty = true; if (have) schedule(); };

function hide(w: Widget) {
  if (!w.shown) return;
  w.shown = false;
  w.spot.style.visibility = w.rim.style.visibility = "hidden";
}

function drawLight(w: Widget, r: DOMRect) {
  const x = px - r.left, y = py - r.top;
  const away = Math.hypot(Math.max(-x, 0, x - r.width), Math.max(-y, 0, y - r.height));
  if (away >= REACH) { hide(w); return; }
  w.spot.style.transform = `translate3d(${x}px, ${y}px, 0)`;
  // The wedge points up at 0 radians. Its square covers the widget at any angle.
  const size = Math.ceil(Math.hypot(r.width, r.height)) + 2;
  if (size !== w.size) {
    w.size = size;
    w.wedge.style.width = w.wedge.style.height = `${size}px`;
    w.wedge.style.margin = `${-size / 2}px 0 0 ${-size / 2}px`;
  }
  w.wedge.style.transform = `rotate(${Math.atan2(x - r.width / 2, r.height / 2 - y)}rad)`;
  w.rim.style.opacity = `${1 - away / REACH}`;
  if (!w.shown) { w.shown = true; w.spot.style.visibility = w.rim.style.visibility = "visible"; }
}

function drawTilt(w: Widget, t: Tilt) {
  const angle = Math.hypot(t.x, t.y);
  w.host.style.rotate = angle ? `${t.x / angle} ${t.y / angle} 0 ${angle}deg` : "";
  w.host.style.willChange = angle ? "rotate" : "";
  t.box.style.perspective = angle ? `${tiltConfig.perspective}px` : "";
}

function clearTilt(w: Widget) {
  if (!w.tilt) return;
  w.host.toggleAttribute("data-tilt-hover", false);
  if (!w.tilt.x && !w.tilt.y) return;
  w.tilt.x = w.tilt.y = 0;
  drawTilt(w, w.tilt);
}

function advanceTilt(w: Widget, t: Tilt, hovered: boolean, k: number) {
  if (w.host.hasAttribute("data-tilt-hover") !== hovered) w.host.toggleAttribute("data-tilt-hover", hovered);
  const r = w.rect;
  // CSS positive Z points at the viewer. Positive rotation about Y recesses the right edge;
  // negative rotation about X recesses the bottom edge.
  const x = hovered && r ? (1 - 2 * (py - r.top) / r.height) * tiltConfig.strength : 0;
  const y = hovered && r ? (2 * (px - r.left) / r.width - 1) * tiltConfig.strength : 0;
  if (tiltConfig.strength === 0) {
    if (t.x || t.y) { t.x = t.y = 0; drawTilt(w, t); }
    return false;
  }
  if (t.x === x && t.y === y) {
    if (t.x || t.y) drawTilt(w, t);   // perspective can change even at the target
    return false;
  }
  t.x += (x - t.x) * k;
  t.y += (y - t.y) * k;
  const moving = Math.hypot(x - t.x, y - t.y) > SETTLED;
  if (!moving) { t.x = x; t.y = y; }
  drawTilt(w, t);
  return moving;
}

function frame(now: number) {
  queued = 0;
  if (document.documentElement.classList.contains("ss-switch") || !matchMedia(POINTER_LIGHT_MEDIA).matches) {
    suspend();
    return;
  }

  // Read all boxes before writing any styles. The shell stays in layout even when its tile moves.
  const lightRects: [Widget, DOMRect][] = [];
  let under: Widget | undefined;
  const tiltEnabled = resultCount > 0 && matchMedia(RESULT_TILT_MEDIA).matches;
  const canTilt = have && tiltEnabled && !document.querySelector(".rv-dialog[open]");
  if (have) {
    for (const w of onScreen) {
      if (w.result && (geometryDirty || !w.rect)) w.rect = (w.tilt?.box ?? w.host).getBoundingClientRect();
      const r = w.rect;
      if (lightDirty) lightRects.push([w, r ?? w.host.getBoundingClientRect()]);
      if (canTilt && w.tilt && !under && r && r.width && r.height && px >= r.left && px <= r.right && py >= r.top && py <= r.bottom) under = w;
    }
    geometryDirty = lightDirty = false;
  }
  for (const [w, r] of lightRects) drawLight(w, r);

  const k = 1 - Math.exp(-Math.max(0, now - (frameTime ?? now)) / (1000 * tiltConfig.smoothing));
  let moving = false;
  for (const w of byBox.values()) {
    if (!w.tilt) continue;
    if (!tiltEnabled) clearTilt(w);
    else if (advanceTilt(w, w.tilt, under === w, k)) moving = true;
  }
  frameTime = moving ? now : null;
  if (moving) schedule();
}

function onMove(e: PointerEvent) {
  if (e.pointerType === "touch") { stopForTouch(e); return; }
  if (e.target && e.target instanceof Element && e.target.closest("[data-pointer-light-off]")) { onLeave(); return; }
  px = e.clientX; py = e.clientY; have = lightDirty = true;
  schedule();
}

function onLeave() {
  have = false;
  onScreen.forEach(hide);
  if (resultCount) schedule();
}

function suspend() {
  if (queued) cancelAnimationFrame(queued);
  queued = 0;
  frameTime = null;
  lightDirty = true;
  onScreen.forEach(hide);
  byBox.forEach(clearTilt);
}

function stopForTouch(e: PointerEvent) {
  if (e.pointerType !== "touch" || !resultCount) return;
  have = false;
  suspend();
}

function observeResult(result: HTMLElement, box: HTMLElement) {
  if (resultCount === 0) {
    layout = new ResizeObserver(invalidate);
    layout.observe(result);
    content = new MutationObserver(invalidate);
    content.observe(result, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["class", "open"] });
    document.fonts.addEventListener("loadingdone", invalidate);
    addEventListener("pointerdown", stopForTouch, { passive: true });
    stopStart = onSwitchStart(suspend);
  }
  resultCount++;
  layout!.observe(box);
  invalidate();
}

/** Adds a widget's light. A result tile also supplies its stationary parent as the tilt hit area. */
export function addLight(layer: HTMLElement, rim: HTMLElement, tilts = false) {
  const host = layer.parentElement!;
  if (byBox.size === 0) {
    addEventListener("pointermove", onMove, { passive: true });
    addEventListener("scroll", invalidate, { capture: true, passive: true });
    addEventListener("resize", invalidate);
    document.documentElement.addEventListener("pointerleave", onLeave);
    stopEnd = onSwitchEnd(invalidate);
    seen = new IntersectionObserver((list) => {
      for (const it of list) {
        const w = byBox.get(it.target as HTMLElement);
        if (!w) continue;
        w.rect = undefined;
        if (it.isIntersecting) onScreen.add(w); else { hide(w); onScreen.delete(w); }
      }
      invalidate();
    });
  }
  const result = host.closest?.<HTMLElement>(".rv") ?? null;
  const tilt = tilts ? { box: host.parentElement!, x: 0, y: 0 } : null;
  const w: Widget = { host, spot: layer.firstElementChild as HTMLElement, rim, wedge: rim.firstElementChild as HTMLElement, shown: false, size: 0, result, tilt };
  const box = tilt?.box ?? host;
  byBox.set(box, w);
  seen!.observe(box);
  if (result) observeResult(result, box);
  return () => {
    seen?.unobserve(box);
    byBox.delete(box);
    onScreen.delete(w);
    hide(w);
    clearTilt(w);
    if (result) {
      layout?.unobserve(box);
      if (--resultCount === 0) {
        layout?.disconnect(); layout = null;
        content?.disconnect(); content = null;
        document.fonts.removeEventListener("loadingdone", invalidate);
        removeEventListener("pointerdown", stopForTouch);
        stopStart?.(); stopStart = null;
      }
    }
    if (byBox.size > 0) return;
    removeEventListener("pointermove", onMove);
    removeEventListener("scroll", invalidate, { capture: true });
    removeEventListener("resize", invalidate);
    document.documentElement.removeEventListener("pointerleave", onLeave);
    stopEnd?.(); stopEnd = null;
    seen?.disconnect(); seen = null;
    suspend();
    have = geometryDirty = lightDirty = false;
  };
}
