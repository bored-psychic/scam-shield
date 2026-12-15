import { afterEach, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import ResultTile from "../components/ResultTile";
import { addLight, DEFAULT_TILT, setTiltConfig } from "./pointerLight";

vi.mock("react", async (original) => ({
  ...await original<typeof import("react")>(),
  // Read the browser snapshot when rendering the tile in this Node test.
  useSyncExternalStore: (_subscribe: unknown, getSnapshot: () => boolean) => getSnapshot(),
}));

afterEach(() => vi.unstubAllGlobals());

test.each([
  [641, "hover", "no-preference", true],
  [640, "hover", "no-preference", false],
  [390, "hover", "no-preference", false],
  [1440, "none", "no-preference", false],
  [1440, "hover", "reduce", false],
])("result tile light at %ipx, hover %s, motion %s", (width, hover, motion, lit) => {
  const media = new Set([`(hover: ${hover})`, `(prefers-reduced-motion: ${motion})`]);
  if (width >= 641) media.add("(width > 640px)");
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: query.split(" and ").every((part) => media.has(part)) }));
  const html = renderToStaticMarkup(<ResultTile title="Example" order={0} detail="Details">Preview</ResultTile>);
  expect(html).toContain('class="rv-tile ');
  expect(html.match(/class="(?:light|rimspot)" aria-hidden="true"/g) ?? []).toHaveLength(lit ? 2 : 0);
  if (lit) expect(html).toMatch(/class="rv-tile [^>]*><span class="light".*<span class="rimspot".*Preview/);
  expect(html.split("<dialog")[1]).not.toMatch(/class="(?:light|rimspot)"/);
});

test("result tiles share one pointer listener and clean up on the last unmount", () => {
  const add = vi.fn(), remove = vi.fn();
  const observe = vi.fn(), unobserve = vi.fn(), disconnect = vi.fn();
  const request = vi.fn(() => 1), cancel = vi.fn();
  vi.stubGlobal("addEventListener", add);
  vi.stubGlobal("removeEventListener", remove);
  vi.stubGlobal("document", { documentElement: { addEventListener: vi.fn(), removeEventListener: vi.fn() } });
  vi.stubGlobal("IntersectionObserver", class { observe = observe; unobserve = unobserve; disconnect = disconnect; });
  vi.stubGlobal("requestAnimationFrame", request);
  vi.stubGlobal("cancelAnimationFrame", cancel);

  function mountTile() {
    const host = { className: "rv-tile" };
    const layer = { parentElement: host, firstElementChild: {} } as unknown as HTMLElement;
    const rim = { firstElementChild: {} } as unknown as HTMLElement;
    return addLight(layer, rim);
  }

  const unmountFirst = mountTile(), unmountSecond = mountTile();
  expect(observe).toHaveBeenCalledTimes(2);
  const moves = add.mock.calls.filter(([type]) => type === "pointermove");
  expect(moves).toHaveLength(1);
  const onMove = moves[0][1];
  onMove({ pointerType: "touch" });
  expect(request).not.toHaveBeenCalled();
  onMove({ pointerType: "mouse", clientX: 5, clientY: 5 });
  onMove({ pointerType: "mouse", clientX: 10, clientY: 10 });
  expect(request).toHaveBeenCalledTimes(1);

  unmountFirst();
  expect(remove).not.toHaveBeenCalled();
  unmountSecond();
  expect(unobserve).toHaveBeenCalledTimes(2);
  expect(disconnect).toHaveBeenCalledTimes(1);
  expect(remove).toHaveBeenCalledWith("pointermove", onMove);
  expect(cancel).toHaveBeenCalledWith(1);

  const unmountAgain = mountTile();
  expect(add.mock.calls.filter(([type]) => type === "pointermove")).toHaveLength(2);
  unmountAgain();
  expect(remove.mock.calls.filter(([type]) => type === "pointermove")).toHaveLength(2);
});

function resultPointer() {
  const events = new Map<string, (e: Partial<PointerEvent>) => void>();
  const result = {};
  const frames = new Map<number, FrameRequestCallback>();
  const mounts: (() => void)[] = [];
  let now = 100, id = 0;
  type IntersectionHandler = (entries: Pick<IntersectionObserverEntry, "target" | "isIntersecting">[]) => void;
  let intersect: IntersectionHandler;
  let relayout: MutationCallback | undefined;
  let fontsReady: () => void = () => {};
  let left = 100;
  const media = { width: 1440, hover: true, reduced: false, switching: false, dialog: false };
  const resizeDisconnect = vi.fn(), contentDisconnect = vi.fn();
  vi.stubGlobal("matchMedia", (query: string) => ({
    matches: media.width > 640 && media.hover && (!query.includes("prefers-reduced-motion") || !media.reduced),
  }));
  vi.stubGlobal("performance", { now: () => now });
  vi.stubGlobal("addEventListener", (event: string, listener: (e: Partial<PointerEvent>) => void) => events.set(event, listener));
  vi.stubGlobal("removeEventListener", (event: string) => events.delete(event));
  vi.stubGlobal("document", {
    addEventListener: vi.fn(),
    documentElement: {
      addEventListener: (event: string, listener: (e: Partial<PointerEvent>) => void) => events.set(event, listener),
      removeEventListener: (event: string) => events.delete(event),
      classList: { contains: () => media.switching },
    },
    querySelector: () => media.dialog,
    fonts: {
      addEventListener: (_event: string, f: () => void) => { fontsReady = f; },
      removeEventListener: vi.fn(),
    },
  });
  vi.stubGlobal("ResizeObserver", class {
    observe() {}
    unobserve() {}
    disconnect = resizeDisconnect;
  });
  vi.stubGlobal("MutationObserver", class {
    callback: MutationCallback;
    constructor(callback: MutationCallback) { this.callback = callback; }
    observe(_target: unknown, options: MutationObserverInit) { if (options.subtree) relayout = this.callback; }
    disconnect = contentDisconnect;
  });
  vi.stubGlobal("IntersectionObserver", class {
    constructor(callback: IntersectionHandler) { intersect = callback; }
    observe(target: HTMLElement) { intersect([{ target, isIntersecting: true }]); }
    unobserve() {}
    disconnect() {}
  });
  vi.stubGlobal("requestAnimationFrame", (callback: FrameRequestCallback) => {
    expect(frames.size).toBe(0);
    frames.set(++id, callback);
    return id;
  });
  vi.stubGlobal("cancelAnimationFrame", (frame: number) => frames.delete(frame));

  function tile(offset: number) {
    const attributes = new Set<string>();
    const box = {
      style: {} as CSSStyleDeclaration,
      getBoundingClientRect: vi.fn(() => ({
        left: left + offset, right: left + offset + 100, top: 100, bottom: 200, width: 100, height: 100,
      })),
    };
    const host = {
      style: {} as CSSStyleDeclaration,
      parentElement: box,
      closest: () => result,
      getBoundingClientRect: vi.fn(() => { throw Error("The projected tile was measured"); }),
      hasAttribute: (key: string) => attributes.has(key),
      toggleAttribute: (key: string, on: boolean) => on ? attributes.add(key) : attributes.delete(key),
    };
    const spot = { style: {} as CSSStyleDeclaration };
    const rim = { style: {} as CSSStyleDeclaration, firstElementChild: { style: {} } };
    const unmount = addLight({ parentElement: host, firstElementChild: spot } as unknown as HTMLElement, rim as unknown as HTMLElement, true);
    mounts.push(unmount);
    return {
      host, box, spot, unmount,
      hovered: () => attributes.has("data-tilt-hover"),
      angle: () => Number(host.style.rotate?.split(" ").at(-1)?.replace("deg", "") || 0),
    };
  }
  function step() {
    now += 1000 / 60;
    for (const [frame, cb] of frames) { frames.delete(frame); cb(now); break; }
  }
  return {
    tile, step, frames, media, resizeDisconnect, contentDisconnect,
    setLeft: (x: number) => { left = x; },
    font: () => fontsReady(),
    mutation: () => relayout?.([], {} as MutationObserver),
    move: (x: number, y: number, pointerType = "mouse") => events.get("pointermove")!({ pointerType, clientX: x, clientY: y }),
    event: (type: string) => events.get(type)?.({}),
    events,
    settle: () => {
      let steps = 0;
      for (; steps < 400 && frames.size; steps++) step();
      expect(frames.size).toBe(0);
      return steps;
    },
    cleanup: () => {
      if (events.has("pointermove")) for (const mounted of mounts) mounted();
      setTiltConfig(DEFAULT_TILT);
    },
  };
}

test("the cached layout box selects one tile and keeps an edge hover stable for two seconds at strength 4.5 and 12", () => {
  const h = resultPointer();
  const a = h.tile(0), b = h.tile(120);
  try {
    for (const [strength, smoothing, atTwoSeconds, framesRemaining] of [[4.5, 0.1, 4.5, 0], [12, 0.3, 11.984728, 8]]) {
      h.event("pointerleave");
      h.settle();
      expect(a.angle()).toBe(0);
      setTiltConfig({ ...DEFAULT_TILT, strength, smoothing });
      h.move(200, 150);
      let previous = 0;
      for (let i = 0; i < 120; i++) {
        h.step();
        expect(a.hovered()).toBe(true);
        expect(b.hovered()).toBe(false);
        expect(b.angle()).toBe(0);
        expect(a.angle()).toBeGreaterThanOrEqual(previous);
        previous = a.angle();
      }
      expect(previous).toBeCloseTo(atTwoSeconds, 5);
      expect(h.settle()).toBe(framesRemaining);
      expect(a.host.style.rotate).toBe(`0 1 0 ${strength}deg`);
    }
    expect(a.spot.style.transform).toBe("translate3d(100px, 50px, 0)");
    expect(a.box.getBoundingClientRect).toHaveBeenCalledTimes(1);
    expect(b.box.getBoundingClientRect).toHaveBeenCalledTimes(1);
    expect(a.host.getBoundingClientRect).not.toHaveBeenCalled();

    h.move(320, 150);
    h.step();
    expect(a.hovered()).toBe(false);
    expect(b.hovered()).toBe(true);
    expect(a.angle()).toBeLessThan(12);
    expect(b.angle()).toBeGreaterThan(0);
    h.settle();
    h.event("pointerleave");
    h.step();
    expect(b.hovered()).toBe(false);
    expect(b.angle()).toBeGreaterThan(0);
    h.settle();
    expect(b.host.style.rotate).toBe("");
    expect(b.host.style.willChange).toBe("");
    expect(b.box.style.perspective).toBe("");
  } finally {
    h.cleanup();
  }
});

test("centre stays flat, nearest edges recede, and tilt uses the default and overridden settings", () => {
  const h = resultPointer();
  const tile = h.tile(0);
  try {
    expect(DEFAULT_TILT).toEqual({ strength: 4.5, smoothing: 0.1, perspective: 900 });
    h.move(200, 150);
    h.step();
    expect(tile.angle()).toBeCloseTo(4.5 * (1 - Math.exp(-1 / 6)), 8);

    h.move(150, 150);
    h.settle();
    expect(tile.hovered()).toBe(true);
    expect(tile.angle()).toBe(0);

    const edges = [
      [100, 150, "0 -1 0"], [200, 150, "0 1 0"], [150, 100, "1 0 0"], [150, 200, "-1 0 0"],
    ] as const;
    for (const [x, y, axis] of edges) {
      h.move(x, y);
      h.settle();
      expect(tile.host.style.rotate).toBe(`${axis} 4.5deg`);
      expect(tile.host.style.willChange).toBe("rotate");
      expect(tile.box.style.perspective).toBe("900px");
    }

    h.move(200, 150);
    for (const strength of [3, 5, 8]) {
      setTiltConfig({ ...DEFAULT_TILT, strength });
      h.settle();
      expect(tile.host.style.rotate).toBe(`0 1 0 ${strength}deg`);
    }

    setTiltConfig({ strength: 0, smoothing: 0.1, perspective: 400 });
    h.step();
    expect(tile.angle()).toBe(0);
    expect(h.frames.size).toBe(0);

    setTiltConfig({ strength: 12, smoothing: 0.8, perspective: 400 });
    h.step();
    expect(tile.angle()).toBeCloseTo(12 * (1 - Math.exp(-1 / 48)), 8);
    expect(tile.box.style.perspective).toBe("400px");
    h.settle();
    expect(tile.angle()).toBe(12);

    setTiltConfig({ strength: 12, smoothing: 0.3, perspective: 1600 });
    h.settle();
    expect(tile.angle()).toBe(12);
    expect(tile.box.style.perspective).toBe("1600px");
  } finally {
    h.cleanup();
  }
});

test.each([
  ["640px", { width: 640 }],
  ["hover:none", { hover: false }],
  ["reduced motion", { reduced: true }],
  ["theme switch", { switching: true }],
  ["open dialog", { dialog: true }],
])("there is no tilt with %s", (_guard, settings) => {
  const h = resultPointer();
  const tile = h.tile(0);
  try {
    Object.assign(h.media, settings);
    h.move(200, 150);
    h.settle();
    expect(tile.hovered()).toBe(false);
    expect(tile.angle()).toBe(0);
  } finally {
    h.cleanup();
  }
});

test("touch clears active tilt and the last unmount cancels frames and disconnects result observers", () => {
  const h = resultPointer();
  const tile = h.tile(0);
  try {
    h.move(200, 150);
    h.step();
    expect(tile.angle()).toBeGreaterThan(0);
    h.move(200, 150, "touch");
    expect(tile.angle()).toBe(0);
    expect(tile.hovered()).toBe(false);
    expect(h.frames.size).toBe(0);
    h.move(200, 150, "pen");
    h.step();
    expect(tile.angle()).toBeGreaterThan(0);
    expect(h.frames.size).toBe(1);
    tile.unmount();
    expect(tile.angle()).toBe(0);
    expect(h.frames.size).toBe(0);
    expect(h.events.size).toBe(0);
    expect(h.resizeDisconnect).toHaveBeenCalledOnce();
    expect(h.contentDisconnect).toHaveBeenCalledOnce();
  } finally {
    h.cleanup();
  }
});

test("scroll, resize and layout changes refresh cached geometry under a stationary pointer", () => {
  const h = resultPointer();
  const tile = h.tile(0);
  try {
    h.move(150, 150);
    h.settle();
    expect(tile.hovered()).toBe(true);
    h.setLeft(160);
    h.event("scroll");
    h.settle();
    expect(tile.hovered()).toBe(false);
    h.setLeft(90);
    h.event("resize");
    h.settle();
    expect(tile.hovered()).toBe(true);
    h.setLeft(160);
    h.mutation();
    h.settle();
    expect(tile.hovered()).toBe(false);
    h.setLeft(100);
    h.font();
    h.settle();
    expect(tile.hovered()).toBe(true);
    expect(tile.box.getBoundingClientRect).toHaveBeenCalledTimes(5);
  } finally {
    h.cleanup();
  }
});
