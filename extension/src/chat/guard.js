import {levels} from "./context.js";
import {CANT_CLEAR, LEVEL_SENTENCES, NO_REASONS, NOT_IN_CHECK, PUSHBACK, SUGGEST, refusal} from "./templates.js";

export function guard(text, result) {
  if (typeof text !== "string" || !text.trim()) return "EMPTY";
  if (text.trim().split(/\s+/).length > 120) return "LENGTH";
  const normal = text.normalize("NFKC").toLowerCase().replace(/[_-]/g, " ");
  if (/\b(safe|legit|legitimate|genuine|trustworthy|verified|not\s+a\s+scam|no\s+risk)\b/.test(normal)) return "SAFETY";
  for (const [level, label] of Object.entries(levels)) {
    const aliases = [label.toLowerCase().replace(" found", ""), level.replaceAll("_", " ")];
    if (level === "cant_judge") aliases.push("can't judge", "can’t judge");
    if (level !== result.level && aliases.some(alias => normal.includes(alias))) return "LEVEL";
  }
  const rest = text.replace(/(?<![\w@/.+-])https:\/\/cybercrime\.gov\.in(?=$|\s|[.,!?](?:\s|$))/g, "")
    .replace(/(?<![\w+.\d-])1930(?![\w-])/g, "");
  if (/@|:\/\/|\b\w+:\S|\/\/|[\p{L}\d-]+\.[\p{L}\d-]+|\p{Nd}/u.test(rest)) return "CONTACT";
  // Exact, independent sentences prevent unsupported claims, paraphrased
  // contradictions, disguised contacts and non-English replies.
  const approved = new Set([...result.reasons, ...result.advice, refusal,
    NO_REASONS, NOT_IN_CHECK, SUGGEST, PUSHBACK, CANT_CLEAR, LEVEL_SENTENCES[result.level]]);
  if (!text.trim().split(/\r?\n/).every(line => approved.has(line.trim()))) return "UNGROUNDED";
  return null;
}
