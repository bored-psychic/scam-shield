import { API_MISS, rbiDetailsFacts, rbiEvidence, rbiHeadline, rbiNote, rbiReasons } from "../lib/rbiLookup";
import { useEffect, useId, useRef } from "react";
import type { Report } from "../types/report";
import { allEvidence, blips, reasonTargets, segments } from "../lib/evidence";
import { nounOfInput, TAB_NAME, TABS, type Noun, type TabKey } from "../lib/tabs";
import { routingNotice } from "../lib/routing";
import { resultRiskScore } from "../lib/risk";
import { reasonHint } from "../lib/resultHints";
import { tileSteps } from "../lib/investment";
import { canGetHelp, CALL_URL, CYBERCRIME_URL, HELP_COPY } from "../lib/helpline";
import { SENDER_TIP, showSenderTip } from "../lib/sender";
import { appFindingText } from "../lib/appFindings";
import { factText, notCheckedHere } from "../lib/facts";
import { linkPreviewFacts } from "../lib/links";
import { reviewNote } from "../lib/reviews";
import { paymentHasMore, paymentPreviewRows } from "../lib/payment";
import { EFFECT_COLOR, EFFECT_ICON } from "../lib/levels";
import ResultTile from "./ResultTile";
import VerdictPanel from "./VerdictPanel";
import WhatToDo from "./WhatToDo";
import DetailsPanel from "./DetailsPanel";
import LendingRights from "./LendingRights";
import WhyPanel from "./WhyPanel";
import LinkPanel from "./LinkPanel";
import AppFileLayout from "./AppFileLayout";
import { hasNoCode, hasProtectedCode } from "../lib/apkCopy";
import Light from "./Light";
import "../styles/result.css";

// The modified-app wording rule replaces the "Not in our list yet" reason with its own, so the reason no longer shows an unlisted app.
// The evidence still does: Suspicious with both piracy wording and the catalogue miss (and no gambling wording) is still an unlisted app.
const piracyMiss = (report: Report) => {
  const ids = new Set(report.evidence.map((e) => e.id));
  return report.level === "suspicious" && ids.has("apps.piracy_wording") && ids.has("apps.catalog_miss") && !ids.has("apps.gambling_keywords");
};

type Props = {
  report: Report;
  text: string;            // exactly what was sent, which the spans index
  onAgain: () => void;
  raised?: boolean;        // D23: the live link checks raised the verdict after it was first shown
  onExpand?: (url: string) => void;   // D23: reveal a short link's destination (asks the shortener only)
  expanding?: string | null;
  expandFailed?: readonly string[] | null;
  tab?: TabKey;            // the tab this was checked from
  noun?: Noun;             // what the tab was for; the Report's own input decides the wording when it has one (plan 6.4)
  onTab?: (k: TabKey) => void;   // back to home, on that tab
  onAppNavigate?: (mode: "questionnaire" | "upload") => void;
};

export default function Result({ report, text, onAgain, raised = false, onExpand, expanding = null, expandFailed = null, tab = "message", noun: tabNoun = "message", onTab, onAppNavigate }: Props) {
  const noun = nounOfInput(report.input, tabNoun), app = noun === "app";
  const cueId = useId();
  const heading = useRef<HTMLHeadingElement>(null);
  const helpHeading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    heading.current?.focus({ preventScroll: true });
  }, []);
  const notice = routingNotice(tab, report.input);
  const targets = reasonTargets(report);
  const warning = canGetHelp(report.level);
  const severities = targets.map(e => warning && e?.effect === "danger" ? "Serious" : warning && e?.effect === "caution" ? "Caution" : "Noted");
  const inputTitle = app ? report.details?.title ?? "App details" : report.input === "qr" ? "QR details" :
    { message: "Your message", email: "Your email", link: "The link you checked", payment: "The payment request" }[noun];
  const evidence = allEvidence(report);
  // A lookalike finding can share the URL span with the phishing finding. Point
  // at the named brand instead when the report also located it in the text.
  const anchors = targets.map(target => {
    if (target?.id !== "link.lookalike") return target;
    return evidence.find(e => e.id === "tactic.authority" && e.quote && target.title.startsWith(`Uses the name ${e.quote},`)) ?? target;
  });
  const showText = !app && report.input !== "qr" && !!text;
  const lookup = app && report.input === "app";
  const details = lookup && report.details ? { ...report.details, facts: rbiDetailsFacts(report.details.facts), note: rbiNote(report.details.note) } : report.details;
  const file = app && details?.title === "App file";
  const appFile = app && (file || report.evidence.some(e => e.id === "apps.apk_unreadable") ||
    !!details?.facts.some(f => f.key === "package" && f.source === "Static APK metadata"));
  const warnings = app && !file ? blips(report) : [];
  const fileWarningCount = file ? targets.filter(e => e?.effect === "danger" || e?.effect === "caution").length : 0;
  const previewFacts = file ? ["label", "package", "version", "permissions", "signer"].flatMap(key =>
    details.facts.filter(f => f.key === key)) : details?.facts.slice(0, 5);
  const cameraRequested = file && (details?.facts.find(f => f.key === "permissions")?.value?.split("\n")
    .includes("android.permission.CAMERA") ?? false);
  const hashAttempted = app && details?.facts.some(f => f.key === "hash_reputation" && f.sent);
  let privacy = "Checked on this device · nothing was stored";
  if (app) privacy = appFile ? "The file is analysed without installing or running it and is not kept." : "No file was analysed.";
  if (hashAttempted) privacy = "Static check on this device · optional hash lookup attempted";
  const marked = showText && <div className="rv-message">{segments(text, evidence, report.level).map((s,i) => {
    if (!s.cluster) return s.text;
    const numbers = anchors.flatMap((e,n) => e && s.cluster!.members.includes(e) ? [n+1] : []);
    return <mark key={i} className={s.cluster.effect + (numbers.length ? "" : " unnumbered")}>{s.text}{numbers.map(n => <sup key={n} aria-label={`Reason ${n}`}>{n}</sup>)}</mark>;
  })}</div>;
  const summaryFacts = <dl className="rv-facts">{previewFacts?.map(f => <div key={f.key}><dt>{f.label}</dt><dd>{file ? appFindingText(factText(f)) : factText(f)}</dd></div>)}</dl>;
  // The Link tile only: a short preview of the link's own facts (the dialog's rows, same marker and wording) and a plain-text cue that the tile opens.
  const linkTile = report.input === "link" && report.children.length > 0;
  const review = linkTile && report.children.length === 1 ? report.children[0].link?.web_reviews : undefined;
  const reviewWarning = review?.state === "ready" && review.floor;
  const reviewPreview = review?.state === "ready" ? "Public reviews checked."
    : review?.state === "limited" || review?.state === "error" ? reviewNote(review) : null;
  const linkFacts = linkPreviewFacts(report);
  const linkPreview = linkFacts.length > 0 && <dl className="rv-linkfacts">{linkFacts.map(f => {
    const effect = notCheckedHere(f) ? "neutral" : f.effect;
    return <div key={f.key}><dt>{f.label}</dt><dd><i aria-hidden="true" style={{ color: EFFECT_COLOR[effect] }}>{EFFECT_ICON[effect]}</i><span>{factText(f)}</span></dd></div>;
  })}</dl>;
  // The Payment tile for a UPI ID only: up to three rows read from the ID string and the Report's own facts, in the Link tile's row style.
  const payRows = paymentPreviewRows(report, text);
  const payPreview = payRows.length > 0 && <dl className="rv-linkfacts">{payRows.map(r => <div key={r.key}><dt>{r.label}</dt><dd><span>{r.value}</span></dd></div>)}</dl>;
  const cue = linkTile ? "Website details" : payRows.length > 0 && paymentHasMore(report) ? "Details" : null;
  const websiteDetails = report.children.length > 0 && <LinkPanel report={report} onExpand={onExpand} expanding={expanding} expandFailed={expandFailed} />;
  const inputReasons = review?.state === "ready" ? report.reasons.filter(reason => !review.reasons.includes(reason)) : report.reasons;
  const inputDetails = <><h2>{inputTitle}</h2>{marked}{report.meta.truncated && <p>Only the first part of this long message was read.</p>}
    {showText && inputReasons.length > 0 && <ol className="rv-steps">{inputReasons.map(reason => <li key={reason}>{reason}</li>)}</ol>}
    {details && <DetailsPanel details={details} collapsible={file} />}
    {websiteDetails}
    {app && <>{warnings.length > 0 && <p>{warnings.length} warning sign{warnings.length === 1 ? "" : "s"}</p>}<WhyPanel reasons={report.reasons} targets={targets} pointable={[]} onPoint={() => {}} noun={noun} appEvidence={lookup ? rbiEvidence(report, report.evidence) : report.evidence} appWarnings={warnings} appFile={file} appCantJudge={report.level === "cant_judge"} /><LendingRights report={report} /></>}
    <p className="rv-label">{privacy}</p></>;
  const advice = <WhatToDo advice={report.advice} level={report.level} tip={showSenderTip(report) ? SENDER_TIP : null} separateHelp />;
  // U1: the one-hour hint is the Call link's aria-label and title only (the old Helpline row's, lost in the v3 tile and restored 2026-12-10).
  const actions = <div className="rv-actions"><a href={CALL_URL} aria-label={`Call now. ${HELP_COPY.hint}`} title={HELP_COPY.hint}>Call now</a><a href={CYBERCRIME_URL} target="_blank" rel="noopener noreferrer">Report online ↗</a></div>;
  function jumpToHelp() {
    const target = helpHeading.current;
    if (!target) return;
    target.focus({ preventScroll: true });
    target.parentElement?.scrollIntoView({ block: "nearest" });
  }
  const verdict = <VerdictPanel level={report.level} headingRef={heading} headline={evidence.find(e => e.id === "link.free_hosting_headline")?.title}
                                appProtected={app && hasProtectedCode(report)} appNoCode={app && hasNoCode(report)}
                                note={raised ? "Raised after the website checks." : null}
                                appLookup={app && report.input === "app"} rbi={rbiHeadline(report)} appFile={appFile} score={resultRiskScore(report)} lowered={report.lowered?.text ?? null} noun={noun}>
    {app && report.input === "app" && (report.reasons.includes(API_MISS) || piracyMiss(report)) && <div className="app-result-actions" role="group" aria-label="Lookup next steps">
      <button type="button" className="go" onClick={() => onAppNavigate?.("questionnaire")}>Answer the questionnaire</button>
      <button type="button" className="ghost" onClick={() => onAppNavigate?.("upload")}>Upload the file</button>
    </div>}
    {warning && <button type="button" className="ghost rv-report-jump" onClick={jumpToHelp}>Already acted? Get help <span aria-hidden="true">↓</span></button>}
  </VerdictPanel>;
  const top = <>
      <div className="rtop">
        <button className="ghost back" type="button" onClick={onAgain}><Light />← Check something else</button>
        <div className="rtabs" role="group" aria-label="What was checked">
          {TABS.map((k) => (
            <button key={k} type="button" className="rtab" aria-pressed={k === tab} onClick={() => onTab?.(k)}>{TAB_NAME[k]}</button>
          ))}
        </div>
      </div>
      {notice && <p className="routed" role="status">{notice}</p>}</>;
  if (file && details) return <section className="result rv rv-apk">
      {top}
      <AppFileLayout report={report} details={details} headingRef={heading} warningCount={fileWarningCount}
        warning={warning} privacy={privacy} advice={advice} lendingRights={<LendingRights report={report} />}
        why={<>{fileWarningCount > 0 && <p className="apk-count">{fileWarningCount} warning sign{fileWarningCount === 1 ? "" : "s"}</p>}
          <WhyPanel reasons={report.reasons} targets={targets} pointable={[]} onPoint={() => {}} noun={noun} appEvidence={report.evidence} appFile
            appCantJudge={report.level === "cant_judge"} appCameraRequested={cameraRequested} />
          {report.level === "cant_judge" && !hasNoCode(report) && <p className="note">{hasProtectedCode(report)
            ? "The code appears protected. Only visible static metadata could be assessed."
            : "The file could not be read. Its warning signs could not be assessed."}</p>}</>} />
    </section>;
  return <section className="result rv" data-review-floor={reviewWarning && !review.ticket || undefined}>
      {top}
      {verdict}
      <div className="rv-content">
        <section className="rv-reasons">
          <div className="rv-caption"><h2 className="rv-label">{warning ? "What looks wrong" : "What we checked"}</h2>
            <span>{warning ? [`${targets.length} ${targets.length === 1 ? "sign" : "signs"}`, ...["Serious","Caution","Noted"].flatMap(s => {
              const count = severities.filter(v => v === s).length;
              return count ? [`${count} ${s}`] : [];
            })].join(" · ") : report.level === "cant_judge" ? "Insufficient information" : "No warning signs"}</span></div>
          {!report.reasons.length && <p>{report.level === "no_warning_signs" ? `No warning signs were found in this ${noun}.` : "No additional findings."}</p>}
          <div className="rv-row">{(lookup ? rbiReasons(report, report.reasons) : report.reasons).map((reason,i) => {
            const e = targets[i], quote = anchors[i]?.quote, severity = severities[i], title = `Reason ${i+1}: ${reason}`;
            const copy = <><div className={`rv-severity ${severity.toLowerCase()}`}><b aria-label={`Reason ${i+1}`}>{i+1}</b>{severity}</div><h3>{reason}</h3>
              <p className="rv-hint">{file ? appFindingText(reasonHint(reason,e)) : reasonHint(reason,e)}</p>{quote && <p className="rv-quote">Found: “{quote}”</p>}</>;
            return <ResultTile key={reason} title={title} order={i+1} className={e?.id.startsWith("web_reviews.") ? "rv-review-reason" : undefined} detail={<>{copy}<h2>{inputTitle}</h2>{showText ? marked : summaryFacts}
              {websiteDetails}</>}>
              {copy}
              <span className="rv-reason-cue" aria-hidden="true">View details <span>›</span></span>
            </ResultTile>;
          })}</div>
        </section>
        <div className={`rv-lower ${warning ? "with-help" : ""}`}>
          <ResultTile title={inputTitle} order={targets.length+1} detail={inputDetails} describedBy={cue ? cueId : undefined}><h2 className="rv-label">{inputTitle}</h2>{showText ? marked : summaryFacts}{linkTile && linkPreview}{payPreview}{reviewPreview && <div className="note" role="status">{reviewPreview}</div>}<small>{privacy}</small>{cue && <span className="rv-cue" id={cueId}>{cue} <span aria-hidden="true">›</span></span>}</ResultTile>
          <ResultTile title="What to do" order={targets.length+2} detail={<>{advice}{warning && actions}</>}><h2 className="rv-label">What to do</h2><ol className="rv-steps">{tileSteps(report.advice).map((a,i) => <li key={i}>{a}</li>)}</ol></ResultTile>
          {warning && <ResultTile title="If you already acted" className="rv-help" order={targets.length+3} detail={<><h2>If you already acted</h2><strong>1930</strong><p>If you paid money or shared an OTP, PIN or card details, call the national cyber crime helpline now.</p>{actions}</>}>
            <h2 className="rv-label" ref={helpHeading} tabIndex={-1}>If you already acted</h2><strong>1930</strong><p>Call the cyber crime helpline.</p>{actions}</ResultTile>}
        </div>
      </div>
    </section>;
}
