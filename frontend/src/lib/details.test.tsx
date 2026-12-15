import { describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Fact, Report } from "../types/report";
import DetailsPanel from "../components/DetailsPanel";
import Result from "../components/Result";
import WebsiteDetails from "../components/WebsiteDetails";
import raw from "./__fixtures__/reports.json";
import paymentRaw from "./__fixtures__/payments.json";

// npm test. D1-D4: Report.details (v6) in DetailsPanel, the generalised WebsiteDetails: the same rows, icons, "why" lines and "sent off this device" note.
vi.mock("../components/Tip", () => ({ default: () => null }));   // the tooltip portals into document.body, which a server render has not got
const FIXTURES = raw as unknown as { label: string; text: string; report: Report }[];
const fact = (o: Partial<Fact> & Pick<Fact, "key" | "label">): Fact => ({ value: null, effect: "neutral", why: null, status: "ok", source: null, sent: null, ...o });
const FACTS: Fact[] = [
  fact({ key: "handle", label: "Payment app (inferred from handle)", value: "PhonePe", effect: "neutral", source: "Synthetic local handle mapping" }),
  fact({ key: "name", label: "Supplied payee name", value: "Test Refund Desk", effect: "caution", why: "A supplied name is not a registered name." }),
  fact({ key: "age", label: "Registered", value: "3 days ago", effect: "danger", why: "New names are often scams.", sent: "the registered domain example.top to the .top registry" }),
  fact({ key: "dns", label: "DNS", value: null, status: "pending" }),
];
const DETAILS = { kind: "payment" as const, title: "Payment details", facts: FACTS, note: "Only your payment app can show who owns this ID." };
const base = FIXTURES.find((f) => f.report.children.length === 0 && f.report.input === "message")!;
const asPayment = { ...base.report, input: "upi_id" as const, module: "transactions" as const, details: DETAILS };
const textOf = (html: string) => html.replace(/<[^>]+>/g, "");

describe("D1 the fact sheet", () => {
  const html = renderToStaticMarkup(<DetailsPanel details={DETAILS} />);
  test("title, every row's label and value, the 'why' line for flags and unknowns, the source for an ok row", () => {
    const t = textOf(html);
    expect(t).toContain("Payment details");
    for (const f of FACTS) expect(t).toContain(f.label);
    expect(t).toContain("PhonePe");
    expect(t).toContain("A supplied name is not a registered name.");
    expect(t).toContain("New names are often scams.");
    expect(t).toContain("Synthetic local handle mapping");
    expect(t).toContain("Not checked here");     // the pending row on a finished result
    expect(t).not.toContain("Checking…");
    expect(t).toContain("Only your payment app can show who owns this ID.");   // details.note
  });
  test("a shape and a colour per effect (never colour alone), the pending row has none", () => {
    expect(html).toContain("✕");   // danger
    expect(html).toContain("!");   // caution
    expect(html).toContain("○");   // neutral
    expect(html).toMatch(/class="frow skipped"><dt>DNS<\/dt><dd><span class="fval"><i aria-hidden="true" style="color:var\(--grey\)">○<\/i><span>Not checked here<\/span>/);
  });
  test("what a live check sent is listed once, as for a link", () => {
    expect(textOf(html)).toContain("Sent off this device: the registered domain example.top to the .top registry");
    const none = renderToStaticMarkup(<DetailsPanel details={{ ...DETAILS, facts: FACTS.map((f) => ({ ...f, sent: null })) }} />);
    expect(none).not.toContain("Sent off this device");
  });
  test("a labelled group in the panel's grid slot (the same box as the link panel, so the approved minimum height applies)", () => {
    expect(html).toMatch(/^<div class="box link g-link g-details" role="group" aria-label="Payment details">/);
  });
  test("no note, no empty note line", () => {
    expect(renderToStaticMarkup(<DetailsPanel details={{ ...DETAILS, note: null }} />)).not.toContain("payment app can show");
  });
});

describe("D2 the link sheet reads the same rows", () => {
  test("WebsiteDetails and DetailsPanel render a fact row with identical markup", () => {
    const info = FIXTURES.find((f) => f.report.children.some((c) => c.link))!.report.children.find((c) => c.link)!.link!;
    const row = (html: string, key: string) => html.match(new RegExp(`<div class="frow [^"]*"><dt>${key}</dt>.*?</dd></div>`))?.[0];
    const facts = info.facts.filter((f) => f.status === "ok").slice(0, 3);
    const link = renderToStaticMarkup(<WebsiteDetails info={{ ...info, facts }} expanding={false} expandFailed={false} />);
    const panel = renderToStaticMarkup(<DetailsPanel details={{ kind: "app", title: "App details", facts, note: null }} />);
    expect(facts.length).toBeGreaterThan(0);
    for (const f of facts) expect(row(panel, f.label), f.key).toBe(row(link, f.label));
  });
});

describe("D3 the result page shows Report.details", () => {
  test("a payment-style Report gets the panel; a message or link Report never does", () => {
    const page = (r: Report) => renderToStaticMarkup(<Result report={r} text="" onAgain={() => {}} />);
    expect(page(asPayment)).toContain("Payment details");
    for (const f of FIXTURES) expect(page(f.report), f.label).not.toContain("g-details");
  });
});

// Synthetic Reports generated by shield.transactions. The backend test also
// checks these against the engine so this exercises the actual rendered copy.
const PAYMENTS = paymentRaw as unknown as { label: string; text: string; report: Report }[];
const WARNING = "A registered name or merchant status does not prove legitimacy. Scammers may use mule accounts.";
const REGISTERED = "Not retrieved. Check the registered name in your UPI app's Pay to UPI ID screen and stop before paying.";
const plain = (html: string) => textOf(html).replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&amp;/g, "&");
const paymentPage = (f: typeof PAYMENTS[number]) => renderToStaticMarkup(<Result report={f.report} text={f.text} tab="payment" noun="payment" onAgain={() => {}} />);

describe("D4 Payment slice 1 provenance", () => {
  test.each(PAYMENTS)("$label: approved unavailable states and warning remain visible", (f) => {
    const html = paymentPage(f), t = plain(html);
    expect(t.split(WARNING)).toHaveLength(2);
    expect(t).toContain(REGISTERED);
    expect(t).toContain(f.label === "bank-mapping" ? "handle suffix (inferred from handle)" : "Payment app (inferred from handle)");
    expect(html).toContain("<dt>Linked bank</dt><dd>");
    expect(t).toContain("Not verified");
    if (f.text.startsWith("upi://")) {
      expect(html).toMatch(/<dt>Name written in QR<\/dt><dd>.*?Test Traders/);
      expect(t).toContain("₹100");
      expect(t).toContain("Decoded QR content; identity not verified");
      expect(t).toContain("Cannot determine from this QR");
      expect(t).not.toContain("9000000000");
    } else {
      expect(html).toMatch(/<dt>QR name<\/dt><dd>.*?Unavailable/);
    }
    expect(html).toMatch(/<dt>MCC<\/dt><dd>.*?Unavailable/);
    expect(t).not.toContain("Supplied in the QR code; not independently verified");
    expect(t).not.toContain("Bank handle");
    expect(t).not.toContain("Sent off this device");
    expect(html).not.toContain("<input");
    expect(html).not.toContain("<textarea");
  });

  test.each([
    ["mapped", "Payment app (inferred from handle)", "PhonePe", "Local handle mapping for @ybl — unverified. This association does not identify the linked bank."],
    ["bank-looking-suffix", "Payment app (inferred from handle)", "Google Pay", "Local handle mapping for @okhdfcbank — unverified. This association does not identify the linked bank."],
    ["bank-mapping", "handle suffix (inferred from handle)", "State Bank of India", "This suffix is associated with a bank name. It does not show the linked bank."],
    ["unknown-handle", "Payment app (inferred from handle)", "Unknown", "No association is available in the existing local handle mapping."],
  ])("%s: handle association and linked bank are separate rows", (label, expectedLabel, value, why) => {
    const fixture = PAYMENTS.find((f) => f.label === label)!;
    const html = paymentPage(fixture), app = fixture.report.details!.facts.find((f) => f.key === "handle")!;
    expect(app.label).toBe(expectedLabel);
    expect(app.value).toBe(value);
    expect(app.why).toBe(why);
    const row = html.match(new RegExp(`<dt>${expectedLabel.replace(/[()]/g, "\\$&")}</dt><dd>(.*?)</dd>`))![1];
    expect(plain(row)).toContain(value);
    expect(plain(row)).toContain(why);
    const bank = html.match(/<dt>Linked bank<\/dt><dd>(.*?)<\/dd>/)![1];
    expect(plain(bank)).toContain("Not verified");
    expect(bank).not.toContain("Google Pay");
    expect(bank).not.toContain("State Bank of India");
    if (value !== "Unknown") {
      expect(plain(html)).toContain(app.why!);
      expect(plain(html)).toContain(app.source!);
    }
  });

  test.each(PAYMENTS.filter((f) => f.label.startsWith("business-") || f.label === "person"))("$label: attributed unverified evidence appears beside the inference", (f) => {
    const html = paymentPage(f), t = plain(html);
    const recipient = f.report.details!.facts.find((row) => row.key === "recipient_type")!;
    const row = html.match(/<dt>Recipient type<\/dt><dd>(.*?)<\/dd>/)![1];
    expect(plain(row)).toContain(recipient.value!);
    expect(plain(row)).toContain(recipient.why!);
    expect(plain(row)).toContain(recipient.source!);
    expect(row).toContain("unverified");
    if (f.label.startsWith("business-")) {
      expect(t).toContain("Supplied payee name");
      expect(t).toContain("Supplied with the payment details; not independently verified.");
      const registeredRow = html.match(/<dt>Registered name<\/dt><dd>(.*?)<\/dd>/)![1];
      expect(plain(registeredRow)).toBe(`?${REGISTERED}`);
      expect(registeredRow).not.toContain("Test ");
    }
  });

  test.each(["text-name-unextracted", "uri-unparsed", "proof", "malformed", "empty"])("%s: missing metadata stays unavailable", (label) => {
    const t = plain(paymentPage(PAYMENTS.find((f) => f.label === label)!));
    expect(t).toContain("Recipient type?Unknown");
    expect(t).not.toContain("Supplied payee name");
    expect(t).not.toContain("Appears to be a business");
    expect(t).not.toContain("Appears to be a person");
  });
});
