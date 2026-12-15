import type { Fact } from "../types/report";
import { EFFECT_COLOR, EFFECT_ICON } from "../lib/levels";
import { factText, notCheckedHere, showWhy } from "../lib/facts";

// The rows of a fact sheet: label, a shape + colour per effect, the value, for a red flag one line on why it matters, and where the fact came from. Shared by a link's
// "Website details" (WebsiteDetails) and by Report.details (DetailsPanel). Unavailable lookups use the neutral marker.
export default function FactRows({ facts, identifyFacts = false }: { facts: Fact[]; identifyFacts?: boolean }) {
  return (
    <dl>
      {facts.map((f) => {
        const unavailable = notCheckedHere(f);
        const effect = unavailable ? "neutral" : f.effect;
        return <div key={f.key} className={`frow ${unavailable ? "skipped" : f.status}`} data-fact-key={identifyFacts ? f.key : undefined}>
          <dt>{f.label}</dt>
          <dd>
            <span className="fval">
              <i aria-hidden="true" style={{ color: EFFECT_COLOR[effect] }}>{EFFECT_ICON[effect]}</i>
              <span>{factText(f)}</span>
            </span>
            {!unavailable && showWhy(f) && <small>{f.why}</small>}
            {f.source && f.status === "ok" && <small className="src">{f.source}</small>}
          </dd>
        </div>;
      })}
    </dl>
  );
}
