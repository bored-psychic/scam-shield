import type { Evidence } from "../types/report";
import { EFFECT_COLOR } from "../lib/levels";
import type { Noun } from "../lib/tabs";
import Light from "./Light";
import { appFindingGroups, appFindingText } from "../lib/appFindings";

type Props = {
  reasons: string[];                // Report.reasons (at most 3), shown as sent
  targets: (Evidence | null)[];     // reasonTargets(): the evidence each reason is the title of
  pointable: boolean[];             // per reason: whether that evidence has an underlined part
  onPoint: (e: Evidence) => void;
  noun?: Noun;                      // what was checked
  appEvidence?: Evidence[];
  appWarnings?: Evidence[];         // the exact evidence counted by the radar
  appFile?: boolean;
  appCantJudge?: boolean;
  appCameraRequested?: boolean;
  numbered?: boolean;
};

// Why: the reasons as buttons. Tapping one pulses its part of the message; a reason with nothing to point at (the wording model, a
// disguised link, "Too little text to judge") does nothing and says nothing about the message.
export default function WhyPanel({ reasons, targets, pointable, onPoint, noun = "message", appEvidence, appWarnings, appFile = false, appCantJudge = false, appCameraRequested = false, numbered = false }: Props) {
  const warnings = appWarnings ?? appEvidence ?? [];
  const observations = appEvidence?.filter((e) => !(appFile ? targets : warnings).includes(e)) ?? [];
  const row = (title: string, e: Evidence | null) => <div key={e?.id ?? title} className="reason nospan">
    <span className="dot" style={{ background: e ? EFFECT_COLOR[e.effect] : "var(--grey)" }}></span>
    <span>{title}{e?.detail && <small className="app-finding-detail">
      {appFile ? appFindingText(e.detail) : e.detail}
      {appCameraRequested && e.id === "apps.loan_profile" && " Camera access is also requested."}
    </small>}</span>
  </div>;
  const findings = (evidence: Evidence[]) => <div className="reasons app-findings">
    {appFindingGroups(evidence).map((group) => <section className="finding-group" key={group.title} role="group" aria-label={group.title}>
      <h3>{group.title}</h3>
      {group.findings.map((e) => row(e.title, e))}
    </section>)}
  </div>;
  const hasReasons = appFile ? reasons.length > 0 : warnings.length > 0;
  return (
    <div className="box g-why">
      <Light />
      {appEvidence ? <>
        <section aria-label="Why">
          <h2 className="sect">Why</h2>
          {hasReasons ? appFile ? <div className="reasons app-findings">{reasons.map((title, i) => row(title, targets[i]))}</div>
            : findings(warnings) : <div className="note">{appCantJudge ? "Warning signs could not be assessed from the available information." : <>No warning signs were found in this {noun}.</>}</div>}
        </section>
        {observations.length > 0 && <section aria-label="Other observations">
          <h2 className="sect">Other observations</h2>
          {appFile ? <div className="reasons app-findings">{observations.map((e) => row(e.title, e))}</div> : findings(observations)}
        </section>}
        {appFile && <p className="note">These are static clues from the file, not proof of how the app behaves.</p>}
      </> : <><span className="sect">Why</span>{reasons.length === 0 ? <div className="note">No warning signs were found in this {noun}.</div> : (
        <div className="reasons">
          {reasons.map((r, i) => {
            const t = targets[i];
            return (
              <button key={r} type="button" className={pointable[i] ? "reason" : "reason nospan"} onClick={() => { if (t && pointable[i]) onPoint(t); }}>
                {numbered && pointable[i] ? <span className="reason-number" aria-label={`Reason ${i + 1}`}>{i + 1}</span> : <span className="dot" style={{ background: t ? EFFECT_COLOR[t.effect] : "var(--grey)" }}></span>}
                <span>{r}{pointable[i] && <small lang="en">Tap to see it in the {noun}</small>}</span>
              </button>
            );
          })}
        </div>
      )}</>}
    </div>
  );
}
