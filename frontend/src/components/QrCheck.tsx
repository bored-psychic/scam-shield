import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState, type ComponentType } from "react";
import { dragHasFiles, qrImageProblem, QR_MESSAGES } from "../lib/qrDrop";
import { decodeQr, type QrResponse } from "../api";
import { firstFile, pastedImage } from "../lib/screenshot";
import "../styles/qr.css";

// The results view is its own chunk, loaded before the result is set. It is kept in state, not wrapped in React.lazy: a lazy component
// suspends on its first render even when its chunk is already loaded, and showed a "Loading QR code results…" fallback for about 0.8 s
// after the answer had arrived and Check QR code was enabled again (e2e/qr.mjs, 2026-12-10).
type QrResultsView = ComponentType<{ codes: QrResponse["codes"] }>;
const loadQrResults = (): Promise<QrResultsView> => import("./QrResults").then((module) => module.default);

// `sample`: the QR sample chip's image (D37). It is selected like a chosen file and waits for "Check QR code"; nothing is sent by itself.
export default function QrCheck({ onResultChange, sample, onSampleRead }: { onResultChange?: (hasResult: boolean) => void; sample?: File | null; onSampleRead?: () => void }) {
  const [file, setFile] = useState<File | null>(null);
  const [result, setResult] = useState<QrResponse | null>(null);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [Results, setResults] = useState<QrResultsView | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const chooseButton = useRef<HTMLButtonElement>(null);
  const controller = useRef<AbortController | null>(null);
  useEffect(() => () => controller.current?.abort(), []);
  const hasResult = result !== null;
  useLayoutEffect(() => {
    if (!hasResult || !onResultChange) return;
    onResultChange(true);
    return () => onResultChange(false);
  }, [hasResult, onResultChange]);
  function choose(next: File) {
    controller.current?.abort(); controller.current = null;
    setFile(next); setResult(null); setMessage(""); setBusy(false);
  }
  function accept(next: File, extra = false) {
    const problem = qrImageProblem(next);
    if (problem) { setMessage(problem); return; }
    choose(next);
    if (extra) setMessage(QR_MESSAGES.extra);
  }
  const takeSample = useEffectEvent((next: File) => { accept(next); onSampleRead?.(); });
  useEffect(() => { if (sample) takeSample(sample); }, [sample]);
  function remove() {
    controller.current?.abort(); controller.current = null;
    setFile(null); setResult(null); setMessage(""); setBusy(false);
    chooseButton.current?.focus();
  }
  async function scan() {
    if (!file) return;
    controller.current?.abort();
    const current = new AbortController(); controller.current = current;
    setBusy(true); setMessage("Reading QR codes…"); setResult(null);
    try {
      const value = await decodeQr(file, current.signal);
      if (controller.current !== current || current.signal.aborted) return;
      const view = value.codes.length > 0 ? await loadQrResults() : null;
      if (controller.current !== current || current.signal.aborted) return;
      if (view) setResults(() => view);
      setResult(value); setMessage(value.message);
    } catch (error) {
      if (controller.current !== current || current.signal.aborted) return;
      setMessage(error instanceof Error ? error.message : "The QR check failed.");
    } finally { if (controller.current === current) setBusy(false); }
  }
  return <section className="qr-check" aria-label="QR code checker"
    onDragOver={(event) => event.preventDefault()}
    onDrop={(event) => { event.preventDefault(); setDragging(false); const next = firstFile(event.dataTransfer); if (next) accept(next, event.dataTransfer.files.length > 1); }}
    onPaste={(event) => { const next = pastedImage(event.clipboardData); if (next) { event.preventDefault(); accept(next); } }}>
    <div className={`qr-drop${dragging ? " dragging" : ""}`} data-drop="qr" role="group" aria-label="QR image drop zone"
      onDragOver={(e) => { if (!dragHasFiles(e.dataTransfer)) return; e.preventDefault(); e.dataTransfer.dropEffect = "copy"; setDragging(true); }}
      onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false); }}>
      <label htmlFor="qr-image">Upload a QR image</label>
      <button ref={chooseButton} type="button" className="ghost" onClick={() => picker.current?.click()}>Choose image</button>
      <input ref={picker} id="qr-image" type="file" accept="image/png,image/jpeg,image/webp" hidden
        onChange={(event) => { const next = event.target.files?.[0]; if (next) accept(next); event.target.value = ""; }} />
      <p>Choose, paste or drop a PNG, JPEG or WEBP image. Maximum 8 MiB and 12 megapixels.</p>
      {file && <button type="button" className="ghost" onClick={remove}>Remove image</button>}
    </div>
    <p>Payment details are decoded as written. Website links are checked offline without opening them.</p>
    <button className="go" type="button" disabled={!file || busy} onClick={scan}>Check QR code</button>
    {busy && <button type="button" onClick={() => { controller.current?.abort(); controller.current = null; setBusy(false); setMessage("Check cancelled."); }}>Cancel</button>}
    <p role="status" aria-live="polite">{message || (file ? QR_MESSAGES.selected : QR_MESSAGES.none)}</p>
    {result && result.codes.length > 0 && Results && <Results codes={result.codes} />}
  </section>;
}
