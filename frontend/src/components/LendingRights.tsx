import type { Report } from "../types/report";
import Light from "./Light";

const RECOGNISED = "Recognised: listed in RBI's directory of lending apps deployed by regulated entities.";
const LOAN_SIGNALS = new Set(["apps.loan_profile", "apps.loan_answer", "apps.advance_fee_answer", "apps.rbi_unlisted", "apps.rbi_unlisted_lending", "apps.dex_contacts_network"]);
const RIGHTS = [
  "The loan must be paid into your own bank account, and repayments must go directly to the lender's bank account. Do not repay to a personal UPI ID or an agent.",
  "You should receive a Key Fact Statement that shows the annual percentage rate (APR) and all charges.",
  "During the cooling-off period (at least one day) you can exit the loan by repaying the principal and the proportionate APR. The lender may keep a reasonable one-time processing fee.",
  "Lending apps must not access your files and media, contact list or call logs. Camera, microphone or location may be used once, with your consent, for onboarding or KYC.",
  "The app must show the lender's grievance officer. If you get no reply within 30 days, or the reply does not resolve your complaint, you can complain on RBI's CMS portal (cms.rbi.org.in).",
];

export default function LendingRights({ report }: { report: Report }) {
  if (report.module !== "apps" || (report.input !== "app" && report.input !== "apk")) return null;
  const rbi = report.details?.facts.find((f) => f.key === "rbi" && f.status === "ok" && f.value === RECOGNISED);
  const lookup = report.input === "app" && !!rbi;
  const file = report.input === "apk" && report.details?.title === "App file" && !!rbi;
  if (!lookup && !file && !report.evidence.some((e) => LOAN_SIGNALS.has(e.id))) return null;
  const date = rbi?.source?.match(/^Source: RBI directory, updated (\d{4}-\d{2}-\d{2})$/)?.[1];
  return <section className="box lending-rights" aria-label="Lending app information">
    <Light />
    {lookup && <div className="lending-badge"><p>Listed in RBI's Digital Lending Apps directory{date ? ` (copy dated ${date})` : ""}.</p>
      <p>Lenders report these apps to RBI. RBI does not verify or endorse them.</p></div>}
    {file && <p className="lending-badge">The package name matches a listed app, but this file's origin is not verified. Install lending apps only from Google Play.</p>}
    <h2>Your rights under RBI's Digital Lending Directions, 2025</h2>
    <ul>{RIGHTS.map((right) => <li key={right}>{right}</li>)}</ul>
    <p>Source: Reserve Bank of India (Digital Lending) Directions, 2025.</p>
  </section>;
}
