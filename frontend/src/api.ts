import type { EmailFields } from "./lib/emailFields";
import { LEVEL_VALUES, SCHEMA_VERSION, type Report } from "./types/report";
import { OCR_MESSAGES, validateImage } from "./lib/screenshot";

// Client for the local checker (src/shield/api/main.py). Relative path: in development Vite forwards /api to 127.0.0.1:8000.
// The pasted text goes into the request body and nowhere else: nothing here logs it.

export type Failure =
  | { kind: "unreachable" }                  // no answer from the API: network error, timeout, or the dev proxy's error page
  | { kind: "rejected"; detail: string }     // 422: the API refused the text and said why
  | { kind: "failed"; detail: string }       // the API answered with an error of its own (e.g. 500 "The analysis failed.")
  | { kind: "unavailable"; detail: string }  // 501: that kind of check does not exist yet (payments W3, apps W6); the API's own fixed line, never a verdict
  | { kind: "schema"; got: string };         // an answer this page cannot read (schema_version is not SCHEMA_VERSION)

export class CheckError extends Error {
  readonly failure: Failure;
  constructor(failure: Failure) {
    super(`check failed: ${failure.kind}`);   // never the text
    this.name = "CheckError";
    this.failure = failure;
  }
}

const TIMEOUT_MS = 30_000;   // an analysis takes milliseconds; this only keeps the checking screen from waiting forever

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null;

/** D23: live = also run the link background checks (the API sends only domain names to registries, DNS, certificate logs and, with a key,
 *  Safe Browsing); expand = short links from the offline report (the shortener is asked; the destination is never opened). */
export type LiveOptions = { live?: boolean; expand?: string[]; reviewLookup?: true };

/** What the tabs send to POST /api/check (src/shield/api/main.py CheckRequest; the API refuses any other field). Only the fields a kind uses are set. */
export type CheckKind = "auto" | "message" | "link" | "email" | "upi_id" | "payment_request" | "qr" | "payment_proof" | "app" | "apk";
export type DeliverySource = "play_store" | "message" | "whatsapp" | "telegram" | "external_link" | "website" | "unknown";
export type LoanAccess = "yes" | "no" | "not_sure";
export type AppContext = "invite" | "bill" | "kyc" | "parcel" | "reward" | "job" | "other" | "website" | "unknown";
export type CheckRequest = EmailFields & { kind: CheckKind; text?: string; subject?: string; body?: string;
  /** Optional App answers; omitted until answered. The visible L1b questions are added in F1. */
  loan_access?: LoanAccess; deposit_to_play?: LoanAccess; advance_fee?: LoanAccess;
  hash_lookup?: boolean;
  /** Payments only (W4): "Did you start this payment?" true = Yes, false = No; omitted = Not sure. The API refuses it on any other kind. */
  started?: boolean; delivery_source?: DeliverySource; context?: AppContext; file_name?: string };

export const APP_LOOKUP_ERROR = "Enter an app name, package name or Play Store link (at most 512 characters).";
export const APP_ANSWERS_ERROR = "Check the App fields and complete both questionnaire answers.";
export function appFailureText(f: Failure): string {
  if (f.kind === "rejected") return [APP_LOOKUP_ERROR, ...Object.values(APK_ERRORS)].includes(f.detail) ? f.detail : APP_ANSWERS_ERROR;
  if (f.kind === "unavailable") return "The App check is not available. Please return to App and try later.";
  if (f.kind === "schema") return "The App result could not be read. Please try again.";
  return "The App checker could not be reached or could not complete the check. Please try again.";
}

// Validate the App-only report before rendering backend strings. No submitted value is used in an error.
function appReport(v: Record<string, unknown>, kind: "app" | "apk"): boolean {
  const strings = (x: unknown): x is string[] => Array.isArray(x) && x.every((s) => typeof s === "string");
  const nullable = (x: unknown) => x === null || typeof x === "string";
  const d = v.details, m = v.meta;
  return v.module === "apps" && v.input === kind && v.score === null && v.risk_score === null && v.link === null && v.lowered === null
    && Array.isArray(v.children) && v.children.length === 0 && Array.isArray(v.pending) && v.pending.length === 0
    && strings(v.reasons) && v.reasons.length > 0 && strings(v.advice) && isObject(m) && typeof m.truncated === "boolean"
    && Array.isArray(v.evidence) && v.evidence.length > 0 && v.evidence.every((e) => isObject(e) && typeof e.id === "string" && e.module === "apps"
      && ["danger", "caution", "neutral", "reassuring", "unknown"].includes(String(e.effect))
      && typeof e.title === "string" && typeof e.detail === "string" && typeof e.tag === "string" && e.quote === null && e.span === null
      && nullable(e.source) && e.sent === null)
    && isObject(d) && d.kind === "app" && typeof d.title === "string" && typeof d.note === "string"
    && Array.isArray(d.facts) && d.facts.every((f) => isObject(f) && typeof f.key === "string" && typeof f.label === "string"
      && nullable(f.value) && nullable(f.why) && nullable(f.source)
      && (f.sent === null || (f.key === "hash_reputation" && f.source === "VirusTotal file-hash report"
        && f.sent === "Only the file SHA-256; never the file or answers."))
      && ["danger", "caution", "neutral", "reassuring", "unknown"].includes(String(f.effect))
      && ["ok", "failed", "skipped"].includes(String(f.status)));
}

// One POST and the one reading of the answer, for /api/analyse and /api/check alike: the same errors in the same words, and a Report only if it is schema SCHEMA_VERSION.
// Allow SHIELD_APK_SCAN_SECONDS plus upload and parsing time.
const APK_TIMEOUT_MS = 75_000;

async function post(path: string, body: object, unreadable: string, appKind?: "app" | "apk"): Promise<Report> {
  const signal = AbortSignal.timeout(path === "/api/check?kind=apk" ? APK_TIMEOUT_MS : TIMEOUT_MS);
  let res: Response;
  try {
    res = await fetch(path, {
      method: "POST",
      ...(body instanceof FormData ? {} : { headers: { "Content-Type": "application/json" } }),
      body: body instanceof FormData ? body : JSON.stringify(body),
      signal,
    });
  } catch {
    throw new CheckError({ kind: "unreachable" });
  }
  const answer: unknown = await res.json().catch(() => undefined);
  if (signal.aborted) throw new CheckError({ kind: "unreachable" });

  if (!res.ok) {
    if (appKind) {
      if (body instanceof FormData && [400, 413, 415, 422].includes(res.status))
        throw new CheckError({ kind: "rejected", detail: res.status === 413 ? APK_ERRORS.size : res.status === 415 ? APK_ERRORS.type : APK_ERRORS.rejected });
      if (res.status === 422) throw new CheckError({ kind: "rejected", detail: appKind === "app" ? APP_LOOKUP_ERROR : APP_ANSWERS_ERROR });
      if (res.status === 501 || res.status === 503) throw new CheckError({ kind: "unavailable", detail: "The App check is not available." });
      throw new CheckError({ kind: "unreachable" });
    }
    const detail = isObject(answer) && typeof answer.detail === "string" ? answer.detail : null;
    if (res.status === 422) throw new CheckError({ kind: "rejected", detail: detail ?? unreadable });
    if (res.status === 501 && detail !== null) throw new CheckError({ kind: "unavailable", detail });
    // No JSON detail: not the API speaking (the Vite proxy answers 500 with an empty body when the API is down).
    throw new CheckError(detail !== null ? { kind: "failed", detail } : { kind: "unreachable" });
  }

  const version = isObject(answer) ? answer.schema_version : undefined;
  if (!isObject(answer) || version !== SCHEMA_VERSION || !LEVEL_VALUES.includes(answer.level as Report["level"])
      || !Array.isArray(answer.evidence) || !Array.isArray(answer.reasons) || !Array.isArray(answer.children)) {
    throw new CheckError({ kind: "schema", got: version === undefined ? "none" : String(version) });
  }
  if (appKind && !appReport(answer, appKind)) throw new CheckError({ kind: "schema", got: "unreadable" });
  return answer as unknown as Report;
}

const liveBody = (opts: LiveOptions) => (opts.live ? { live: true, ...(opts.expand?.length ? { expand: opts.expand } : {}) } : {});

/** Use the backend's shortener classification and exact extracted URLs. */
export function liveOptions(report: Report): LiveOptions {
  const urls = report.children.flatMap(({ link }) =>
    link?.shortener && link.expandable ? [link.url] : []);
  return { live: true, expand: [...new Set(urls)].slice(0, 3) };
}

/** Every tab's call (W2): the request goes to /api/check. The first call is the offline analysis, which makes no network call; the page then asks again with
 *  live: true when links are pending or eligible for expansion (App.tsx). The API's optional sender field (D22) is dormant: the page never sends one. */
export function check(request: CheckRequest, opts: LiveOptions = {}): Promise<Report> {
  if (request.kind === "app" || request.kind === "apk") return post("/api/check", request, APP_ANSWERS_ERROR, request.kind);
  const reviewLookup = opts.live && opts.reviewLookup && (request.kind === "auto" || request.kind === "link");
  return post("/api/check", { ...request, ...liveBody(opts), ...(reviewLookup ? { review_lookup: true } : {}) }, "The checker couldn't read this input.");
}

/** The first call's body is only the text: the offline analysis, which makes no network call. Kept for the older /api/analyse route (the page itself uses check()). */
export function analyse(text: string, opts: LiveOptions = {}): Promise<Report> {
  return post("/api/analyse", { text, ...liveBody(opts) }, "The checker couldn't read this message.");
}

// Screenshot input (D19). The image goes into the request body of POST /api/ocr (local Tesseract, in memory) and nowhere else; the
// answer is only the text, which the page puts in the box for the user to check before it is ever sent to /api/analyse.
export type OcrResult = { text: string; lines: string[]; dropped: number; upi_ids?: string[] };

export class OcrError extends Error {   // .message is what the page shows, in plain words; never anything read from the image
  constructor(message: string) {
    super(message);
    this.name = "OcrError";
  }
}

const OCR_TIMEOUT_MS = 45_000;   // Tesseract takes about a second and the API stops it at 20 s; this only keeps the page from waiting forever

export async function ocr(image: Blob, signal?: AbortSignal, extract?: "upi"): Promise<OcrResult> {
  const problem = validateImage(image);   // checked here too, so a file that is too big or the wrong type is never uploaded
  if (problem) throw new OcrError(problem);
  const timeout = AbortSignal.timeout(OCR_TIMEOUT_MS);
  const form = new FormData();
  form.append("image", image, "screenshot");   // a fixed part name: the file's own name is not sent
  let res: Response;
  try {
    res = await fetch(extract === "upi" ? "/api/ocr?extract=upi" : "/api/ocr", { method: "POST", body: form, signal: signal ? AbortSignal.any([signal, timeout]) : timeout });
  } catch (e) {
    if (signal?.aborted) throw e;   // the page cancelled it (screenshot removed or replaced): not a failure to show
    throw new OcrError(OCR_MESSAGES.unreachable);
  }
  const body: unknown = await res.json().catch(() => undefined);
  if (signal?.aborted) throw signal.reason;
  if (timeout.aborted) throw new OcrError(OCR_MESSAGES.unreachable);

  if (!res.ok) {
    const detail = isObject(body) && typeof body.detail === "string" ? body.detail : null;
    switch (res.status) {
      case 413: throw new OcrError(OCR_MESSAGES.size);
      case 415: throw new OcrError(OCR_MESSAGES.type);
      case 422: throw new OcrError(detail ?? OCR_MESSAGES.unreadable);
      case 503: throw new OcrError(OCR_MESSAGES.unavailable);
    }
    // No JSON detail: not the API speaking (the Vite proxy answers 500 with an empty body when the API is down), as in analyse().
    throw new OcrError(detail !== null ? OCR_MESSAGES.failed : OCR_MESSAGES.unreachable);
  }
  if (!isObject(body) || typeof body.text !== "string" || !Array.isArray(body.lines) || typeof body.dropped !== "number") {
    throw new OcrError(OCR_MESSAGES.failed);
  }
  const result = { text: body.text, lines: body.lines as string[], dropped: body.dropped };
  if (extract === "upi") {
    if (!Array.isArray(body.upi_ids) || body.upi_ids.some((id) => typeof id !== "string" || !id.trim()))
      throw new OcrError(OCR_MESSAGES.failed);
    return { ...result, upi_ids: body.upi_ids as string[] };
  }
  return result;
}

// APK bytes are sent only through the existing local API client. The browser never reads or executes them.
export const APK_MAX_BYTES = 100 * 1024 * 1024;
export const APK_ERRORS = {
  size: "The file exceeds 100 MiB. Choose an APK file of 100 MiB or less.",
  type: "The upload format was rejected. Choose another file.",
  empty: "The file is empty and cannot be read. Choose another APK file.",
  multiple: "Choose one APK file at a time.",
  rejected: "The upload was rejected. Check the APK file and questionnaire answers, then try again.",
};
export function validateApk(file: Pick<File, "name" | "size">): string | null {
  if (file.size > APK_MAX_BYTES) return APK_ERRORS.size;
  if (file.size === 0) return APK_ERRORS.empty;
  return null;
}

const APP_EXTENSIONS = new Set(["apk", "xapk", "apks"]);
const DISGUISE_EXTENSIONS = new Set([
  "pdf", "jpg", "jpeg", "png", "webp", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "mp3", "mp4",
]);

function apkNameMetadata(name: string) {
  const lastDot = name.lastIndexOf(".");
  const extension = lastDot < 0 ? "" : name.slice(lastDot + 1).toLowerCase();
  const appExtension = APP_EXTENSIONS.has(extension);
  const knownExtension = appExtension || extension === "zip" || DISGUISE_EXTENSIONS.has(extension);
  const previousDot = lastDot > 0 ? name.lastIndexOf(".", lastDot - 1) : -1;
  return {
    declared_type: knownExtension ? extension : extension ? "other" : "none",
    double_extension: appExtension && previousDot >= 0
      && DISGUISE_EXTENSIONS.has(name.slice(previousDot + 1, lastDot).toLowerCase()),
  };
}

export function uploadApk(file: File, answers: CheckRequest): Promise<Report> {
  const problem = validateApk(file);
  if (problem) return Promise.reject(new CheckError({ kind: "rejected", detail: problem }));
  const form = new FormData();
  form.append("apk", file.slice(0, file.size, "application/octet-stream"), "upload.apk");
  const metadata = { ...apkNameMetadata(file.name),
    ...(answers.delivery_source ? { delivery_source: answers.delivery_source } : {}),
    ...(answers.context ? { context: answers.context } : {}),
    ...(answers.loan_access ? { loan_access: answers.loan_access } : {}),
    ...(answers.deposit_to_play ? { deposit_to_play: answers.deposit_to_play } : {}),
    ...(answers.advance_fee ? { advance_fee: answers.advance_fee } : {}),
    ...(answers.hash_lookup ? { hash_lookup: true } : {}) };
  form.append("metadata", JSON.stringify(metadata));
  return post("/api/check?kind=apk", form, APK_ERRORS.rejected, "apk");
}


export type QrResponse = { schema_version: string; codes: { kind: "upi" | "website" | "unsupported"; report: Report }[]; coverage: "complete" | "partial"; message: string };
export async function decodeQr(image: File, signal: AbortSignal): Promise<QrResponse> {
  const problem = validateImage(image);
  if (problem) throw new Error(problem);
  const form = new FormData(); form.append("image", image, "qr-image");
  let response: Response;
  try {
    response = await fetch("/api/qr", { method: "POST", body: form,
      signal: AbortSignal.any([signal, AbortSignal.timeout(30_000)]) });
  } catch { throw new Error("The QR checker could not be reached. Please try again."); }
  const value: unknown = await response.json().catch(() => null);
  if (!response.ok) throw new Error(isObject(value) && typeof value.detail === "string" ? value.detail : "The QR check failed.");
  if (!isObject(value) || value.schema_version !== SCHEMA_VERSION || !Array.isArray(value.codes) || value.codes.length > 8
    || !["complete", "partial"].includes(String(value.coverage)) || typeof value.message !== "string"
    || !value.codes.every((code) => isObject(code) && ["upi", "website", "unsupported"].includes(String(code.kind))
      && isObject(code.report) && code.report.schema_version === SCHEMA_VERSION && LEVEL_VALUES.includes(code.report.level as Report["level"])
      && Array.isArray(code.report.reasons) && code.report.reasons.every((r) => typeof r === "string") && Array.isArray(code.report.children)))
    throw new Error("The QR result could not be read. Please try again.");
  return value as unknown as QrResponse;
}
