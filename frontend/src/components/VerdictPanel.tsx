import type { ReactNode, Ref } from "react";
import type { Level } from "../types/report";
import { APP_FILE_COPY, APP_NAME_SUSPICIOUS, levelSummary, LEVELS } from "../lib/levels";
import type { Noun } from "../lib/tabs";
import RiskMeter from "./RiskMeter";
import { V_NOCODE } from "../lib/apkCopy";

type Props = {
  level: Level;
  headingRef: Ref<HTMLHeadingElement>;
  note?: string | null;   // D23: "Raised after the website checks." when the live link checks raised the verdict
  score?: number | null;  // D24: Report.risk_score; null = no meter (Can't judge)
  lowered?: string | null;   // D24: Report.lowered.text, when a brand-owned link (P1) really lowered the verdict
  noun?: Noun;               // what was checked, for the one line under the verdict
  appFile?: boolean;
  appProtected?: boolean;
  appNoCode?: boolean;       // Lv1c V-NOCODE: the file has no code files (the neutral apps.code_visibility record)
  appLookup?: boolean;
  headline?: string | null;  // D65: the API's own line for a lone free-hosted link, in place of the level's fixed line (Can't judge only)
  rbi?: { headline: string; sub: string | null } | null;
  children?: ReactNode;
};

// "Lowered from Likely scam: the link belongs to Jio (...)": the part up to the first colon is set as a serif lead-in; the text is the backend's, unchanged.
function LoweredText({ text }: { text: string }) {
  const m = /^(Lowered from [^:]+:)\s(.*)$/s.exec(text);
  return m ? <><b>{m[1]}</b> {m[2]}</> : <>{text}</>;
}

// The verdict: icon, word and colour (D4: always all three), the fixed one-line summary for the level, the "Lowered from..." line when a brand-owned
// link lowered it, and the optional score gauge.
export default function VerdictPanel({ level, headingRef, note = null, score = null, lowered = null, noun = "message", appFile = false, appProtected = false, appNoCode = false, appLookup = false, headline = null, rbi = null, children }: Props) {
  const lv = LEVELS[level];
  const warning = level === "likely_scam" || level === "suspicious";
  const reassurance = noun === "payment" ? "No money moves unless you approve it in your payment app."
    : noun === "app" ? "Nothing is installed unless you install it. Do not install this file."
    : "Nothing happens unless you act on it. Do not reply, open links or share any code.";
  let summary = (level === "cant_judge" && headline) || levelSummary(level, noun);
  let sub: string | null = warning ? reassurance : null;
  if (appFile) {
    const copy = APP_FILE_COPY[level];
    summary = copy?.headline ?? "This result uses static file metadata and any supplied answers. It cannot establish how the app behaves.";
    sub = copy?.sub ?? null;
    if (level === "cant_judge") summary = appProtected
      ? "The code appears protected. Only visible static metadata could be assessed."
      : appNoCode ? V_NOCODE : "The file could not be read. Its warning signs could not be assessed.";
  } else if (appLookup && rbi) {
    summary = rbi.headline;
    sub = rbi.sub;
  } else if (appLookup && level === "suspicious") {
    summary = APP_NAME_SUSPICIOUS.headline;
    sub = APP_NAME_SUSPICIOUS.sub;
  } else if (appLookup && level === "no_warning_signs") {
    summary = "The supplied package is listed in the RBI directory copy. App identity has not been verified.";
  }
  return <div className="rv-head">
    <div><span className="rv-pill">
      <svg viewBox="0 0 24 24" width="24" height="24" style={{ color: lv.color }} fill="currentColor" aria-hidden="true"><circle cx="12" cy="12" r="11" /><path d={lv.icon} fill="none" stroke="var(--on-color)" strokeWidth="2.6" strokeLinecap="round" /></svg>{lv.word}
    </span><h1 className="vline" ref={headingRef} tabIndex={-1}>{summary}</h1>
    {sub && <p className="rv-reassure">{sub}</p>}
    {note && <p className="vraised" role="status">{note}</p>}
    {lowered && <p className="vlowered"><LoweredText text={lowered} /></p>}
    {children}</div>
    {score !== null && <RiskMeter score={score} />}
  </div>;
}
