import { describe, expect, it, vi } from "vitest";
import { listenForExtensionHandoff } from "./extensionHandoff";
import { INPUT_TEXT_LIMIT, PAYMENT_TEXT_LIMIT, requestOf } from "./tabs";

const origin = "http://127.0.0.1:5173";
const envelope = { source: "scam-shield-extension", version: 1 };
const valid = { ...envelope, kind: "message", text: "Please send the code." };

function receiver() {
  const events = new EventTarget();
  const documentElement = { setAttribute: vi.fn(), removeAttribute: vi.fn() };
  const page = Object.assign(events, { location: { origin }, document: { documentElement } }) as unknown as Window;
  const accept = vi.fn();
  const stop = listenForExtensionHandoff(page, accept);
  function send(data: unknown = valid, fields: Record<string, unknown> = {}) {
    const event = Object.assign(new Event("message"), { source: page, origin, data, ...fields });
    events.dispatchEvent(event);
  }
  return { page, accept, send, stop };
}

describe("extension hand-off", () => {
  it.each([
    ["message", { text: "Please send the code." }, "message", { kind: "message", text: "Please send the code." }],
    ["page", { text: "Returns within 30 days." }, "message", { kind: "message", text: "Returns within 30 days." }],
    ["link", { text: "https://example.invalid/?id=42#code" }, "link", { kind: "auto", text: "https://example.invalid/?id=42#code" }],
    ["email", { subject: "Update", body: "Please renew.", from_address: "x@example.invalid" }, "message",
      { kind: "email", subject: "Update", body: "Please renew.", from_address: "x@example.invalid" }],
    ["upi_id", { text: "demo@upi" }, "payment", { kind: "upi_id", text: "demo@upi" }],
    ["payment_request", { text: "Pay ₹20 to demo@upi" }, "payment", { kind: "payment_request", text: "Pay ₹20 to demo@upi" }],
  ] as const)("accepts %s and fills inputs for the normal check", (kind, fields, expectedTab, expectedRequest) => {
    const { accept, send } = receiver();
    send({ ...envelope, kind, ...fields, report: { level: "safe" } });
    expect(accept).toHaveBeenCalledOnce();
    const { tab, inputs } = accept.mock.calls[0][0];
    expect(tab).toBe(expectedTab);
    expect(requestOf(tab, inputs)).toEqual(expectedRequest);
  });

  it.each([
    ["wrong source tag", { source: "other-extension" }],
    ["wrong version", { version: 2 }],
    ["unknown kind", { kind: "apk" }],
    ["non-string text", { text: ["message"] }],
    ["blank text", { text: " " }],
    ["oversized message", { text: "m".repeat(INPUT_TEXT_LIMIT + 1) }],
    ["oversized shop page", { kind: "page", text: "p".repeat(INPUT_TEXT_LIMIT + 1) }],
    ["oversized link", { kind: "link", text: "l".repeat(INPUT_TEXT_LIMIT + 1) }],
    ["oversized UPI ID", { kind: "upi_id", text: "u".repeat(PAYMENT_TEXT_LIMIT + 1) }],
    ["oversized payment request", { kind: "payment_request", text: "💸".repeat(PAYMENT_TEXT_LIMIT + 1) }],
    ["oversized subject", { kind: "email", subject: "s".repeat(INPUT_TEXT_LIMIT + 1), body: "Body", from_address: "" }],
    ["oversized email box", { kind: "email", subject: "Subject", body: "b".repeat(INPUT_TEXT_LIMIT), from_address: "" }],
    ["oversized sender in UTF-8", { kind: "email", subject: "Subject", body: "Body", from_address: "é".repeat(161) }],
  ])("ignores %s without using up the hand-off", (_label, fields) => {
    const { accept, send } = receiver();
    send({ ...valid, ...fields });
    expect(accept).not.toHaveBeenCalled();
    send();
    expect(accept).toHaveBeenCalledOnce();
  });

  it("requires the page's origin", () => {
    const { accept, send } = receiver();
    send(valid, { origin: "http://localhost:5173" });
    expect(accept).not.toHaveBeenCalled();
  });

  it("requires the same window, even for messages from the same origin", () => {
    const { accept, send } = receiver();
    send(valid, { source: new EventTarget() });
    expect(accept).not.toHaveBeenCalled();
  });

  it("ignores a second valid hand-off even after the listener is reattached", () => {
    const { accept, page, send, stop } = receiver();
    send();
    send();
    expect(accept).toHaveBeenCalledOnce();
    stop();
    const next = vi.fn();
    const cleanup = listenForExtensionHandoff(page, next);
    send();
    expect(next).not.toHaveBeenCalled();
    cleanup();
  });
});
