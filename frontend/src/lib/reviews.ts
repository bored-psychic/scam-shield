import { useLayoutEffect, type Dispatch, type RefObject, type SetStateAction } from "react";
import { liveOptions, type LiveOptions } from "../api";
import type { Evidence, Level, Report, ReviewStatus, WebReviews } from "../types/report";
import { EDGES } from "./risk";
import type { Inputs, TabKey } from "./tabs";

const INTERVAL_MS = 3_000;
export const REVIEW_WINDOW_MS = 45_000;

function standaloneChild(report: Report | null) {
  return report?.input === "link" && report.children.length === 1 ? report.children[0] : undefined;
}

export function automaticLiveOptions(tab: TabKey, { link, linkSource }: Inputs, offline: Report): LiveOptions {
  const options = liveOptions(offline);
  if (tab === "link" && linkSource === "typed" && /^\S+$/.test(link.trim()) && standaloneChild(offline)?.link) {
    options.reviewLookup = true;
  }
  return options;
}

export function pendingReviewTicket(report: Report | null): string | undefined {
  const review = standaloneChild(report)?.link?.web_reviews;
  const ticket = review?.state === "pending" ? review.ticket : undefined;
  return typeof ticket === "string" && ticket.trim() ? ticket : undefined;
}

export function ensureReviewTicket(report: Report): Report {
  const child = standaloneChild(report);
  const link = child?.link;
  if (!child || !link || link.web_reviews?.state !== "pending" || pendingReviewTicket(report)) return report;
  return { ...report, children: [{ ...child, link: { ...link, web_reviews: FAILED_REVIEW } }] };
}

type StatusAnswer = ReviewStatus & { advice?: string[] };
type OnStatus = (status: StatusAnswer | null, disclosure: string | null) => void;

const FAILED_REVIEW: ReviewStatus = {
  state: "error", checked_at: null, signals: [], reasons: [], floor: false, trustpilot: null,
  counts: { strong_titles: 0, question_titles: 0, discussion_publishers: 0 },
};

const STATES = ["pending", "ready", "limited", "error", "disabled", "ineligible"];
const nonNegativeInt = (value: unknown) => Number.isSafeInteger(value) && Number(value) >= 0;
const strings = (value: unknown): value is string[] => Array.isArray(value) && value.every(line => typeof line === "string");

function readStatus(value: unknown): StatusAnswer | null {
  if (!value || typeof value !== "object") return null;
  const { state, checked_at, signals, counts, trustpilot, reasons, floor, advice } = value as StatusAnswer;
  if (!STATES.includes(state) || !strings(signals) || !strings(reasons) || signals.length !== reasons.length || typeof floor !== "boolean" ||
      (checked_at !== null && typeof checked_at !== "string") ||
      !counts || ![counts.strong_titles, counts.question_titles, counts.discussion_publishers].every(nonNegativeInt) ||
      (trustpilot !== null && (!trustpilot || !Number.isFinite(trustpilot.value) || trustpilot.value < 0 ||
        trustpilot.value > 5 || !nonNegativeInt(trustpilot.votes))) ||
      (floor && (state !== "ready" || !strings(advice)))) return null;
  return { state, checked_at, signals, counts, trustpilot, reasons, floor, advice };
}

/** Poll one ticket at a time. A null answer represents a transport failure, unknown ticket or timeout. */
export function pollReviews(ticket: string, onStatus: OnStatus, deadline = Date.now() + REVIEW_WINDOW_MS): () => void {
  let stopped = false;
  let active: AbortController | null = null;
  const interval = setInterval(poll, INTERVAL_MS);
  const timeout = setTimeout(expire, Math.max(0, deadline - Date.now()));
  document.addEventListener("visibilitychange", onVisibility);
  globalThis.window?.addEventListener("pageshow", checkDeadline);

  function checkDeadline() {
    if (Date.now() >= deadline) expire();
  }

  function onVisibility() {
    if (document.hidden) active?.abort();
    else checkDeadline();
  }

  function stop() {
    stopped = true;
    clearInterval(interval);
    clearTimeout(timeout);
    document.removeEventListener("visibilitychange", onVisibility);
    globalThis.window?.removeEventListener("pageshow", checkDeadline);
    active?.abort();
  }

  function expire() {
    if (stopped) return;
    stop();
    onStatus(null, null);
  }

  async function poll() {
    if (stopped) return;
    if (Date.now() >= deadline) { expire(); return; }
    if (document.hidden || active) return;
    const controller = new AbortController();
    active = controller;
    let status: StatusAnswer | null = null, disclosure: string | null = null;
    try {
      const response = await fetch("/api/review-status", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ticket }),
        signal: controller.signal, redirect: "error",
      });
      if (response.ok) {
        disclosure = response.headers.get("X-Shield-Review-Sent");
        status = readStatus(await response.json());
      }
    } catch {
      // Keep the original result usable and show the fixed review error line.
    } finally {
      active = null;
    }
    if (stopped || controller.signal.aborted || document.hidden) return;
    if (Date.now() >= deadline) { expire(); return; }
    if (status?.state !== "pending") stop();
    onStatus(status, disclosure);
  }

  return stop;
}

export function useReviewPolling(
  ticket: string | undefined, run: RefObject<number>, setReport: Dispatch<SetStateAction<Report | null>>,
  active: boolean, deadline: number,
) {
  useLayoutEffect(() => {
    if (!ticket) return;
    const id = run.current;
    const update: OnStatus = (status, disclosure) => {
      setReport(current => current && run.current === id ? applyReviewStatus(current, ticket, status, disclosure) : current);
    };
    const remaining = deadline - Date.now();
    if (remaining <= 0) {
      update(null, null);
      return;
    }
    if (active) return pollReviews(ticket, update, deadline);
    // Keep the expiry running when history can restore the result.
    const timeout = setTimeout(() => update(null, null), remaining);
    return () => clearTimeout(timeout);
  }, [ticket, run, setReport, active, deadline]);
}

const suspiciousFloor = (level: Level): Level => level === "likely_scam" ? level : "suspicious";

/** Update the matching pending report only, preserving its original reasons, findings and any higher verdict. */
export function applyReviewStatus(report: Report, ticket: string, answer: StatusAnswer | null, disclosure: string | null): Report {
  const child = standaloneChild(report), link = child?.link, previous = link?.web_reviews;
  if (!child || !link || previous?.state !== "pending" || previous.ticket !== ticket) return report;

  const sent = disclosure && !link.sent.includes(disclosure) ? [...link.sent, disclosure] : link.sent;
  if (answer?.state === "pending") {
    if (sent === link.sent) return report;
    return { ...report, children: [{ ...child, link: { ...link, sent } }] };
  }

  const terminal: StatusAnswer = !answer || answer.state === "disabled" || answer.state === "ineligible" ? FAILED_REVIEW : answer;
  const { advice, ...review } = terminal;
  const web_reviews: WebReviews = review;
  const level = review.floor ? suspiciousFloor(report.level) : report.level;
  const reasons = review.reasons.filter(line => !report.reasons.includes(line)).slice(0, Math.max(0, 3 - report.reasons.length));
  const findings = review.reasons.map((title, i): Evidence => ({
    id: `web_reviews.${review.signals[i]}`, module: "links", title, tag: "Web reviews",
    effect: review.signals[i] === "scam_talk" || review.signals[i] === "low_rating" ? "caution" : "neutral",
    detail: "", quote: null, span: null, source: null, sent: null,
  }));
  return {
    ...report,
    level,
    risk_score: review.floor ? Math.max(report.risk_score ?? 0, EDGES[0]) : report.risk_score,
    advice: level !== report.level && advice ? advice : report.advice,
    reasons: [...report.reasons, ...reasons],
    children: [{ ...child, level: review.floor ? suspiciousFloor(child.level) : child.level,
      evidence: [...child.evidence, ...findings], link: { ...link, sent, web_reviews } }],
  };
}

export function reviewNote(review: WebReviews | undefined): string | null {
  switch (review?.state) {
    case "pending": return "Checking public reviews for this website…";
    case "limited": return "Review checks have reached today's limit.";
    case "error": return "The review check could not be completed.";
    default: return null;
  }
}
