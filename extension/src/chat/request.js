import {SYSTEM} from "./prompt.js";

export function maskQuestion(question) {
  return question.normalize("NFKC")
    .replace(/(?:[a-z][a-z0-9+.-]*:\/\/|www\.)\S+/gi, "[link]")
    .replace(/[\p{L}\p{N}._%+-]+@[\p{L}\p{N}.-]+/gu, "[address]")
    .replace(/(?:\+?\(?\p{Nd}[\s().-]*){3,}\p{Nd}/gu, "[number]")
    .replace(/\p{Nd}+/gu, "[number]")
    .replace(/\b(?:[\w-]+\.)+[a-z]{2,}(?:\/\S*)?/gi, "[link]");
}

export function buildModelRequest({level, reasons, advice, kind, evidence_ids}, question) {
  const text = JSON.stringify({level, reasons, advice, kind, evidence_ids, question: maskQuestion(question)});
  return {system: SYSTEM, messages: [{role: "user", text}], max_words: 120};
}
