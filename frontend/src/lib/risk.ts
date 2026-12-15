import type { Report } from "../types/report";

// The risk meter's fixed copy and geometry (D24). The number itself comes from Report.risk_score; the band edges below are the backend's
// (src/shield/core/risk.py BANDS: No warning signs 0-29, Suspicious 30-69, Likely scam 70-100) and are only drawn here.
export const EDGES = [30, 70] as const;   // where Suspicious and Likely scam begin
export const METER_NOTE = "Higher means more warning signs; not a percentage.";

/** The value displayed on the result, or null when both score and scan are hidden. */
export function resultRiskScore({ input, level, risk_score }: Report): number | null {
  return ["message", "email", "link"].includes(input ?? "") && ["likely_scam", "suspicious", "no_warning_signs"].includes(level)
    ? risk_score : null;
}

export function bandOf(score: number): { name: string } {
  return { name: score < EDGES[0] ? "no warning signs" : score < EDGES[1] ? "suspicious" : "likely scam" };
}
