import { expect, test } from "vitest";
import type { Report } from "../types/report";
import { reasonHint } from "./resultHints";
import fixtures from "./__fixtures__/reports.json";

const FIX = fixtures as unknown as { label: string; report: Report }[];

test("no reason hint shows a raw model score or its cut-offs", () => {
  let wording = 0;
  for (const { label, report } of FIX) for (const reason of report.reasons) {
    const target = report.evidence.find((e) => e.title === reason) ?? null;
    const hint = reasonHint(reason, target);
    expect(hint, label).not.toMatch(/score \d|from \d\.\d/);
    if (target?.id === "model.text") { wording++; expect(hint, label).toBe("Checked against known scam messages."); }
  }
  expect(wording).toBeGreaterThan(20);
});
