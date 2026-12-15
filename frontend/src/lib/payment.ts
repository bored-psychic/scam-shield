import type { Report } from "../types/report";

// The Payment result tile for a UPI ID: a short preview built only from the ID string as typed and from what the Report already carries
// (its "handle" fact). Parsing the string is allowed; nothing is looked up and nothing is made up here.

export interface PaymentRow { key: "name" | "handle" | "owner"; label: string; value: string }

export const OWNER_TEXT = "Only your payment app can show this";

/** The ID's two halves when it is one non-empty name, one "@", and one non-empty handle with no spaces; otherwise null. */
export function splitUpiId(text: string): { name: string; handle: string } | null {
  const id = text.trim();
  if (!id || /\s/.test(id)) return null;
  const parts = id.split("@");
  return parts.length === 2 && parts[0] && parts[1] ? { name: parts[0], handle: parts[1] } : null;
}

/** The provider the Report already names for the handle ("PhonePe"), or null when it names none (unknown handle, skipped fact). */
function provider(report: Report): string | null {
  const f = report.details?.facts.find((x) => x.key === "handle");
  return f && f.status === "ok" && f.value && f.value !== "Unknown" ? f.value : null;
}

/** Up to three rows for the UPI ID tile, in this order: Name part, Handle, Account owner. [] for every other input. */
export function paymentPreviewRows(report: Report, text: string): PaymentRow[] {
  if (report.input !== "upi_id" || !text.trim()) return [];   // no ID string was sent: nothing to read, so no preview
  const owner: PaymentRow = { key: "owner", label: "Account owner", value: OWNER_TEXT };
  const id = splitUpiId(text);
  if (!id) return [owner];
  const p = provider(report);
  return [{ key: "name", label: "Name part", value: id.name },
          { key: "handle", label: "Handle", value: `@${id.handle}${p ? ` · ${p}` : ""}` }, owner];
}

/** Whether the tile's dialog holds anything the preview does not show: any fact besides the ID itself and the handle. */
export function paymentHasMore(report: Report): boolean {
  return report.input === "upi_id" && (report.details?.facts.some((f) => f.key !== "upi_id" && f.key !== "handle") ?? false);
}
