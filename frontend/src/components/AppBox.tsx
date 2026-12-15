import { useEffect, useRef, useState, type ReactNode } from "react";
import { HOW_CHAT, HOW_OTHER, requestOf, type Inputs } from "../lib/tabs";
import { APK_ERRORS, APP_LOOKUP_ERROR, validateApk, type AppContext, type DeliverySource, type LoanAccess } from "../api";
import Light from "./Light";
import "../styles/apps.css";

const SOURCES: readonly (readonly [DeliverySource, string])[] = [
  ["play_store", "Play Store"], ["message", "SMS or another message"], ["whatsapp", "WhatsApp"],
  ["telegram", "Telegram"], ["external_link", "A link outside the Play Store"], ["website", "A website I chose"], ["unknown", "I do not know"],
];
type Props = { inputs: Inputs; patch: (change: Partial<Inputs>) => void; onSubmit: () => void; autoFocus?: boolean; glass?: ReactNode };

export default function AppBox({ inputs, patch, onSubmit, autoFocus = false, glass }: Props) {
  const mode = inputs.appMode, upload = mode === "upload";
  const first = useRef<HTMLInputElement | null>(null), source = useRef<HTMLSelectElement | null>(null), picker = useRef<HTMLInputElement | null>(null);
  const chooseButton = useRef<HTMLButtonElement | null>(null);
  const previous = useRef(mode);
  const [fileError, setFileError] = useState("");
  const [dragging, setDragging] = useState(false);
  useEffect(() => {
    if (autoFocus || previous.current !== mode) {
      (mode === "name" ? first.current : mode === "questionnaire" ? source.current : chooseButton.current)?.focus();
    }
    previous.current = mode;
  }, [mode, autoFocus]);
  const longName = Array.from(inputs.appName).length > 512, longFile = Array.from(inputs.fileName).length > 255;
  const valid = requestOf("app", inputs) !== null;
  function choose(files: FileList | null) {
    const file = files?.[0];
    if (!file) return; // Cancelling the picker keeps the existing selection.
    const problem = files.length !== 1 ? APK_ERRORS.multiple : validateApk(file);
    setFileError(problem ?? "");
    patch({ apkFile: problem ? null : file, hashLookup: false });
  }
  const hashOption = <>
    <label className="app-hash-option"><input type="checkbox" checked={inputs.hashLookup}
      onChange={(e) => patch({ hashLookup: e.target.checked })} aria-describedby="apk-hash-help" />
      Also check this file hash with VirusTotal (optional)</label>
    <p id="apk-hash-help" className="app-help">Only the SHA-256 is sent to VirusTotal, never the file or your answers.</p>
  </>;
  const questions = (
    <div className="app-questions">
      <div className="app-field">
        <label htmlFor="app-source">Where did the app or file come from? <span>({upload ? "optional, with purpose" : "required"})</span></label>
        <select ref={source} id="app-source" name="delivery-source" className="field" required={!upload || !!inputs.context} value={inputs.deliverySource}
          onChange={(e) => patch({ deliverySource: e.target.value as DeliverySource | "" })}>
          <option value="">Select a source</option>
          {SOURCES.map(([v, t]) => <option key={v} value={v}>{t}</option>)}
        </select>
      </div>
      <div className="app-field">
        <label htmlFor="app-context">What was it offered as? <span>({upload ? "optional, with source" : "required"})</span></label>
        <select id="app-context" name="app-context" className="field" required={!upload || !!inputs.deliverySource} value={inputs.context}
          onChange={(e) => patch({ context: e.target.value as AppContext | "" })}>
          <option value="">Select a purpose</option>
          {[...HOW_CHAT, ...HOW_OTHER].map(([v, t]) => <option key={v} value={v}>{t}</option>)}
        </select>
      </div>
      <div className="app-field">
        <label htmlFor="app-loan">Did the app request your contacts, SMS or photos before approving a loan? <span>(optional)</span></label>
        <select id="app-loan" name="loan-access" className="field" value={inputs.loanAccess}
          onChange={(e) => patch({ loanAccess: e.target.value as LoanAccess | "" })}>
          <option value="">Select an answer</option>
          <option value="yes">Yes</option><option value="no">No</option><option value="not_sure">Not sure</option>
        </select>
      </div>
      {([
        ["app-deposit", "depositToPlay", "Were you asked to deposit money to play, earn or withdraw?"],
        ["app-advance-fee", "advanceFee", "Were you asked to pay an advance or processing fee before receiving a loan?"],
      ] as const).map(([id, key, question]) => <div className="app-field" key={id}>
        <label htmlFor={id}>{question} <span>(optional)</span></label>
        <select id={id} name={key} className="field" value={inputs[key]}
          onChange={(e) => patch({ [key]: e.target.value as LoanAccess | "" })}>
          <option value="">Select an answer</option>
          <option value="yes">Yes</option><option value="no">No</option><option value="not_sure">Not sure</option>
        </select>
      </div>)}
    </div>
  );
  return (
    <div className="paste app-ui">
      <form className="box entry" aria-label="App box" autoComplete="off" onSubmit={(e) => { e.preventDefault(); if (valid) onSubmit(); }}>
        {glass}
        <Light />
        <div className="app-modes" role="group" aria-label="App check mode">
          <button type="button" className="app-mode" aria-pressed={mode === "name"} onClick={() => patch({ appMode: "name" })}>Look up an app</button>
          <button type="button" className="app-mode" aria-pressed={upload} onClick={() => patch({ appMode: "upload" })}>App file</button>
        </div>
        {mode === "name" ? (
          <div className="app-field">
            <label htmlFor="app-name">App name, package name or Play Store link <span>(required)</span></label>
            <input ref={first} id="app-name" name="app-lookup" className="field" type="text" autoComplete="off" autoCapitalize="off" spellCheck={false}
              required aria-invalid={longName || undefined} aria-describedby="app-name-help" placeholder="Example app or com.example.app"
              value={inputs.appName} onChange={(e) => patch({ appName: e.target.value })} />
            <p id="app-name-help" className={longName ? "app-help app-error" : "app-help"} role="status">{longName ? APP_LOOKUP_ERROR : "Checks RBI's directory of lending apps and wording clues. Links are treated as text and are not opened. Maximum 512 characters."}</p>
          </div>
        ) : (
          <>
            {upload && <>
              <h2 className="app-heading">Analyse an APK file</h2>
              <div className={`app-drop${dragging ? " dragging" : ""}`} data-drop="apk" role="group" aria-label="APK drop zone"
                onDragOver={(e) => { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; setDragging(true); }}
                onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false); }}
                onDrop={(e) => { e.preventDefault(); setDragging(false); choose(e.dataTransfer.files); }}>
                <label htmlFor="apk-upload">Choose an APK or drop it here</label>
                <button ref={chooseButton} id="apk-choose" type="button" className="ghost" aria-describedby="apk-help apk-status" onClick={() => picker.current?.click()}>Choose file</button>
                <input ref={picker} id="apk-upload" type="file" hidden aria-describedby="apk-help apk-status"
                  aria-invalid={!!fileError || undefined} onChange={(e) => { choose(e.target.files); e.target.value = ""; }} />
                <p id="apk-help" className="app-help">An Android app file (.apk, .xapk or .apks), up to 100 MiB. Files with other names are checked by their contents.</p>
                {inputs.apkFile && <button type="button" className="ghost" onClick={() => { patch({ apkFile: null, hashLookup: false }); setFileError(""); chooseButton.current?.focus(); }}>Remove file</button>}
                <p id="apk-status" className={`app-help${fileError ? " app-error" : ""}`} role="status">{fileError || (inputs.apkFile ? "File selected. Ready to analyse." : "No file selected.")}</p>
              </div>
              <p className="app-help">The file is analysed without installing or running it and is not kept.</p>
            </>}
            {!upload && <p className="app-help">Answer both required questions. Choose “I do not know” if you are unsure.</p>}
            {upload ? <details className="app-extra">
              <summary>Optional information{Boolean(inputs.deliverySource) !== Boolean(inputs.context)
                ? " (incomplete)" : inputs.hashLookup ? " (hash lookup selected)"
                  : inputs.deliverySource || inputs.loanAccess || inputs.depositToPlay || inputs.advanceFee ? " (answers added)" : ""}</summary>
              <div className="app-extra-content">
                <p className="app-help">You can check the file without answering these questions. If you select a source or purpose, complete both.</p>
                {questions}
                {hashOption}
              </div>
            </details> : questions}
            {!upload && <div className="app-field app-optional">
              <label htmlFor="app-file">Filename <span>(optional)</span></label>
              <input id="app-file" name="app-filename" className="field" type="text" autoComplete="off" autoCapitalize="off" spellCheck={false}
                aria-invalid={longFile || undefined} aria-describedby="app-file-help" placeholder="Example.apk"
                value={inputs.fileName} onChange={(e) => patch({ fileName: e.target.value })} />
              <p id="app-file-help" className={longFile ? "app-help app-error" : "app-help"} role="status">{longFile ? "The filename is too long. Use at most 255 characters, or leave it blank." : "Type the name only if you know it. Maximum 255 characters."}</p>
            </div>}
          </>
        )}
        <div className="boxfoot">
          <p className="app-help" id="app-limit">{upload ? "Static metadata can reveal warning signs. It cannot establish how the app behaves." : `No file was analysed. ${mode === "name" ? "A list entry cannot verify an app." : "This check uses only your answers and optional filename."}`}</p>
          <div className="acts"><button className="go" type="submit" disabled={!valid} aria-describedby="app-limit">{mode === "name" ? "Look up app" : upload ? "Analyse APK" : "Check answers"}</button></div>
        </div>

      </form>
    </div>
  );
}
