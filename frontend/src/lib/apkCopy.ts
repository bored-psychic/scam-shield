import type { Fact, Report } from "../types/report";

// Lv1c copy (docs/plans/apk_lv1c_copy.md, owner-approved 2026-11-23), by id. The fact values come from the API; only the block headings,
// introductions and the no-code headline live here. tests/test_apk_lv1c.py checks these strings against the copy sheet's backend constants.
export const CAT_H = "What this file shows";
export const CAT_I = "The threat categories that this file's warning signs point to. A category is a warning sign, not proof of how the app behaves.";
export const COV_H = "What the check read";
export const COV_I = "How much of each part of the file was read. The app was not installed or run.";
export const V_NOCODE = "This file contains no app code. Only its declared details could be assessed.";
// Layout D (owner decision 1, 2026-11-23): the tab names and the "+N more" cue that opens the Permissions tab.
export const TAB_SHOWS = "What it shows";
export const TAB_READ = "What was read";
export const tabPermissions = (n: number) => `Permissions (${n})`;
export const TAB_ABOUT = "About this check";
export const permMore = (n: number) => `+${n} more`;
export const PERM_PREVIEW = 3;   // K in section 5: permission lines on the App file block before the "+N more" cue

const LV1C = /^(category|coverage)_[a-z_]+$/;
export const isLv1cFact = (f: Fact) => LV1C.test(f.key);

/** The facts of an App file Report split for layout D. Every fact lands in exactly one group. */
export function apkFacts(report: Report) {
  const facts = report.details?.facts ?? [];
  const permissions = facts.find((f) => f.key === "permissions") ?? null;
  const lines = permissions?.value && permissions.value !== "None declared" ? permissions.value.split("\n") : [];
  return {
    categories: facts.filter((f) => f.key.startsWith("category_")),
    coverage: facts.filter((f) => f.key.startsWith("coverage_")),
    technical: facts.filter((f) => !isLv1cFact(f)),
    permissions, lines,
  };
}

/** The Lv3e-2 no-code record (effect neutral), as opposed to protected code (effect unknown); both use the id apps.code_visibility. */
export const hasNoCode = (report: Report) => report.evidence.some((e) => e.id === "apps.code_visibility" && e.effect === "neutral");
export const hasProtectedCode = (report: Report) => report.evidence.some((e) => e.id === "apps.code_visibility" && e.effect !== "neutral");

/** ARIA tablist keys (APG, automatic activation): the index of the tab to select and focus, or null for any other key. Arrows wrap. */
export function tabAfterKey(count: number, index: number, key: string): number | null {
  const next = ({ ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: count - 1 } as Record<string, number>)[key];
  return next === undefined || count < 1 ? null : (next + count) % count;
}
