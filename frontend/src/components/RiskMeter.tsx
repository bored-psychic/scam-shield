import { bandOf, EDGES, METER_NOTE } from "../lib/risk";
import ResultTile from "./ResultTile";

export default function RiskMeter({ score }: { score: number }) {
  const band = bandOf(score).name;
  const color = score < EDGES[0] ? "var(--green)" : score < EDGES[1] ? "var(--amber)" : "var(--red)";
  const gauge = <div className="rv-gauge" role="meter" aria-label="Risk score" aria-valuemin={0} aria-valuemax={100} aria-valuenow={score}
    aria-valuetext={`${score} out of 100, in the ${band} range`}>
    <div className="rv-arc"><svg viewBox="0 0 240 130" aria-hidden="true">
      <g fill="none" strokeWidth="16" strokeLinecap="round"><path d="M20 118a100 100 0 0 1 200 0" stroke="var(--line)" />
        {score > 0 && <path d="M20 118a100 100 0 0 1 200 0" stroke={color} pathLength="100" strokeDasharray={`${score} 100`} />}</g>
    </svg><b>{score}</b></div>
    <div>
      <span className="rv-label">Risk score</span>
      <strong style={{ color }}>{score < EDGES[0] ? "No signs" : score < EDGES[1] ? "Suspicious" : "Likely scam"}</strong>
      <small><span className="rv-score-note-full">Out of 100 · counts signs</span><span className="rv-score-note-short">/100 · counts signs</span></small>
    </div>
  </div>;
  return <ResultTile className="rv-score" order={0} title="Risk score" detail={<>{gauge}<p>{METER_NOTE}</p></>}>{gauge}</ResultTile>;
}
