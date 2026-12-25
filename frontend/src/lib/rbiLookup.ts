import type { Evidence, Report } from "../types/report";

// App-name lookup: the only list the user is told about is RBI's directory of digital lending apps. The API still answers with its own
// reason string and a "Catalog lookup" fact (the local catalogue is empty); this module decides what is shown instead. Display only.
export const API_MISS = "Not in our list yet";   // the API reason; Result.tsx keys the questionnaire / upload buttons off it
const RECOGNISED = "Recognised: listed in RBI's directory of lending apps deployed by regulated entities.";
const MISSING = "Not found in the supplied RBI copy.";   // prefix of advice.RBI_MISSING
const UNCHECKED = "RBI list not checked";
export const LENDING_MISS = "apps.rbi_unlisted_lending";   // D38: a loan-app name or package found nowhere in RBI's directory (Likely scam)

export type RbiState = "listed_name" | "listed_package" | "not_listed" | "not_listed_lending" | "unchecked";

export function rbiLookupState(report: Report): RbiState | null {
  if (report.module !== "apps" || report.input !== "app") return null;
  const value = report.details?.facts.find((f) => f.key === "rbi")?.value;
  if (typeof value !== "string") return null;
  if (value.startsWith(RECOGNISED)) return report.level === "cant_judge" ? "listed_name" : "listed_package";
  if (value.startsWith(MISSING)) return report.evidence.some((e) => e.id === LENDING_MISS) ? "not_listed_lending" : "not_listed";
  if (value.startsWith(UNCHECKED)) return "unchecked";
  return null;
}

/** Headline (and quiet line) for the Can't judge lookup and for the D38 and D50 Likely scam lookups; null = keep the existing copy. */
export const RBI_HEADLINES: Record<"listed_name" | "not_listed" | "not_listed_lending" | "unchecked", { headline: string; sub: string | null }> = {
  listed_name: { headline: "RBI's directory lists this name. A name alone cannot confirm the app.", sub: null },
  not_listed: {
    headline: "This name was not found in RBI's directory of lending apps.",
    sub: "RBI's directory lists digital lending apps only. If this app offers loans, its absence from the directory is a major warning sign.",
  },
  not_listed_lending: {
    headline: "This loan app was not found in RBI's directory of digital lending apps.",
    sub: "Do not install it, borrow through it or share documents with it.",
  },
  unchecked: { headline: "RBI's directory could not be checked for this app.", sub: null },
};

// D50: a package on the takedown list. No questionnaire was answered and no file was read, so the headline names the list instead.
export const TAKEDOWN_HEADLINE = {
  headline: "This app is named in a takedown direction.",
  sub: "Do not install it, borrow through it or share documents with it.",
};

export function rbiHeadline(report: Report) {
  const s = rbiLookupState(report);
  // With an RBI miss as well, the first reason is the RBI one, so its headline stays.
  if (s && s !== "not_listed_lending" && report.level === "likely_scam" && report.evidence.some((e) => e.id === "apps.takedown_package")) return TAKEDOWN_HEADLINE;
  if (s === "not_listed_lending") return report.level === "likely_scam" ? RBI_HEADLINES[s] : null;
  return report.level === "cant_judge" && s && s !== "listed_package" ? RBI_HEADLINES[s] : null;
}

const CARD: Record<RbiState, string> = {
  listed_name: "Listed in RBI's directory (name match only)",
  listed_package: "Listed in RBI's directory (name match only)",
  not_listed: "Not found in RBI's directory",
  not_listed_lending: "Not found in RBI's directory",
  unchecked: "RBI's directory not checked",
};

/** The lookup's reasons as displayed: only the API's catalogue-miss reason is replaced by the RBI status. */
export function rbiReasons(report: Report, reasons: string[]): string[] {
  const s = rbiLookupState(report);
  return !s || s === "listed_package" ? reasons : reasons.map((r) => r === API_MISS ? CARD[s] : r);
}

/** The details note names the directory, not the empty local catalogue. */
export function rbiNote(note: string | null): string | null {
  return note && note.replace("the local app list and any readable supplied RBI copy", "RBI's directory of lending apps");
}

/** The evidence shown in "What we checked": the catalogue miss reads as the RBI status. Only the lookup's own miss is retitled. */
export function rbiEvidence(report: Report, evidence: Evidence[]): Evidence[] {
  const s = rbiLookupState(report);
  if (!s || s === "listed_package") return evidence;
  // D38: the RBI finding is already listed; the empty-catalogue miss would only repeat it.
  if (s === "not_listed_lending") return evidence.filter((e) => e.id !== "apps.catalog_miss");
  return evidence.map((e) => e.id === "apps.catalog_miss" ? { ...e, title: CARD[s], tag: "RBI directory" } : e);
}

// The lookup's details table: the empty catalogue row is hidden and the RBI row is named for what it is.
const HIDDEN_FACTS = new Set(["catalog"]);
export function rbiDetailsFacts<T extends { key: string; label: string }>(facts: T[]): T[] {
  return facts.filter((f) => !HIDDEN_FACTS.has(f.key)).map((f) => f.key === "rbi" ? { ...f, label: "RBI directory" } : f);
}
