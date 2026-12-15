import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from "react";
import gsap from "gsap";
import { mayAnimate, onSwitchStart } from "../lib/motion";
import { TABS, type Inputs, type Sample, type TabKey } from "../lib/tabs";
import AppBox from "./AppBox";
import CheckerGlass from "./CheckerGlass";
import Examples from "./Examples";
import Hero from "./Hero";
import LinkBox from "./LinkBox";
import PasteBox from "./PasteBox";
import PaymentBox from "./PaymentBox";
import TabRow from "./TabRow";
import upiSample from "../lib/__fixtures__/payment-screenshot-demo.png?sample-gzip";
import merchantSample from "../lib/__fixtures__/qr_amazon_pay_merchant.png?sample-gzip";
import depositSample from "../lib/__fixtures__/qr_stake_deposit.jpg?sample-gzip";

// The QR sample images by their audited fixture path (docs/demo/samples_by_level_v3.json).
export const QR_SAMPLES: Record<string, string> = {
  "frontend/src/lib/__fixtures__/qr_amazon_pay_merchant.png": merchantSample,
  "frontend/src/lib/__fixtures__/qr_stake_deposit.jpg": depositSample,
};

async function fetchSample(url: string, name: string, type: string) {
  const response = await fetch(url);
  const packed = url.endsWith(".bin");
  const contentType = response.headers.get("content-type")?.split(";")[0];
  if (!response.ok || !response.body || (!packed && contentType !== type)) {
    throw new Error("Sample image unavailable");
  }
  const stream = packed ? response.body.pipeThrough(new DecompressionStream("gzip")) : response.body;
  return new File([await new Response(stream).blob()], name, { type });
}

type Props = {
  tab: TabKey;
  onTab: (k: TabKey) => void;
  inputs: Inputs;
  patch: (change: Partial<Inputs>) => void;
  onCheck: () => void;
  onSample: (s: Sample) => void;
  messageRef: RefObject<HTMLTextAreaElement | null>;
  linkRef: RefObject<HTMLInputElement | null>;
  autoFocus: boolean;
  inboxGlassOpacity?: number;
  onQrResultChange?: (hasResult: boolean) => void;
};

/* The home screen (docs/design/tabs-home.html, plan 6, D29.15): headline, four tabs, the selected tab's box, sample chips. Every tab has its tabpanel in the page, so aria-controls
   always points at something; only the selected one has its content. What was typed stays in App, so nothing is lost on the way to another tab or to the result. */
export default function Home({ tab, onTab, inputs, patch, onCheck, onSample, messageRef, linkRef, autoFocus, inboxGlassOpacity = 0, onQrResultChange }: Props) {
  const [sampleImage, setSampleImage] = useState<File | null>(null);
  const [qrSample, setQrSample] = useState<File | null>(null);
  const [sampleFailed, setSampleFailed] = useState(false);
  const picked = useRef(0);   // ignore an image that arrives after a later pick or after leaving the tab
  useLayoutEffect(() => () => { picked.current++; }, [tab]);
  // the box's part of the tab switch: it eases from the height it had when the tab was chosen (mid-ease too, after a quick second click) to the new tab's height, over .45 s
  const before = useRef<number | null>(null), ease = useRef<gsap.core.Tween | null>(null);
  const boxOf = (k: TabKey) => document.getElementById(`panel-${k}`)?.querySelector<HTMLElement>(".box.entry") ?? null;
  useLayoutEffect(() => {
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const box = boxOf(tab);
    const home = box?.closest(".col.home");
    if (!box || !home) return;
    const redraw = () => window.dispatchEvent(new Event("inboxglasschange"));
    const size = new ResizeObserver(redraw);
    const placement = new MutationObserver(redraw);
    size.observe(box);
    placement.observe(home, { attributes: true, attributeFilter: ["style"] });
    redraw();
    return () => { size.disconnect(); placement.disconnect(); };
  }, [tab]);

  const choose = (k: TabKey) => { if (k !== tab) { before.current = boxOf(tab)?.offsetHeight ?? null; onTab(k); } };
  useLayoutEffect(() => {
    const from = before.current, box = boxOf(tab);
    before.current = null;
    if (from === null || !box || !mayAnimate()) return;
    const to = box.offsetHeight;
    if (to !== from) ease.current = gsap.fromTo(box, { height: from, overflow: "clip" }, { height: to, duration: .45, ease: "power4.out", clearProps: "height,overflow", onComplete: () => { ease.current = null; } });
    return () => { ease.current?.kill(); ease.current = null; };
  }, [tab]);
  useEffect(() => onSwitchStart(() => { ease.current?.progress(1); }), []);   // a theme switch starting: straight to the end

  useEffect(() => {   // a file dropped next to a box would otherwise make the browser open it in place of this page
    const guard = (e: DragEvent) => {
      if (!e.dataTransfer?.types.includes("Files") || (e.target instanceof Element && e.target.closest("[data-drop]"))) return;
      e.preventDefault();
      e.dataTransfer.dropEffect = "none";
    };
    window.addEventListener("dragover", guard);
    window.addEventListener("drop", guard);
    return () => { window.removeEventListener("dragover", guard); window.removeEventListener("drop", guard); };
  }, []);

  const glass = inboxGlassOpacity > 0 ? <CheckerGlass opacity={inboxGlassOpacity} /> : null;
  const box = (k: TabKey) => {
    if (k === "message") return <PasteBox inputs={inputs} patch={patch} onSubmit={onCheck} inputRef={messageRef} autoFocus={autoFocus} glass={glass} />;
    if (k === "link") return <LinkBox inputs={inputs} patch={patch} onSubmit={onCheck} inputRef={linkRef} autoFocus={autoFocus} glass={glass} />;
    if (k === "payment") return <PaymentBox inputs={inputs} patch={patch} onSubmit={onCheck} glass={glass} onQrResultChange={onQrResultChange} sampleImage={sampleImage} onSampleRead={() => setSampleImage(null)}
      qrSample={qrSample} onQrSampleRead={() => setQrSample(null)} />;
    return <AppBox inputs={inputs} patch={patch} onSubmit={onCheck} autoFocus={autoFocus} glass={glass} />;
  };

  return (
    <>
      <Hero tab={tab} />
      <TabRow tab={tab} onSelect={choose} />
      {TABS.map((k) => (
        <div key={k} role="tabpanel" id={`panel-${k}`} aria-labelledby={`tab-${k}`} hidden={k !== tab}>{k === tab && box(k)}</div>
      ))}
      {tab === "payment" && sampleFailed && <p className="hintc" role="status">The sample image could not load. Select it again to retry.</p>}
      <Examples tab={tab} kind={inputs.kind} payMode={inputs.payMode} appMode={inputs.appMode} onPick={(s) => {
        const pick = ++picked.current;
        onSample(s);
        setSampleImage(null);
        setQrSample(null);
        setSampleFailed(false);
        const isQr = s.screenshot === "qr";
        const url = isQr && s.fixture ? QR_SAMPLES[s.fixture] : s.screenshot === "upi" ? upiSample : undefined;
        if (!url) return;
        const type = s.fixture?.endsWith(".jpg") ? "image/jpeg" : "image/png";
        // Selecting a QR sample fills the picker. It is only scanned after the user presses Check.
        void fetchSample(url, isQr ? "qr-sample" : "demo-upi.png", type).then(file => {
          if (picked.current === pick) (isQr ? setQrSample : setSampleImage)(file);
        }, () => {
          if (picked.current === pick) setSampleFailed(true);
        });
      }} />
    </>
  );
}
