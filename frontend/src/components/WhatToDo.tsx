import type { Level } from "../types/report";
import { canGetHelp } from "../lib/helpline";
import { INVEST_ADVICE, INVEST_HEADING, isInvestAdvice } from "../lib/investment";
import Helpline from "./Helpline";
import Light from "./Light";

type Props = { advice: string[]; level: Level; tip: string | null; separateHelp?: boolean };

/** text with every sender ID in it (JM-JIOCPN-P) kept on one line: a browser would otherwise break it at a hyphen. */
function NoBreakIds({ text }: { text: string }) {
  const parts = text.split(/(\b[A-Z]{2}-[A-Z0-9]{6}(?:-[PSTG])?\b)/);
  return <>{parts.map((p, i) => (i % 2 ? <span key={i} className="nobr">{p}</span> : p))}</>;
}

/* What to do now: Report.advice as a numbered list, as the backend wrote it, in its order (D24: the tick boxes are gone). The numbers are drawn
   by CSS counters on a real <ol>, so assistive tech still reads a list of N steps. On a warning verdict (Suspicious, Likely scam) the single helpline
   row (Helpline: 1930 and cybercrime.gov.in) sits under the steps, always visible; no other level shows it. The investment card (lib/investment.ts) is the one
   advice line the API adds when an investment-scam rule fired, shown above the steps. The tip is the "check who sent it" note (lib/sender.ts, D22). */
export default function WhatToDo({ advice, level, tip, separateHelp = false }: Props) {
  const card = advice.some(isInvestAdvice);   // the API adds the SEBI line when an investment-scam rule fired; it is shown as a card, not as a numbered step
  const steps = advice.filter((a) => !isInvestAdvice(a));
  return (
    <div className="box todo g-todo">
      <Light />
      <span className="sect" style={{ margin: 0 }}>What to do now</span>
      {card && (
        <aside className="investcard" lang="en" aria-label={INVEST_HEADING}>
          <b>{INVEST_HEADING}</b>
          <p>{INVEST_ADVICE}</p>
        </aside>
      )}
      <ol className="steplist" role="list">
        {steps.map((a, i) => <li key={i}>{a}</li>)}
      </ol>
      {tip && <p className="sendertip"><b>Tip</b><NoBreakIds text={tip} /></p>}
      {!separateHelp && canGetHelp(level) && <Helpline />}
    </div>
  );
}
