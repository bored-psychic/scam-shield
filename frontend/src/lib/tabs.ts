// The four tabs of the home screen (D29.15; docs/design/tabs-home.html, docs/plans/multi_input.md section 6): their names, headlines, what each
// sends to the checker today, and the samples. Pure: no DOM, unit-tested (src/lib/tabs.test.ts). The Report contract is not touched: until W1 / W7
// everything that can be checked goes to today's /api/analyse as one text.

import type { AppContext, CheckRequest, DeliverySource, LoanAccess } from "../api";
import { validateApk } from "../api";
import type { InputKind } from "../types/report";
import { emailMetadata } from "./emailFields";
import sampleAudit from "./__fixtures__/samples_by_level.json";

export type TabKey = "message" | "link" | "payment" | "app";
export const TABS: readonly TabKey[] = ["message", "link", "payment", "app"];
export const TAB_NAME: Record<TabKey, string> = { message: "SMS / Email", link: "Link", payment: "Payment / UPI", app: "App / APK" };
export const INPUT_TEXT_LIMIT = 20000;   // API text limit and Message / Email box maximum
export const PAYMENT_TEXT_LIMIT = 5000; // payment engine's limit in Unicode code points

// The exact copy of tabs-home.html. The accent word is the only part in italics and red; the question mark follows it.
export const HERO: Record<TabKey, { lead: string; accent: string; sub: string }> = {
  message: { lead: "Is this message a", accent: "scam", sub: "Paste it or add a screenshot." },
  link: { lead: "Is this link", accent: "safe", sub: "Checked without opening it." },
  payment: { lead: "Is this payment", accent: "genuine", sub: "Check a UPI ID or a screenshot." },
  app: { lead: "Is this app", accent: "real", sub: "Check it before you install." },
};

export type MessageKind = "sms" | "email";
export type AddMode = "type" | "shot";
export type LinkSource = "typed" | "screenshot" | "sample";
export type PaymentMode = "type" | "qr";
export type AppMode = "name" | "questionnaire" | "upload";
export type Started = "yes" | "no" | "unsure";

// Everything typed on the home screen, one set per tab, kept while the user moves between tabs and to the result and back. Only the theme is ever stored (ARCHITECTURE 5.4).
// The email is one box (D37): `email` is the whole pasted text; parseEmail() reads its subject line, if any, at check time.
export type Inputs = {
  kind: MessageKind; messageMode: AddMode; sms: string;
  email: string; from: string; displayName: string; replyTo: string; attachments: string; headers: string;
  linkMode: AddMode; link: string; linkSource: LinkSource | null;
  payMode: PaymentMode; upi: string; started: Started | null;
  appMode: AppMode; appName: string; deliverySource: DeliverySource | ""; context: AppContext | ""; fileName: string; apkFile: File | null; loanAccess: LoanAccess | "";
  depositToPlay: LoanAccess | ""; advanceFee: LoanAccess | "";
  hashLookup: boolean;
};
export const NO_INPUTS: Inputs = {
  kind: "sms", messageMode: "type", sms: "",
  email: "", from: "", displayName: "", replyTo: "", attachments: "", headers: "",
  linkMode: "type", link: "", linkSource: null,
  payMode: "type", upi: "", started: null,
  appMode: "name", appName: "", deliverySource: "", context: "", fileName: "", apkFile: null, loanAccess: "",
  depositToPlay: "", advanceFee: "",
  hashLookup: false,
};

/** What the page calls what is being checked: the tab's own noun while it waits for the answer (the Checking steps), the Report's input once it has one. */
export const nounOf = (tab: TabKey, i: Pick<Inputs, "kind">): Noun =>
  (tab === "link" ? "link" : tab === "payment" ? "payment" : tab === "app" ? "app" : i.kind === "email" ? "email" : "message");
export type Noun = "message" | "email" | "link" | "payment" | "app";

/** The noun for a Report's input (plan 6.4): what was actually checked, which is not always what the tab was for. `fallback` when the Report has no input. */
export function nounOfInput(input: InputKind | null, fallback: Noun): Noun {
  switch (input) {
    case "message": return fallback === "email" ? "email" : "message";   // an email sent without a subject (its text came from a screenshot) is checked as a message but is still an email to the user
    case "email": return "email";
    case "link": return "link";
    case "upi_id": case "payment_request": case "qr": case "payment_proof": return "payment";
    case "app": case "apk": return "app";
    default: return fallback;
  }
}

/** The exact subject and body text indexed by report evidence. Metadata travels separately. */
export const emailText = (subject: string, body: string) => (subject.trim() ? `${subject.trim()}\n\n${body}` : body);

const SUBJECT_LINE = /^subject\s*:/i;
/** The one email box (D37). If its first non-empty line starts with "Subject:" (any case, spaces allowed before the colon), that line without
 *  the prefix is the subject and the rest, without its leading blank lines, is the body. Otherwise the subject is empty and the whole text is
 *  the body, which is checked as a message (the existing no-subject path). */
export function parseEmail(text: string): { subject: string; body: string } {
  const lines = text.split("\n");
  const first = lines.findIndex((line) => line.trim() !== "");
  if (first < 0 || !SUBJECT_LINE.test(lines[first].trimStart())) return { subject: "", body: text };
  return { subject: lines[first].trimStart().replace(SUBJECT_LINE, "").trim(),
    body: lines.slice(first + 1).join("\n").replace(/^(?:[ \t\r]*\n)+/, "") };
}
/** What a sample puts in the email box: a subject line and a blank line before the body, or the body alone when there is no subject. */
export const emailBox = (subject: string, body: string) => (subject.trim() ? `Subject: ${subject}\n\n${body}` : body);

/** The text indexed by evidence spans: SMS, email, link or payment. App results have no text panel. */
export function textToCheck(tab: TabKey, i: Inputs): string {
  if (tab === "message") {
    if (i.kind !== "email") return i.sms;
    const { subject, body } = parseEmail(i.email);
    return emailText(subject, body);
  }
  if (tab === "link") return i.link.trim();
  if (tab === "payment") return i.payMode === "type" ? i.upi.trim() : "";
  return "";   // App results are answer/list checks, never messages with evidence underlines.
}

/** Cosmetic visibility only. The engine decides whether the text is a payment request. */
export function showStarted(text: string): boolean {
  const t = text.trim();
  return !!t && !/^upi:\/\//i.test(t) && !(/^\S+$/.test(t) && /[@＠﹫]/.test(t));
}

// What /api/check gets from a tab (D29.15, plan 6.2). null = nothing to send yet (the Check button is disabled). Only fields the API's CheckRequest has.
//  SMS / Email: kind "message" (the API itself routes a bare link); an email with a subject line is kind "email" with the subject and the body; an email with no
//   subject line (typed that way, or read from a screenshot) goes as a message, as before, and its optional details are not sent. Link: kind "auto", so a pasted message is checked as one and the page says so (plan 6.3).
//  Payment sends a single token as upi_id or other text as payment_request. Screenshot input fills the ID field before the user checks.
//  App: local lookup, answer-only questionnaire, or file upload with optional answers.
export function requestOf(tab: TabKey, i: Inputs): CheckRequest | null {
  if (tab === "message") {
    if (i.kind === "email") {
      const { subject, body } = parseEmail(i.email);
      if (!body.trim()) return null;
      if (!subject) return { kind: "message", text: body };
      const metadata = emailMetadata(i);
      return metadata.error ? null : { kind: "email", subject, body, ...metadata.fields };
    }
    return i.sms.trim() ? { kind: "message", text: i.sms } : null;
  }
  if (tab === "link") return i.link.trim() ? { kind: "auto", text: i.link.trim() } : null;
  if (tab === "payment") {
    if (i.payMode !== "type") return null;
    const text = i.upi.trim();
    if (!text) return null;
    return { kind: /^\S+$/.test(text) ? "upi_id" : "payment_request", text, ...(showStarted(text) ? (i.started === "yes" ? { started: true } : i.started === "no" ? { started: false } : {}) : {}) };   // Not sure / unanswered: the field is left out
  }
  if (i.appMode === "name") return i.appName.trim() && Array.from(i.appName).length <= 512 ? { kind: "app", text: i.appName.trim() } : null;
  const loan = { ...(i.loanAccess ? { loan_access: i.loanAccess } : {}),
    ...(i.depositToPlay ? { deposit_to_play: i.depositToPlay } : {}),
    ...(i.advanceFee ? { advance_fee: i.advanceFee } : {}) };
  if (i.appMode === "upload") {
    if (!i.apkFile || validateApk(i.apkFile) || (!!i.deliverySource !== !!i.context)) return null;
    return { kind: "apk", ...(i.deliverySource && i.context ? { delivery_source: i.deliverySource, context: i.context } : {}), ...loan,
      ...(i.hashLookup ? { hash_lookup: true } : {}) };
  }
  if (i.appMode !== "questionnaire" || !i.deliverySource || !i.context || Array.from(i.fileName).length > 255) return null;
  const file = i.fileName.trim();
  return { kind: "apk", delivery_source: i.deliverySource, context: i.context, ...(file ? { file_name: file } : {}), ...loan };
}

/** The same inputs with what was just checked cleared, for "Check something else". The modes stay as they were. */
export function clearChecked(tab: TabKey, i: Inputs): Inputs {
  if (tab === "message" && i.kind === "email") return { ...i, email: "", from: "", displayName: "", replyTo: "", attachments: "", headers: "" };
  if (tab === "message") return { ...i, sms: "" };
  if (tab === "link") return { ...i, link: "", linkSource: null };
  if (tab === "app") return { ...i, apkFile: null, hashLookup: false };
  return i;
}

// The first link in a text read from a screenshot (the paste box's own cosmetic pattern; the checker decides what a link is). The Link tab holds one link, so only the first is kept.
const LINK = /\b(?:https?:\/\/|www\.)\S+|\b[a-z0-9-]+(?:\.[a-z0-9-]+)*\.(?:com|in|xyz|top|info|net|org|co|online|site|link)(?:\/\S*)?/i;
export const firstLink = (text: string): string | null => text.match(LINK)?.[0] ?? null;

// Plan section 2.4: the payment card line, shown under the Payment tab's control.
export const PAYMENT_CARD = "Before you pay, check the registered name your payment app shows. Receiving money never needs your UPI PIN, a QR scan or an approved request.";
// Kept for existing callers; both Payment and App now have independent checks.
export const NOT_BUILT: Partial<Record<TabKey, string>> = {};

// Plan section 4.1: "How did you get this file?"
export const HOW_CHAT: [value: string, label: string][] = [
  ["invite", "An invitation"], ["bill", "A bill or challan"], ["kyc", "A KYC or bank update"], ["parcel", "A parcel or courier"],
  ["reward", "A reward, cashback or refund"], ["job", "A job or task"], ["other", "Something else"],
];
export const HOW_OTHER: [value: string, label: string][] = [["website", "A website service"], ["unknown", "I do not know"]];

// A sample fills its tab. The Shortened address sample uses the owner’s address from the fixture. The UPI screenshot sample uses the payment box's OCR flow;
// a QR sample selects its own image (`fixture`) in the QR checker. Message samples belong to one kind: the SMS row and the Email row show only their own (D37).
export type Sample = { id: string; label: string; tab: TabKey; kind?: MessageKind; set: Partial<Inputs>; screenshot?: "upi" | "qr"; fixture?: string };
/** One chip of the audited sample set (docs/demo/samples_by_level_v3.json, copied to __fixtures__/samples_by_level.json). */
export type AuditChip = { id: string; tab: string; label: string; message_kind?: string; request: CheckRequest; screenshot_fixture: string | null };

export function sampleOf({ id, tab, label, message_kind, request, screenshot_fixture }: AuditChip): Sample {
  switch (request.kind) {
    case "message":
      if (message_kind === "email") return { id, label, tab: "message", kind: "email", set: { kind: "email", messageMode: "type",
        email: request.text ?? "", from: "", displayName: "", replyTo: "", attachments: "", headers: "" } };
      return { id, label, tab: "message", kind: "sms", set: { kind: "sms", messageMode: "type", sms: request.text ?? "" } };
    case "email":
      return { id, label, tab: "message", kind: "email", set: { kind: "email", messageMode: "type",
        email: emailBox(request.subject ?? "", request.body ?? ""), from: request.from_address ?? "", displayName: request.display_name ?? "",
        replyTo: request.reply_to ?? "", attachments: request.attachment_names?.join(", ") ?? "", headers: request.headers ?? "" } };
    case "auto":
      return { id, label, tab: "link", set: { linkMode: "type", link: request.text ?? "", linkSource: "sample" } };
    case "upi_id":
    case "payment_request":
      if (screenshot_fixture) return { id, label, tab: "payment", set: { payMode: "type" }, screenshot: "upi" };
      return { id, label, tab: "payment", set: { payMode: "type", upi: request.text ?? "",
        started: request.started === undefined ? null : request.started ? "yes" : "no" } };
    case "qr":
      if (!screenshot_fixture) break;
      return { id, label, tab: "payment", set: { payMode: "qr" }, screenshot: "qr", fixture: screenshot_fixture };
    case "app":
      return { id, label, tab: "app", set: { appMode: "name", appName: request.text ?? "" } };
    case "apk":
      return { id, label, tab: "app", set: { appMode: "questionnaire",
        fileName: request.file_name ?? "", deliverySource: request.delivery_source ?? "", context: request.context ?? "",
        loanAccess: "", depositToPlay: "", advanceFee: "" } };
  }
  throw new Error(`Unsupported sample request for ${tab}/${id}`);
}
export const SAMPLES: readonly Sample[] = (sampleAudit.chips as unknown as readonly AuditChip[]).map(sampleOf);

/** The picked mode inside the Payment and App tabs; the message kind is the SMS / Email equivalent. */
export type SampleMode = { kind: MessageKind; payMode?: PaymentMode; appMode?: AppMode };

/** The chips one tab shows, in the audited order: SMS / Email only the selected kind; Payment "type" the non-QR chips, "qr" only the QR chips (screenshot === "qr");
 *  App "name" the lookup chips (set.appMode === "name"), any file mode none. */
export const samplesFor = (tab: TabKey, kindOrMode: MessageKind | SampleMode, samples: readonly Sample[] = SAMPLES) => {
  const m: SampleMode = typeof kindOrMode === "string" ? { kind: kindOrMode } : kindOrMode;
  return samples.filter((s) => {
    if (s.tab !== tab) return false;
    if (tab === "message") return s.kind === m.kind;
    if (tab === "payment" && m.payMode) return (s.screenshot === "qr") === (m.payMode === "qr");
    if (tab === "app" && m.appMode) return m.appMode === "name" && s.set.appMode === "name";
    return true;
  });
};
