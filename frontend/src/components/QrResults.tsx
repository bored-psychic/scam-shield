import type { QrResponse } from "../api";
import DetailsPanel from "./DetailsPanel";
import FactRows from "./FactRows";

const LABELS = { likely_scam: "Strong warning signs", suspicious: "Warning signs found", no_warning_signs: "No warning signs found", cant_judge: "Cannot verify", promotional: "Promotional" };
// These compatibility rows belong to the older text-payment report. The QR
// card already states bank and identity uncertainty in its dedicated fields.
const LEGACY_FIELDS = new Set(["handle", "linked_bank", "recipient_type", "mcc", "registered_name"]);
export default function QrResults({ codes }: { codes: QrResponse["codes"] }) {
  return codes.map(({ kind, report }, index) => <article key={index} className="qr-result" aria-label={`QR code ${index + 1}`}>
      <h3>QR code {index + 1} · {kind === "upi" ? "UPI payment" : kind === "website" ? "Website link" : "Unsupported content"}</h3>
      <p><strong>{LABELS[report.level]}</strong></p>
      <ul>{report.reasons.map((reason, i) => <li key={i}>{reason}</li>)}</ul>
      {report.details && <DetailsPanel details={{ ...report.details,
        facts: report.details.facts.filter((fact) => !LEGACY_FIELDS.has(fact.key)).map((fact) => ({ ...fact, source: null })),
        note: `Decoded QR content; identity not verified. ${report.details.note ?? ""}`,
      }} />}
      {kind === "website" && <>
        <p>The website was not opened. Shortened destinations remain unresolved.</p>
        {[report, ...report.children].filter((child) => child.link).map((child, i) => <div className="facts sheet" key={i}>
          <p>Destination domain: <span>{child.link!.shown_host}</span></p>
          <FactRows facts={child.link!.facts} />
        </div>)}
      </>}
    </article>);
}
