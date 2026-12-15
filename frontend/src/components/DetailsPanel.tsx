import type { Details, Fact } from "../types/report";
import Light from "./Light";
import FactRows from "./FactRows";
import { appFindingText } from "../lib/appFindings";

type Props = { details: Details; collapsible?: boolean };

export const isGamblingCardFact = (f: Fact) => f.key === "gambling_assessment" || f.key === "gambling_coverage" || f.key.startsWith("gambling_clue_");

/** The APK gambling card shows a content assessment apart from the security verdict. */
export function GamblingCard({ details, technical = false }: { details: Details; technical?: boolean }) {
  const gambling = details.facts.find((f) => f.key === "gambling_assessment");
  const coverage = details.facts.find((f) => f.key === "gambling_coverage");
  const clues = details.facts.filter((f) => f.key.startsWith("gambling_clue_"));
  if (gambling && technical) return <section className="app-gambling" aria-label="Gambling check">
    <div data-fact-key={gambling.key}>
      <h3>Gambling check</h3>
      <p>{gambling.value}</p>
      <p className="note">{gambling.why}</p>
      {gambling.source && gambling.status === "ok" && <p className="note">{gambling.source}</p>}
    </div>
    {(clues.length > 0 || coverage) && <div className="facts sheet">
      <FactRows identifyFacts facts={coverage ? [...clues, coverage] : clues} />
    </div>}
  </section>;
  return gambling ? <section className="app-gambling" aria-label="Gambling check">
    <h3>Gambling check</h3>
    <p>{gambling.value}</p>
    {clues.length > 0 && <ul>{clues.map((f) => <li key={f.key}>{f.value}</li>)}</ul>}
    <p className="note">{coverage?.value}</p>
    <p className="note">{gambling.why}</p>
  </section> : null;
}

// Report.details (v6): the fact sheet of an input that is not a link: payment details, app details or sender details. The same rows as a link's "Website details" (icon + colour
// per effect, a "why" line for red flags, and the source). APK file facts can be collapsed behind Technical details.
// Every value, effect and line comes from the API; nothing here judges anything. Off-device disclosures remain visible even when facts are collapsed.
export default function DetailsPanel({ details, collapsible = false }: Props) {
  const sent = [...new Set(details.facts.flatMap((f) => (f.sent ? [f.sent] : [])))];
  const note = details.note && <div className="note">{details.note}</div>;
  const sentNote = sent.length > 0 && <div className="note sent">Sent off this device: {sent.join("; ")}</div>;
  return (
    <div className={`box link g-link g-details${collapsible ? " app-technical-panel" : ""}`} role="group" aria-label={details.title}>
      <Light />
      <h2 className="sect" style={{ margin: 0 }}>{details.title}</h2>
      <GamblingCard details={details} />
      {collapsible ? <details className="facts sheet app-technical">
        <summary>Technical details</summary>
        <FactRows facts={details.facts.map((f) => ({ ...f, value: f.value === null ? null : appFindingText(f.value), why: f.why === null ? null : appFindingText(f.why) }))} />
        {note}
      </details> : <>
        <div className="facts sheet"><FactRows facts={details.facts} />{sentNote}</div>
        {note}
      </>}
      {collapsible && sentNote && <div className="facts sheet">{sentNote}</div>}
    </div>
  );
}
