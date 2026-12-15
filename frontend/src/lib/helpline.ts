import type { Level } from "../types/report";

// The helpline row (shown on Suspicious and Likely scam only, always visible inside What to do now): the two official actions a user may need.
// Pure data and functions; the component (components/Helpline.tsx) only shows them. Nothing here sends, stores or fetches anything.
// Dropped by the user, do not re-add: "Ask someone first" (a note to send on WhatsApp / SMS, 2026-10-23), the "Get help" toggle, and the
// "Copy & report on Chakshu" flow with its PII-mask port and link defanging (2026-10-23).

export type HelpLevel = Extract<Level, "suspicious" | "likely_scam">;

/** Only a warning verdict gets the helpline row (Suspicious, Likely scam), not No warning signs, Promotional or Can't judge. */
export const canGetHelp = (level: Level): level is HelpLevel => level === "suspicious" || level === "likely_scam";

export const CALL_URL = "tel:1930";
export const CYBERCRIME_URL = "https://cybercrime.gov.in";

export const HELP_COPY = {
  label: "Cyber crime helpline",
  call: "Call 1930",
  portal: "File a complaint on cybercrime.gov.in",
  hint: "If money was lost, call within one hour so the bank can hold the funds.",
};
