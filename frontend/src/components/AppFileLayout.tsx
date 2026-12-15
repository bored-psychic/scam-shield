import { Fragment, useId, useRef, useState, type CSSProperties, type KeyboardEvent, type ReactNode, type Ref } from "react";
import type { Details, Report } from "../types/report";
import { EFFECT_COLOR, EFFECT_ICON, LEVELS } from "../lib/levels";
import { factText, notCheckedHere, showWhy } from "../lib/facts";
import { appFindingText } from "../lib/appFindings";
import { apkFacts, CAT_H, CAT_I, COV_H, COV_I, hasNoCode, TAB_ABOUT, tabAfterKey, TAB_READ, TAB_SHOWS, tabPermissions, V_NOCODE } from "../lib/apkCopy";
import { APK_CATEGORIES, APK_HEADLINES, APK_PLAIN } from "../lib/apkPlain";
import { CALL_URL, CYBERCRIME_URL, HELP_COPY } from "../lib/helpline";
import FactRows from "./FactRows";
import { GamblingCard, isGamblingCardFact } from "./DetailsPanel";
import "../styles/apk-result.css";

type TabKey = "shows" | "read" | "perms" | "about";
type Props = {
  report: Report;
  details: Details;
  headingRef: Ref<HTMLHeadingElement>;
  warningCount: number;
  why: ReactNode;
  advice: ReactNode;
  lendingRights: ReactNode;
  warning: boolean;
  privacy: string;
};

const categoryIcons = new Map([
  ["loan_predatory", "M5 3h14v18l-3-2-4 2-4-2-3 2zM8 8h8m-8 4h8"],
  ["gambling_real_money", "M4 4h16v16H4zM8 8h.01M16 8h.01M12 12h.01M8 16h.01M16 16h.01"],
  ["phishing_impersonation", "M12 3l7 3v6c0 4.5-3 7.7-7 9-4-1.3-7-4.5-7-9V6zM12 8v5m0 3h.01"],
  ["sms_otp_theft", "M4 5h16v11H8l-4 4zM8 9h8m-8 3h5"],
  ["spyware_data_theft", "M4 6h16v13H4zM8 6V4h8v2m-8 6h8m-8 3h5"],
  ["banking_overlay", "M3 5h13v10H3zM8 15v4h13V9h-5"],
  ["dropper_loader", "M12 3v12m-4-4 4 4 4-4M4 15v5h16v-5"],
  ["device_control", "M3 3l18 18M10.6 6.1A9.8 9.8 0 0 1 21 12a12 12 0 0 1-2.3 3M6.6 6.6A12 12 0 0 0 3 12s3.5 7 9 7a8.7 8.7 0 0 0 4.4-1.2"],
  ["code_not_visible", "M6 10h12v10H6zM8 10V7a4 4 0 0 1 8 0v3m-4 4v2"],
]);

export default function AppFileLayout({ report, details, headingRef, warningCount, why, advice, lendingRights, warning, privacy }: Props) {
  const { categories, coverage, permissions, lines } = apkFacts(report);
  const hasGamblingCard = details.facts.some((f) => f.key === "gambling_assessment");
  const technical = details.facts.filter((f) =>
    !f.key.startsWith("category_") && !f.key.startsWith("coverage_") && f !== permissions && !(hasGamblingCard && isGamblingCardFact(f)));
  const level = LEVELS[report.level];
  const brief = APK_HEADLINES[report.level === "promotional" ? "cant_judge" : report.level];
  const noCode = report.level === "cant_judge" && hasNoCode(report);
  const base = useId();
  const tabs: { key: TabKey; label: string }[] = [
    { key: "shows", label: TAB_SHOWS },
    ...(coverage.length ? [{ key: "read" as const, label: TAB_READ }] : []),
    ...(permissions ? [{ key: "perms" as const, label: tabPermissions(lines.length) }] : []),
    { key: "about", label: TAB_ABOUT },
  ];
  const [labOpen, setLabOpen] = useState(false);
  const [active, setActive] = useState<TabKey>("shows");
  const tabRefs = useRef<Partial<Record<TabKey, HTMLButtonElement | null>>>({});
  const ids = (k: TabKey) => ({ tab: `${base}-tab-${k}`, panel: `${base}-panel-${k}` });
  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    const next = tabAfterKey(tabs.length, tabs.findIndex((t) => t.key === active), e.key);
    if (next === null) return;
    e.preventDefault();
    const key = tabs[next].key;
    setActive(key);
    tabRefs.current[key]?.focus();
  }
  const none = categories.find((f) => f.key === "category_none");
  const threats = categories.filter((f) => f.key !== "category_none");
  const hasMoreWarnings = report.evidence.filter((e) => e.effect === "danger" || e.effect === "caution").length > 3;
  const identity = (key: string) => {
    const fact = details.facts.find((f) => f.key === key);
    return fact ? appFindingText(factText(fact)) : null;
  };
  const appLabel = identity("label");
  const packageVersion = [identity("package"), identity("version")].filter(Boolean).join(" · ");
  const sent = [...new Set(details.facts.flatMap((f) => (f.sent ? [f.sent] : [])))];
  const aboutParagraphs = details.note?.split(/\n\s*\n|(?<=\.)\s+(?=In code files|It checks the v1|Permissions and text matches)/) ?? [];
  const panels: Record<TabKey, ReactNode> = {
    shows: <>
      {why}
      {categories.length > 0 && <section className="apk-cats" aria-label={CAT_H}>
        <h3>{CAT_H}</h3>
        <p className="note">{CAT_I}</p>
        {none && <p className="apk-cat-none" data-fact-key={none.key}>{hasMoreWarnings
          ? "The warning signs found do not match a specific threat category. See Why and Other observations."
          : none.value}</p>}
        {threats.length > 0 && <ul>{threats.map((f) => <li key={f.key} data-fact-key={f.key} className="apk-cat">
          <i aria-hidden="true" style={{ color: EFFECT_COLOR[f.effect] }}>{EFFECT_ICON[f.effect]}</i>
          <span><b>{f.label}</b><span className="apk-basis">{f.value}</span></span>
        </li>)}</ul>}
      </section>}
      <GamblingCard details={details} technical />
      {technical.length > 0 && <details className="facts sheet app-technical">
        <summary>Technical details</summary>
        <FactRows identifyFacts facts={technical.map((f) => ({ ...f, value: f.value === null ? null : appFindingText(f.value), why: f.why === null ? null : appFindingText(f.why) }))} />
      </details>}
    </>,
    read: <section className="apk-cov" aria-label={COV_H}>
      <h3>{COV_H}</h3>
      <p className="note">{COV_I}</p>
      <dl>{coverage.map((f) => <div key={f.key} data-fact-key={f.key} className={`apk-cov-row ${f.status}`}>
        <dt><i aria-hidden="true" style={{ color: EFFECT_COLOR[f.effect] }}>{EFFECT_ICON[f.effect]}</i>{f.label}</dt>
        <dd>{f.value}</dd>
      </div>)}</dl>
    </section>,
    perms: permissions && <section className="apk-perms" aria-label={permissions.label} data-fact-key={permissions.key}>
      <h3>{permissions.label}</h3>
      {lines.length ? <ol>{lines.map((line, i) => <li key={i}>
        {line.split(/(?<=\.)(?=\w)/).map((part, index) => <Fragment key={index}>
          {index > 0 && <wbr />}{part}
        </Fragment>)}
      </li>)}</ol> : <p>{factText(permissions)}</p>}
      {!notCheckedHere(permissions) && showWhy(permissions) && <p className="note">{appFindingText(permissions.why!)}</p>}
      {permissions.source && permissions.status === "ok" && <p className="note">{permissions.source}</p>}
    </section>,
    about: <section className="apk-about" aria-label={TAB_ABOUT}>
      <h3>{TAB_ABOUT}</h3>
      {aboutParagraphs.map((paragraph, index) => <p className="apk-note" key={index}>{paragraph}</p>)}
    </section>,
  };
  const privacyNote = <div className="apk-privacy">
    <p className="note">{categories.length > 0 && <>{APK_PLAIN.riskLimit} </>}{privacy}</p>
    {sent.length > 0 && <p className="note sent">Sent off this device: {sent.join("; ")}</p>}
  </div>;
  const prioritizeAdvice = warning || report.level === "cant_judge";
  const nextSteps = <div className="apk-advice">
    <div className="apk-steps">{!prioritizeAdvice && lendingRights}{advice}</div>
    {warning && <section className="apk-help" aria-labelledby={`${base}-help`}>
      <div>
        <h2 id={`${base}-help`}>{APK_PLAIN.helpHeading}</h2>
        <p>{APK_PLAIN.helpLine}</p>
      </div>
      <div className="helpbtns">
        <a className="callbtn" href={CALL_URL}>{HELP_COPY.call}</a>
        <a className="ghost helplink" href={CYBERCRIME_URL} target="_blank" rel="noopener noreferrer">{APK_PLAIN.helpPortal} <span aria-hidden="true">↗</span></a>
      </div>
    </section>}
  </div>;
  const labId = `${base}-lab`;

  return <div className="apk-result">
    <div className="apk-brief">
      <div className="apk-verdict">
        <div className="apk-verdict-meta">
          <span className="apk-level" style={{ "--apk-level-color": level.color } as CSSProperties}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="12" cy="12" r="11" />
              <path d={level.icon} fill="none" stroke="var(--on-color)" strokeWidth="2.6" strokeLinecap="round" />
            </svg>{level.word}
          </span>
          <span className="apk-mono">{APK_PLAIN.method}</span>
        </div>
        <h1 className="vline" ref={headingRef} tabIndex={-1}>{brief.headline}</h1>
        <p className="apk-sub">{noCode ? V_NOCODE : brief.sub}</p>
      </div>
      <section className="apk-identity" aria-label={details.title}>
        {(appLabel || packageVersion) && <div className="apk-identity-name">
          <span className="apk-identity-icon"><svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" aria-hidden="true">
            <rect x="6" y="2.5" width="12" height="19" rx="2.5" /><path d="M10.5 18.5h3" />
          </svg></span>
          <div>{appLabel && <p>{appLabel}</p>}{packageVersion && <p className="apk-mono">{packageVersion}</p>}</div>
        </div>}
        <dl className="apk-stats">
          <div><dt>{APK_PLAIN.warningSigns}</dt><dd>{warningCount}</dd></div>
          <div><dt>{APK_PLAIN.permissions}</dt><dd>{lines.length || APK_PLAIN.noPermissions}</dd></div>
          <div><dt>{APK_PLAIN.threatCategories}</dt><dd>{threats.length}</dd></div>
        </dl>
      </section>
    </div>
    {prioritizeAdvice && nextSteps}
    {categories.length > 0 ? <section className="apk-risks" aria-labelledby={`${base}-risks`}>
      <h2 id={`${base}-risks`}>{APK_PLAIN.riskHeading}</h2>
      {none ? <p>{APK_PLAIN.noCategory}</p> : <ul className="apk-risk-grid" role="list">{threats.map((fact) => {
        const id = fact.key.slice("category_".length);
        const copy = APK_CATEGORIES.get(id);
        const severity = fact.effect === "danger" || fact.effect === "caution" ? fact.effect : "neutral";
        return <li key={fact.key} className="apk-risk">
          <div className="apk-risk-meta" style={{ color: EFFECT_COLOR[severity] }}>
            <span className="apk-risk-icon"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d={categoryIcons.get(id) ?? categoryIcons.get("phishing_impersonation")} />
            </svg></span>
            <span>{APK_PLAIN.severity[severity]}</span>
          </div>
          <h3>{copy?.title ?? fact.label}</h3>
          <p>{copy?.line ?? fact.value}</p>
        </li>;
      })}</ul>}
      {privacyNote}
    </section> : privacyNote}
    {prioritizeAdvice ? lendingRights : nextSteps}
    <div className="apk-lab">
      <h2 className="apk-lab-heading"><button type="button" className="apk-lab-toggle" aria-expanded={labOpen} aria-controls={labId}
        aria-labelledby={`${labId}-title`} aria-describedby={`${labId}-description`} onClick={() => setLabOpen(!labOpen)}>
        <span className="apk-lab-badge" aria-hidden="true">{APK_PLAIN.labBadge}</span>
        <span>
          <span className="apk-lab-title" id={`${labId}-title`}>{APK_PLAIN.labHeading}</span>
          <span className="apk-lab-description" id={`${labId}-description`}>{APK_PLAIN.labLine}</span>
        </span>
        <span className="apk-lab-action" aria-hidden="true">{labOpen ? APK_PLAIN.labClose : APK_PLAIN.labOpen}</span>
      </button></h2>
      <div id={labId} hidden={!labOpen}>
        <div className="apk-tabs" role="tablist" aria-label={details.title} onKeyDown={onKey}>
          {tabs.map((t) => <button key={t.key} type="button" role="tab" id={ids(t.key).tab} aria-selected={t.key === active}
            aria-controls={ids(t.key).panel} tabIndex={t.key === active ? 0 : -1} ref={(el) => { tabRefs.current[t.key] = el; }}
            onClick={() => setActive(t.key)}>{t.label}</button>)}
        </div>
        {tabs.map((t) => <div key={t.key} role="tabpanel" id={ids(t.key).panel} aria-labelledby={ids(t.key).tab} tabIndex={0}
          className="apk-panel" hidden={t.key !== active}>
          {panels[t.key]}
        </div>)}
      </div>
    </div>
  </div>;
}
