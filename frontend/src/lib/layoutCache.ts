/* Layout reads for the globe's frame loop, kept until something can have moved or resized what was read (e2e/tabs.mjs L4). Everything kept is
   dropped together on: scroll or window resize; a size change of a read element or an ancestor; a style, class or visibility change on one of
   those (GSAP writes inline styles); content added, removed or hidden in its column; fonts arriving; a transition or animation ending. While a
   CSS transition or animation is moving a read element, every frame reads again. */
export function createLayoutCache() {
  const kept = new Map<Element, unknown>();
  const watched = new Set<Element>();   // every element read, and its ancestors
  let moving = false;
  const forget = () => kept.clear();
  const sizes = new ResizeObserver(forget);
  const own = new MutationObserver(forget);
  const content = new MutationObserver(forget);
  const events = ["scroll", "resize", "transitionend", "transitioncancel", "animationend", "animationcancel"];
  for (const type of events) addEventListener(type, forget, { capture: true, passive: true });
  document.fonts.addEventListener("loadingdone", forget);

  function watch(element: Element) {
    for (const old of watched) if (!old.isConnected) { watched.delete(old); sizes.unobserve(old); }
    for (let node: Element | null = element; node && !watched.has(node); node = node.parentElement) {
      watched.add(node);
      sizes.observe(node);
      own.observe(node, { attributeFilter: ["style", "class", "hidden", "open", "data-theme"] });
    }
    // No "style" here: the pointer light writes the style of its own layers on every move.
    content.observe(element.closest(".col") ?? element, { subtree: true, childList: true, characterData: true, attributeFilter: ["class", "hidden", "open"] });
  }

  return {
    /** Once a frame, before reading: drops what may be stale, including changes whose observers have not reported yet. */
    sync() {
      const now = document.getAnimations().some(({ playState, effect }) => playState === "running" &&
        effect instanceof KeyframeEffect && !effect.pseudoElement && !!effect.target && watched.has(effect.target));
      const changed = own.takeRecords().length + content.takeRecords().length > 0;
      if (now || moving || changed) forget();   // `moving`: one more read after the motion stops
      moving = now;
    },
    read<T>(element: Element, measure: () => T): T {
      if (!kept.has(element)) { watch(element); kept.set(element, measure()); }
      return kept.get(element) as T;
    },
    dispose() {
      for (const type of events) removeEventListener(type, forget, { capture: true });
      document.fonts.removeEventListener("loadingdone", forget);
      sizes.disconnect(); own.disconnect(); content.disconnect();
      watched.clear(); forget();
    },
  };
}

export type LayoutCache = ReturnType<typeof createLayoutCache>;
