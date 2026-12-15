import { emailMetadata } from "./emailFields";
import { emailBox, INPUT_TEXT_LIMIT, NO_INPUTS, PAYMENT_TEXT_LIMIT, type Inputs, type TabKey } from "./tabs";

type Handoff = { tab: TabKey; inputs: Inputs };
const received = new WeakSet<Document>();
const readyAttribute = "data-scam-shield-handoff";

function textWithin(value: unknown, limit: number): value is string {
  return typeof value === "string" && value.length <= limit && value.trim() !== "";
}

function decode(data: unknown): Handoff | null {
  if (!data || typeof data !== "object" || Array.isArray(data)) return null;
  const { source, version, kind, text, subject, body, from_address } = data as Record<string, unknown>;
  if (source !== "scam-shield-extension" || version !== 1) return null;
  if (kind === "email") {
    if (!textWithin(subject, INPUT_TEXT_LIMIT) || /[\r\n]/.test(subject) || !textWithin(body, INPUT_TEXT_LIMIT) ||
        typeof from_address !== "string") return null;
    const email = emailBox(subject, body);
    const inputs: Inputs = { ...NO_INPUTS, kind: "email", email, from: from_address };
    if (email.length > INPUT_TEXT_LIMIT || emailMetadata(inputs).error) return null;
    return { tab: "message", inputs };
  }
  if (kind === "message" || kind === "page" || kind === "link") {
    if (!textWithin(text, INPUT_TEXT_LIMIT)) return null;
    return kind === "link"
      ? { tab: "link", inputs: { ...NO_INPUTS, link: text } }
      : { tab: "message", inputs: { ...NO_INPUTS, sms: text } };
  }
  if ((kind === "upi_id" || kind === "payment_request") && typeof text === "string" &&
      text.length <= PAYMENT_TEXT_LIMIT * 2 && text.trim() && Array.from(text.trim()).length <= PAYMENT_TEXT_LIMIT) {
    return { tab: "payment", inputs: { ...NO_INPUTS, upi: text } };
  }
  return null;
}

export function listenForExtensionHandoff(page: Window, onHandoff: (handoff: Handoff) => void) {
  const doc = page.document;
  const receive = (event: MessageEvent) => {
    if (received.has(doc) || event.source !== page || event.origin !== page.location.origin) return;
    const handoff = decode(event.data);
    if (!handoff) return;
    received.add(doc);
    onHandoff(handoff);
  };
  page.addEventListener("message", receive);
  doc.documentElement.setAttribute(readyAttribute, "");
  return () => {
    page.removeEventListener("message", receive);
    doc.documentElement.removeAttribute(readyAttribute);
  };
}
