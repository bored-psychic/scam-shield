import Light from "./Light";
import { samplesFor, SAMPLES, type MessageKind, type Sample, type PaymentMode, type AppMode, type TabKey } from "../lib/tabs";

// The sample chips of docs/design/tabs-home.html. A chip only fills in its tab (lib/tabs.ts): its verdict comes from the API like any other message's, when the user presses Check.
// On SMS / Email only the chips of the selected kind are shown (D37). `samples` is for tests; the page always shows the audited set.
export default function Examples({ tab, kind, payMode, appMode, onPick, samples = SAMPLES }: { tab: TabKey; kind: MessageKind; payMode?: PaymentMode; appMode?: AppMode; onPick: (s: Sample) => void; samples?: readonly Sample[] }) {
  const shown = samplesFor(tab, { kind, payMode, appMode }, samples);
  if (!shown.length) return null;
  return (
    <section className="hero">
      <div className="ex"><span>Try a sample:</span>
        {shown.map((s) => <button key={s.id} type="button" onClick={() => onPick(s)}><Light />{s.label}</button>)}
      </div>
    </section>
  );
}
