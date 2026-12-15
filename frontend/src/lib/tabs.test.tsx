import { describe, expect, test } from "vitest";
import { createRef } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import Home, { QR_SAMPLES } from "../components/Home";
import audit from "./__fixtures__/samples_by_level.json";
import v3Audit from "../../../docs/demo/samples_by_level_v3.json";
import previousUi from "../../../docs/demo/samples_by_level_ui_v2.json";
import v2Audit from "../../../docs/demo/samples_by_level_v2.json";
import historicalAudit from "../../../docs/demo/samples_by_level.json";
import overlay from "../../../docs/demo/samples_by_level_overlay.json";
import { clearChecked, emailText, firstLink, HERO, NO_INPUTS, NOT_BUILT, parseEmail, requestOf, SAMPLES, samplesFor, TAB_NAME, TABS, textToCheck, type Inputs, type MessageKind, type TabKey } from "./tabs";

// npm test. The four tabs (D29.15): T1 the exact copy of docs/design/tabs-home.html, T2 what each tab sends, T3 "Check something else", T4 the first link of a screenshot's text,
// T5 the APK picker's check, T6 the tabs and panels as rendered. Browser side (keyboard, phone row, motion, lift, light): e2e/tabs.mjs.
const home = (tab: TabKey, set: Partial<Inputs> = {}) => renderToStaticMarkup(
  <Home tab={tab} onTab={() => {}} inputs={{ ...NO_INPUTS, ...set }} patch={() => {}} onCheck={() => {}} onSample={() => {}}
    messageRef={createRef<HTMLTextAreaElement>()} linkRef={createRef<HTMLInputElement>()} autoFocus={false} />);
const textOf = (html: string) => html.replace(/<[^>]+>/g, "");

describe("T1 the copy of tabs-home.html", () => {
  // D37: the page's fixture is now the v3 set; the UI set it replaced is archived byte for byte as docs/demo/samples_by_level_ui_v2.json
  // (its sha256 is locked in tests/test_sample_chips.py), so this test keeps its v2 + overlay assertions on that archived copy.
  test("the fixture is the v2 audit with only the exact owner metadata overlay", () => {
    expect(Object.keys(overlay).sort()).toEqual(["authorized_by", "chip_id", "date", "request", "results"]);
    expect(overlay.chip_id).toBe("message_likely_scam_extra");
    expect(overlay.authorized_by).toBe("owner");
    expect(overlay.date).toBe("2026-11-16");
    expect(overlay.request).toEqual({ display_name: "Income Tax Department", from_address: "refund.itd.india@gmail.com",
      attachment_names: ["Refund_Claim.html"] });
    for (const chip of historicalAudit.chips.filter(({ tab, id }) => tab === "payment" || tab === "app" || id === overlay.chip_id || id === "link_cant_judge")) {
      expect(v2Audit.chips.find(({ id }) => id === chip.id)).toEqual(chip);
    }
    const expected = structuredClone(v2Audit);
    const chip = expected.chips.find(({ id }) => id === overlay.chip_id)!;
    for (const field of Object.keys(overlay.request)) expect(chip.request).not.toHaveProperty(field);
    Object.assign(chip.request, overlay.request);
    expect(previousUi).toEqual(expected);
    expect(previousUi.chips.filter((chip, index) => JSON.stringify(chip) !== JSON.stringify(v2Audit.chips[index]))
      .map(({ id }) => id)).toEqual([overlay.chip_id]);
  });
  test("D37: the fixture is the v3 chip set; unchanged chips are v2's, the removed ones are gone", () => {
    expect(audit).toEqual(v3Audit);
    const v2 = new Map(v2Audit.chips.map((chip) => [chip.id, chip]));
    for (const id of v3Audit.kept_from_v2) expect(audit.chips.find((chip) => chip.id === id)).toEqual(v2.get(id));
    for (const id of v3Audit.removed) expect(audit.chips.some((chip) => chip.id === id)).toBe(false);
    expect(audit.chips.map(({ id }) => id)).toEqual([
      "message_no_warning_signs", "message_suspicious", "message_likely_scam", "message_cant_judge",
      "email_no_warning_signs", "email_suspicious", "email_likely_scam", "email_cant_judge",
      "link_no_warning_signs", "link_likely_scam", "link_cant_judge",
      "payment_suspicious", "payment_likely_scam", "payment_cant_judge", "payment_suspicious_extra", "payment_qr_merchant", "payment_qr_gambling",
      "app_listed_kreditbee", "app_listed_gocredit", "app_listed_stashfin", "app_unlisted_ganesh", "app_cant_judge"]);   // D38 added the four loan-app chips
    expect(v3Audit.not_added).toEqual([]);
  });
  test("tab names, in order", () => {
    expect(TABS.map((k) => TAB_NAME[k])).toEqual(["SMS / Email", "Link", "Payment / UPI", "App / APK"]);
  });
  test("headline and sub-line per tab, the accent word in an em", () => {
    const want: Record<TabKey, [string, string, string]> = {
      message: ["Is this message a scam?", "scam", "Paste it or add a screenshot."],
      link: ["Is this link safe?", "safe", "Checked without opening it."],
      payment: ["Is this payment genuine?", "genuine", "Check a UPI ID or a screenshot."],
      app: ["Is this app real?", "real", "Check it before you install."],
    };
    for (const k of TABS) {
      const html = home(k), [h1, accent, sub] = want[k];
      expect(HERO[k].sub).toBe(sub);
      expect(textOf(html.match(/<h1[^>]*>.*?<\/h1>/s)![0]).replace(/\s+/g, " ").trim()).toBe(h1);
      expect(html).toContain(`<em>${accent}</em>?`);
      expect(html).toContain(`<p class="sub">${sub}</p>`);
    }
  });
  test("sample IDs, tabs, labels, and submitted fields match the measured audit", () => {
    expect(SAMPLES.map(({ id, tab, label }) => ({ id, tab, label })))
      .toEqual(audit.chips.map(({ id, tab, label }) => ({ id, tab, label })));
    expect(SAMPLES.map(({ kind }) => kind ?? null)).toEqual(audit.chips.map((chip) => ("message_kind" in chip ? chip.message_kind : null)));
    const previous: Inputs = { ...NO_INPUTS, kind: "email", messageMode: "shot", linkMode: "shot",
      payMode: "qr", upi: "previous@ybl", started: "yes", appMode: "upload",
      loanAccess: "yes", depositToPlay: "yes", advanceFee: "yes" };
    for (const [index, sample] of SAMPLES.entries()) {
      const chip = audit.chips[index];
      const filled = { ...previous, ...sample.set };
      expect(sample.label).not.toMatch(/\bsafe\b|suspicious|likely scam|warning signs|judge/i);
      if (chip.screenshot_fixture && chip.request.kind === "qr") {   // D37: the QR sample selects its image; /api/check gets nothing
        expect(["frontend/src/lib/__fixtures__/qr_amazon_pay_merchant.png", "frontend/src/lib/__fixtures__/qr_stake_deposit.jpg"]).toContain(chip.screenshot_fixture);
        expect(sample).toMatchObject({ tab: "payment", set: { payMode: "qr" }, screenshot: "qr", fixture: chip.screenshot_fixture });
        expect(sample.set).not.toHaveProperty("upi");
        expect(requestOf(sample.tab, filled)).toBeNull();
      } else if (chip.screenshot_fixture) {
        expect(chip.screenshot_fixture).toBe("frontend/src/lib/__fixtures__/payment-screenshot-demo.png");
        expect(sample).toMatchObject({ tab: "payment", set: { payMode: "type" }, screenshot: "upi" });
        expect(sample.set).not.toHaveProperty("upi");
        expect(requestOf(sample.tab, { ...filled, upi: chip.request.text! })).toEqual(chip.request);
      } else {
        expect(sample).not.toHaveProperty("screenshot");
        expect(requestOf(sample.tab, filled)).toEqual(chip.request);
      }
      if (sample.tab === "message") expect(filled.messageMode).toBe("type");
      if ("box_text" in chip) {   // D37: an email chip fills the one box with "Subject: ..." + a blank line + the body, or the body alone
        expect(filled.email).toBe(chip.box_text);
        const { subject, body } = parseEmail(filled.email);
        expect({ subject, body }).toEqual(
          chip.request.kind === "email" ? { subject: chip.request.subject, body: chip.request.body } : { subject: "", body: chip.request.text });
      }
      if (sample.tab === "link") expect(filled.linkMode).toBe("type");
    }
  });

  test("D37: every QR chip points to its own screenshot asset", () => {
    const qr = audit.chips.filter((chip) => chip.request.kind === "qr");
    expect(qr.map(({ id }) => id)).toEqual(["payment_qr_merchant", "payment_qr_gambling"]);
    expect(Object.keys(QR_SAMPLES).sort()).toEqual(qr.map((chip) => chip.screenshot_fixture!).sort());
    for (const chip of qr) {
      const path = chip.screenshot_fixture!.replace(/^frontend\//, "/");
      const url = new URL(QR_SAMPLES[chip.screenshot_fixture!], "http://localhost");
      expect(url.pathname).toBe(path);
    }
  });
  test("each home tab and message kind renders exactly its audited chips in order, including with no input", () => {
    const views: [TabKey, MessageKind][] = [["message", "sms"], ["message", "email"], ["link", "sms"], ["link", "email"],
      ["payment", "sms"], ["payment", "email"], ["app", "sms"], ["app", "email"]];
    const want: Record<string, string[]> = {
      "message/sms": ["Bank debit alert", "Delivery slot request", "Account suspension alert", "Short reply"],
      "message/email": ["Food order receipt", "Order confirmation request", "Account verification email", "One-word reply"],
      link: ["LIC website", "Amazon account link", "Shortened address"],
      payment: ["Refund desk UPI ID", "Refund PIN request", "Personal UPI ID", "UPI ID from a screenshot"],
      app: ["Loan app: KreditBee", "Loan app: GoCredit", "Loan app: Stashfin", "Loan app: Ganesh Fast Personal Loan", "Unlisted app name"],   // was ["Unlisted app name"] until D38
    };
    for (const [tab, kind] of views) {
      const markup = home(tab, { kind });
      const rows = [...markup.matchAll(/<div class="ex">.*?<\/div>/gs)];
      expect(rows).toHaveLength(1);
      expect(rows[0][0]).toContain("Try a sample:");
      const rendered = [...rows[0][0].matchAll(/<button\b[^>]*>(.*?)<\/button>/gs)].map((match) => textOf(match[1]));
      expect(rendered).toEqual(audit.chips.filter((chip) => chip.tab === tab && (tab !== "payment" || chip.request.kind !== "qr") &&
        (tab !== "message" || ("message_kind" in chip && chip.message_kind === kind))).map((chip) => chip.label));
      expect(rendered).toEqual(want[tab === "message" ? `${tab}/${kind}` : tab]);
    }
  });
});

describe("sample chips follow the mode picked in the Payment and App tabs", () => {
  const ids = (tab: TabKey, mode: Partial<Inputs>) => samplesFor(tab, { kind: "sms", payMode: mode.payMode, appMode: mode.appMode }).map((s) => s.id);
  const rows = (tab: TabKey, mode: Partial<Inputs>) => [...home(tab, mode).matchAll(/<div class="ex">.*?<\/div>/gs)];
  test("Payment UPI mode: only the four UPI / screenshot chips", () => {
    expect(ids("payment", { payMode: "type" })).toEqual(["payment_suspicious", "payment_likely_scam", "payment_cant_judge", "payment_suspicious_extra"]);
    expect(rows("payment", { payMode: "type" })).toHaveLength(1);
  });
  test("Payment QR mode: only the two QR chips", () => {
    expect(ids("payment", { payMode: "qr" })).toEqual(["payment_qr_merchant", "payment_qr_gambling"]);
    expect(rows("payment", { payMode: "qr" })).toHaveLength(1);
  });
  test("App lookup mode shows the lookup chips", () => {
    expect(ids("app", { appMode: "name" })).toEqual(["app_listed_kreditbee", "app_listed_gocredit", "app_listed_stashfin", "app_unlisted_ganesh", "app_cant_judge"]);   // was ["app_cant_judge"] until D38
    expect(rows("app", { appMode: "name" })).toHaveLength(1);
    const labels = [...rows("app", { appMode: "name" })[0][0].matchAll(/<button\b[^>]*>(.*?)<\/button>/gs)].map((m) => textOf(m[1]));
    expect(labels).toEqual(["Loan app: KreditBee", "Loan app: GoCredit", "Loan app: Stashfin", "Loan app: Ganesh Fast Personal Loan", "Unlisted app name"]);
    for (const label of labels) expect(label).not.toMatch(/\bsafe\b|suspicious|likely scam|warning signs|judge/i);
  });
  test("D38: the loan-app chips fill the lookup box with their exact text and select Look up an app", () => {
    const set = Object.fromEntries(samplesFor("app", { kind: "sms", appMode: "name" }).map((s) => [s.id, s.set]));
    expect(set.app_listed_kreditbee).toEqual({ appMode: "name", appName: "KreditBee" });
    expect(set.app_listed_gocredit).toEqual({ appMode: "name", appName: "GoCredit" });
    expect(set.app_listed_stashfin).toEqual({ appMode: "name", appName: "Stashfin: Personal Loan, Bonds" });
    expect(set.app_unlisted_ganesh).toEqual({ appMode: "name", appName: "com.ganeshfast.personal.loan.app" });
    expect(set.app_cant_judge).toEqual({ appMode: "name", appName: "Example Local Services" });
  });
  test("App file modes: no chips and no Try a sample label", () => {
    for (const appMode of ["questionnaire", "upload"] as const) {
      expect(ids("app", { appMode })).toEqual([]);
      expect(home("app", { appMode })).not.toContain("Try a sample");
      expect(rows("app", { appMode })).toHaveLength(0);
    }
  });
});

describe("T2 what the Check button sends", () => {
  test("SMS: the text as typed; email: subject + blank line + body (until W7); nothing else of the email", () => {
    expect(textToCheck("message", { ...NO_INPUTS, sms: " hello\nthere " })).toBe(" hello\nthere ");
    // D37: the old Subject "Hi" and Body "Body text" fields are the one box's "Subject: Hi" line and the text after it.
    const email = { ...NO_INPUTS, kind: "email", email: "Subject: Hi\n\nBody text", from: "a@b.c", attachments: "x.apk", headers: "H: 1" } as Inputs;
    expect(textToCheck("message", email)).toBe("Hi\n\nBody text");
    expect(emailText("  ", "only body")).toBe("only body");
  });
  test("Link: one line, trimmed", () => expect(textToCheck("link", { ...NO_INPUTS, link: "  https://x.example/a  " })).toBe("https://x.example/a"));
  test("Payment keeps text; App never becomes underlined message text", () => {
    const all = { ...NO_INPUTS, upi: " refund.desk@ybl ", appName: " SBI ", fileName: "a.apk" };
    expect(textToCheck("payment", all)).toBe("refund.desk@ybl");
    expect(textToCheck("payment", { ...all, payMode: "qr" })).toBe("");
    expect(textToCheck("app", all)).toBe("");
    expect(textToCheck("app", { ...all, appMode: "questionnaire" })).toBe("");
  });
});

describe("T3 Check something else", () => {
  test("clears what was checked, keeps the other tabs' text and the modes", () => {
    const i = { ...NO_INPUTS, sms: "s", link: "l", upi: "u", email: "Subject: x\n\ny", attachments: "a", messageMode: "shot" } as Inputs;   // D37: one email box
    expect(clearChecked("link", i)).toEqual({ ...i, link: "" });
    expect(clearChecked("message", i)).toEqual({ ...i, sms: "" });
    expect(clearChecked("message", { ...i, kind: "email" })).toEqual({ ...i, kind: "email", email: "", attachments: "" });
  });
});

test("T4 the first link in a screenshot's text", () => {
  expect(firstLink("Update now: sbi-kyc-update.top/login and then www.other.in")).toBe("sbi-kyc-update.top/login");
  expect(firstLink("go to https://a.example/x?y=1 today")).toBe("https://a.example/x?y=1");
  expect(firstLink("no link in this one")).toBeNull();
});

test("T5 only the upload mode has a file control and drop target, even with complete answers", () => {
  for (const appMode of ["name", "questionnaire", "upload"] as const) {
    const html = home("app", { appMode, deliverySource: "whatsapp", context: "kyc" });
    expect(html.includes('type="file"')).toBe(appMode === "upload");
    expect(html.includes('data-drop')).toBe(appMode === "upload");
    expect(html).not.toMatch(/<input[^>]*id="apk-upload"[^>]*accept=/);
  }
});

describe("T6 the tabs and panels", () => {
  test("WAI-ARIA: a tablist of four tabs, one selected and in the Tab order, each controlling its own tabpanel", () => {
    for (const k of TABS) {
      const html = home(k);
      expect(html).toContain('role="tablist"');
      const tabs = [...html.matchAll(/<button[^>]*role="tab"[^>]*>/g)].map((m) => m[0]);
      expect(tabs).toHaveLength(4);
      for (const t of TABS) {
        const b = tabs.find((x) => x.includes(`id="tab-${t}"`))!;
        expect(b).toContain(`aria-controls="panel-${t}"`);
        expect(b).toContain(`aria-selected="${t === k}"`);
        expect(b).toContain(`tabindex="${t === k ? 0 : -1}"`);
        expect(html).toMatch(new RegExp(`role="tabpanel" id="panel-${t}" aria-labelledby="tab-${t}"`));
      }
      expect([...html.matchAll(/role="tabpanel"[^>]* hidden/g)]).toHaveLength(3);
    }
  });
  test("SMS / Email: paste text and screenshot modes, an Email toggle with one email box and the optional details", () => {
    const sms = home("message");
    expect(sms).toContain('id="msg"');
    expect(sms).not.toContain('id="em-text"');   // D37: the Subject and Body fields (em-subj, em-body) are one box, em-text
    const email = home("message", { kind: "email" });
    expect(email).toContain('id="em-text"');
    expect(email).not.toContain('id="em-subj"');
    expect(email).not.toContain('id="em-body"');
    expect(textOf(email)).toContain("Sender, reply-to, attachments and headers");
    expect(email).toMatch(/<details class="more">/);
    expect(email).not.toMatch(/<details[^>]* open/);
    expect(textOf(email)).toContain("Check email");
    expect(textOf(home("message", { messageMode: "shot" }))).toContain("Choose a screenshot of the message");
  });
  test("Link: one line, a visible label, not spell-checked", () => {
    const html = home("link");
    expect(html).toMatch(/<label class="lbl" for="url">The link<\/label>/);
    expect(html).toMatch(/<input id="url"[^>]*inputMode="url"[^>]*autoCapitalize="off"[^>]*spellCheck="false"/i);
    expect(textOf(html)).toContain("Check link");
  });
  test("Payment: typed IDs and inline screenshot input expose the correct input and disable Check until ready", () => {
    const html = home("payment");
    expect(textOf(html)).toContain("UPI ID or payment request");
    expect(textOf(html)).not.toContain("Did you start this payment?");
    for (const upi of ["shop@ybl", " UPI://pay?pa=shop@ybl&pn=Shop&am=100 ", "upi://pay?pn=Shop"])
      expect(textOf(home("payment", { upi, started: "yes" }))).not.toContain("Did you start this payment?");
    expect(textOf(home("payment", { upi: "Rs 500 payment request from shop@ybl, Approve / Decline" }))).toContain("Did you start this payment?");
    expect(NOT_BUILT.payment).toBeUndefined();
    expect(textOf(html)).not.toMatch(/not built yet/);
    expect(html).toMatch(/<button class="go" type="button" disabled=""/);
    const modes = [...html.matchAll(/<button[^>]*class="segbtn[^>]*>(.*?)<\/button>/gs)].map((m) => textOf(m[1]));
    expect(modes).toEqual(["UPI ID or payment request", "QR code"]);
    expect(textOf(html)).not.toContain("Screenshot");
    const shot = home("payment", { payMode: "type", upi: "typed@ybl" });
    expect(textOf(shot)).toContain("Read from a screenshot");
    expect(textOf(shot)).not.toContain("Show me what to do");
    expect(shot).toMatch(/<input[^>]*type="file" accept="image\/png,image\/jpeg,image\/webp" hidden=""/);
    expect(shot).toContain('data-drop="true"');
    expect(shot).toContain('id="upi"');
    expect(textOf(shot)).not.toMatch(/not built yet/);
    expect(shot).toMatch(/<button class="go" type="button">Check payment/);
  });
  test("App: lookup and questionnaire, no Screenshot or placeholder; required answers control submission", () => {
    for (const appMode of ["name", "questionnaire"] as const) {
      const html = home("app", { appMode });
      expect(textOf(html)).toContain("Look up an app");
      expect(textOf(html)).not.toContain("How did you get it?");
      expect(textOf(html.slice(html.indexOf('id="panel-app"'), html.indexOf('class="ex"')))).not.toContain("Screenshot");
      expect(textOf(html)).not.toMatch(/not built yet|file is read/);
      expect(html).toMatch(/<button class="go" type="submit" disabled=""/);
    }
    const answers = home("app", { appMode: "questionnaire", deliverySource: "whatsapp", context: "kyc" });
    expect(answers).toContain('id="app-source"');
    expect(answers).toContain('id="app-context"');
    expect(answers).not.toMatch(/<button class="go" type="submit" disabled/);
    expect(textOf(answers)).toContain("No file was analysed.");
  });
});
