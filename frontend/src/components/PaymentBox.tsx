import { useEffect, useEffectEvent, useLayoutEffect, useRef, type ReactNode } from "react";
import { IMAGE_TYPES } from "../lib/screenshot";
import { showStarted, PAYMENT_CARD, type PaymentMode, type Inputs, type Started } from "../lib/tabs";
import { useScreenshot } from "../lib/useScreenshot";
import QrCheck from "./QrCheck";
import Light from "./Light";
import Seg from "./Seg";
import { ShotCard } from "./ShotParts";

const MODES = [["type", "UPI ID or payment request"], ["qr", "QR code"]] as const;
const STARTED = [["yes", "Yes"], ["no", "No"], ["unsure", "Not sure"]] as const;
type Props = {
  inputs: Inputs;
  patch: (change: Partial<Inputs>) => void;
  onSubmit: () => void;
  glass?: ReactNode;
  onQrResultChange?: (hasResult: boolean) => void;
  sampleImage?: File | null;
  onSampleRead?: () => void;
  qrSample?: File | null;
  onQrSampleRead?: () => void;
};

/* A screenshot fills the ID field using local OCR. Only Check payment submits it. */
export default function PaymentBox({ inputs, patch, onSubmit, glass, onQrResultChange, sampleImage, onSampleRead, qrSample, onQrSampleRead }: Props) {
  const mode = inputs.payMode;
  const input = useRef<HTMLTextAreaElement>(null), picker = useRef<HTMLInputElement>(null), area = useRef<HTMLDivElement>(null);
  const toTop = useRef(false);
  const screenshot = useScreenshot({
    value: inputs.upi,
    toTop,
    focusBox: () => input.current?.focus(),
    onChange: (upi) => patch({ upi, payMode: "type" }),
    extract: "upi",
    noText: "No UPI ID found in this screenshot.",
    notice: () => "UPI ID read from your screenshot. Check it before you press Check.",
  });
  const readSample = useEffectEvent((file: File) => {
    screenshot.addImage(file);
    onSampleRead?.();
  });
  const clearShot = useEffectEvent(() => screenshot.clear());
  useEffect(() => { if (mode === "qr") clearShot(); }, [mode]);   // a QR sample chip switches the mode without the toggle: drop a screenshot's card too
  useEffect(() => {
    if (!sampleImage) return;
    let cancelled = false;
    queueMicrotask(() => { if (!cancelled) readSample(sampleImage); });
    return () => { cancelled = true; };
  }, [sampleImage]);
  useLayoutEffect(() => {
    if (!toTop.current || !input.current) return;
    toTop.current = false;
    input.current.focus();
    input.current.setSelectionRange(0, 0);
  }, [mode, inputs.upi, screenshot.shot]);
  return (
    <div className="paste" ref={area}>
      <ShotCard s={screenshot} onKeep={() => { screenshot.clear(); toTop.current = true; patch({ payMode: "type" }); }} />
      <div className={mode === "type" && screenshot.dragging ? "box entry drop" : "box entry"} role="group" aria-label="Payment box" {...(mode === "type" ? screenshot.boxProps : {})}>
        {glass}
        <Light />
        <div className="bar">
          <span className="lbl">Payment</span>
          <Seg<PaymentMode> label="How do you want to check it?" options={MODES} value={mode} onPick={(m) => {
            if (m !== mode) screenshot.clear();
            patch({ payMode: m });
          }} />
        </div>
        {mode === "type" ? (
          <>
            <textarea ref={input} id="upi" className="field mono" rows={2} aria-label="UPI ID or payment request" autoCapitalize="off" spellCheck={false} placeholder="A UPI ID, a upi:// string or the request text"
              value={inputs.upi} onChange={(e) => screenshot.setBox(e.target.value)} />
            <button className="ghost screenshot-read" type="button" onClick={() => picker.current?.click()}>Read from a screenshot</button>
            <input ref={picker} type="file" accept={IMAGE_TYPES.join(",")} hidden onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file) screenshot.addImage(file);
            }} />
            {screenshot.dragging && <div className="dropzone" aria-hidden="true">Drop the screenshot to read the UPI ID</div>}
            {showStarted(inputs.upi) && <div className="bar">
              <span className="lbl">Did you start this payment?</span>
              <Seg<Started> label="Did you start this payment?" options={STARTED} value={inputs.started} onPick={(v) => patch({ started: v })} />
            </div>}
          </>
        ) : <QrCheck onResultChange={onQrResultChange} sample={qrSample} onSampleRead={onQrSampleRead} />}
        {mode !== "qr" && <div className="boxfoot">
          <div className="found">
            <p className="hintc">{PAYMENT_CARD}</p>
          </div>
          <div className="acts"><button className="go" type="button" disabled={mode !== "type" || !inputs.upi.trim() || screenshot.busy} onClick={onSubmit}>Check payment</button></div>
        </div>}
      </div>
    </div>
  );
}
