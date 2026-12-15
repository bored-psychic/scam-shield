import { afterEach, describe, expect, test, vi } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { check } from "../api";
import PasteBox from "../components/PasteBox";
import Examples from "../components/Examples";
import { emailMetadata } from "./emailFields";
import { NO_INPUTS, parseEmail, requestOf, sampleOf, SAMPLES, textToCheck, type AuditChip, type Inputs } from "./tabs";
import reports from "./__fixtures__/reports.json";

// D37: the email is one box; "Subject: Hello" + a blank line + the body is what the old Subject and Body fields held.
const I = (fields: Partial<Inputs> = {}): Inputs =>
  ({ ...NO_INPUTS, kind: "email", email: "Subject: Hello\n\nHere is the update.", ...fields });
// The removed Tax refund email chip with the owner's metadata overlay (docs/demo/samples_by_level_ui_v2.json), test-local since D37.
const TAX_REFUND_CHIP: AuditChip = { id: "message_likely_scam_extra", tab: "message", label: "Tax refund email", screenshot_fixture: null,
  request: { kind: "email", subject: "Income Tax refund of ₹15,490 approved",
    body: "Dear taxpayer, your refund is pending. Verify your bank account details within 24 hours to receive it.",
    display_name: "Income Tax Department", from_address: "refund.itd.india@gmail.com", attachment_names: ["Refund_Claim.html"] } };
const paste = (inputs: Inputs) => renderToStaticMarkup(<PasteBox inputs={inputs} patch={() => {}} onSubmit={() => {}}
  inputRef={{ current: null }} autoFocus={false} />);

afterEach(() => vi.unstubAllGlobals());

describe("email metadata form", () => {
  test("empty metadata is omitted", () => {
    expect(emailMetadata(I())).toEqual({ fields: {}, error: null });
    expect(requestOf("message", I())).toEqual({ kind: "email", subject: "Hello", body: "Here is the update." });
  });

  test("clicking Tax refund email fills the Email form and replaces stale sender details", () => {
    expect(SAMPLES.some((s) => s.id === TAX_REFUND_CHIP.id)).toBe(false);   // D37 removed it from the page
    const chip = sampleOf(TAX_REFUND_CHIP);
    const { subject, body } = parseEmail(chip.set.email!);
    expect({ subject, body }).toEqual({ subject: TAX_REFUND_CHIP.request.subject, body: TAX_REFUND_CHIP.request.body });
    let inputs = I({ messageMode: "shot", from: "old@example.org", displayName: "Old sender", attachments: "old.pdf",
      replyTo: "old@example.net", headers: "From: old@example.org" });
    const examples = Examples({ tab: "message", kind: "email", samples: [chip], onPick: (sample) => { inputs = { ...inputs, ...sample.set }; } })!;
    const buttons = examples.props.children.props.children[1];
    buttons.find((button: { key: string | null }) => button.key === chip.id).props.onClick();
    expect(inputs).toMatchObject({ kind: "email", messageMode: "type", email: chip.set.email,
      displayName: "Income Tax Department", from: "refund.itd.india@gmail.com", attachments: "Refund_Claim.html",
      replyTo: "", headers: "" });
    expect(requestOf("message", inputs)).toEqual({ kind: "email", subject, body,
      display_name: "Income Tax Department", from_address: "refund.itd.india@gmail.com", attachment_names: ["Refund_Claim.html"] });
    const html = paste(inputs);
    for (const [id, value] of [["em-name", "Income Tax Department"], ["em-from", "refund.itd.india@gmail.com"],
      ["em-att", "Refund_Claim.html"]]) {
      expect(html).toMatch(new RegExp(`<input[^>]+id="${id}"[^>]+value="${value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}"`));
    }
    expect(html).not.toContain("old@example");
  });

  test("UTF-8 byte, attachment count, path, and aggregate boundaries match the server", () => {
    const header = "X: " + "é".repeat(32766) + "x";
    expect(new TextEncoder().encode(header)).toHaveLength(65536);
    expect(emailMetadata(I({ headers: header })).error).toBeNull();
    expect(emailMetadata(I({ headers: header + "x" })).error).toContain("65,536 UTF-8 bytes");
    expect(emailMetadata(I({ displayName: "अ".repeat(86) })).error).toContain("256 UTF-8 bytes");
    expect(emailMetadata(I({ from: "x\nexample.org" })).error).toContain("one line");
    expect(emailMetadata(I({ attachments: "é".repeat(128) })).error).toContain("255 UTF-8 bytes");
    expect(emailMetadata(I({ attachments: "dir/file.pdf" })).error).toContain("without paths");
    expect(emailMetadata(I({ attachments: Array(11).fill("file.pdf").join(",") })).error).toContain("at most 10");
    const attachments = Array(8).fill("x".repeat(255)).join(",");
    expect(emailMetadata(I({ headers: header, attachments, displayName: "éééé" })).error).toBeNull();
    expect(emailMetadata(I({ headers: header, attachments, displayName: "ééééx" })).error).toContain("66 KiB");
    expect(requestOf("message", I({ headers: header + "x" }))).toBeNull();
  });

  test("the form explains precedence and keeps submission disabled with invalid optional details", () => {
    const html = renderToStaticMarkup(<PasteBox inputs={I({ headers: "é".repeat(32769) })} patch={() => {}}
      onSubmit={() => {}} inputRef={{ current: null }} autoFocus={false} />);
    expect(html).toContain("Pasted headers take precedence over the sender fields");
    expect(html).toContain('role="status">Pasted headers must be at most 64 KiB');
    expect(html).toMatch(/<button[^>]+class="go"[^>]+disabled[^>]*>Check email<\/button>/);
  });

  test("the original email metadata remains attached to offline, live, and retry requests", async () => {
    const request = requestOf("message", I({
      from: "sample@example.org", displayName: "Example", replyTo: "other@example.net",
      headers: "From: sample@example.org", attachments: "one.html, two.pdf",
      email: "Subject: Hello\n\nInformation at https://bit.ly/email-fixture",
    }))!;
    const fetchMock = vi.fn(async (_url: string, _init: RequestInit) =>
      new Response(JSON.stringify(reports[0].report), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await check(request);
    const live = { live: true, expand: ["https://bit.ly/email-fixture"] };
    await check(request, live);
    await check(request, live);
    expect(fetchMock.mock.calls.map(([url, init]) => [url, JSON.parse(init.body as string)])).toEqual([
      ["/api/check", request], ["/api/check", { ...request, ...live }], ["/api/check", { ...request, ...live }],
    ]);
  });
});

describe("D37 one email box", () => {
  test("the box is one textarea labelled Paste the email, with the subject-line hint; no Subject or Body field", () => {
    const html = paste(I({ email: "" }));
    expect(html).toMatch(/<label for="em-text" class="sr-only">Paste the email<\/label>/);
    expect(html).toMatch(/<textarea id="em-text"[^>]*aria-describedby="em-help"/);
    expect(html).toContain('<p id="em-help" class="hintc">Include the subject line if you have it.</p>');
    expect(html).not.toContain('id="em-subj"');
    expect(html).not.toContain('id="em-body"');
    expect([...html.matchAll(/<textarea /g)]).toHaveLength(2);   // the email box and the optional headers box
  });

  test("with a Subject: line, that line is the subject and the rest is the body", () => {
    expect(parseEmail("Subject: Your order\n\nThank you.")).toEqual({ subject: "Your order", body: "Thank you." });
    expect(parseEmail("\n  SUBJECT : Your order  \r\n \r\n\nLine 1\nLine 2\n")).toEqual({ subject: "Your order", body: "Line 1\nLine 2\n" });
    expect(parseEmail("subject:x\nbody")).toEqual({ subject: "x", body: "body" });
    const i = I({ email: "Subject: Your order\n\nThank you.", from: "shop@example.org" });
    expect(requestOf("message", i)).toEqual({ kind: "email", subject: "Your order", body: "Thank you.", from_address: "shop@example.org" });
    expect(textToCheck("message", i)).toBe("Your order\n\nThank you.");
    expect(paste(i)).toMatch(/<button class="go" type="button">Check email<\/button>/);
  });

  test("without a Subject: line, the whole text is the body and goes as a message; the optional details are not sent", () => {
    for (const email of ["Thank you for your order.\nSubject: not the first line", "Re: lunch\n\nOk", "Subjects: plural is not a subject line"])
      expect(parseEmail(email)).toEqual({ subject: "", body: email });
    const i = I({ email: "Thank you for your order.", from: "shop@example.org", attachments: "invoice.pdf" });
    expect(requestOf("message", i)).toEqual({ kind: "message", text: "Thank you for your order." });
    expect(textToCheck("message", i)).toBe("Thank you for your order.");
    expect(parseEmail("Subject:\n\nOnly a body")).toEqual({ subject: "", body: "Only a body" });
    expect(requestOf("message", I({ email: "Subject:\n\nOnly a body" }))).toEqual({ kind: "message", text: "Only a body" });
  });

  test("an empty box, or a subject line with no body, keeps Check email disabled as before", () => {
    for (const email of ["", "  \n ", "Subject: Only a subject", "Subject: Hi\n\n  \n"]) {
      expect(requestOf("message", I({ email }))).toBeNull();
      expect(paste(I({ email }))).toMatch(/<button class="go" type="button" disabled="">Check email<\/button>/);
    }
  });

  test("an email with no subject can now be submitted: Check email is enabled and one message request goes out", async () => {
    const i = I({ email: "Your Amazon order has been delivered." });
    expect(paste(i)).toMatch(/<button class="go" type="button">Check email<\/button>/);
    expect(paste(i)).toContain("Start the email with a line beginning “Subject:” to include these details in the email check.");
    const fetchMock = vi.fn(async (_url: string, _init: RequestInit) => new Response(JSON.stringify(reports[0].report), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await check(requestOf("message", i)!);
    expect(fetchMock.mock.calls.map(([url, init]) => [url, JSON.parse(init.body as string)]))
      .toEqual([["/api/check", { kind: "message", text: "Your Amazon order has been delivered." }]]);
  });
});
