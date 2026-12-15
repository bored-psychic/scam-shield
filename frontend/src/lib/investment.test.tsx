import { describe, expect, test } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import type { Report } from "../types/report";
import { INVEST_ADVICE, INVEST_HEADING, INVEST_PREFIX, INVEST_REASONS, INVEST_TAGS, isInvestAdvice } from "./investment";
import { reasonTargets } from "./evidence";
import WhatToDo from "../components/WhatToDo";
import WhyPanel from "../components/WhyPanel";
import raw from "./__fixtures__/reports.json";

// npm test. The investment-scam rules A1-A12 in the UI (2026-10-25, docs/plans/investment_scams.md Phase A), on real Reports from the Python checker
// (frontend/scripts/dump_fixture.py: the "invest-*" and "demo-d04" / "demo-d07" entries).
//   N1 every rule has an English reason that matches the API
//   N2 the investment card: shown above the steps iff the API added the SEBI line, never as a numbered step
//   N3 the Why reasons are shown as sent
type Fixture = { label: string; text: string; report: Report };
const FIXTURES = raw as unknown as Fixture[];
const fx = (label: string) => {
  const f = FIXTURES.find((x) => x.label === label);
  if (!f) throw new Error(`fixture ${label} missing: rerun frontend/scripts/dump_fixture.py`);
  return f.report;
};
const SEBI_LINE = "SEBI-registered brokers and advisers collect UPI payments only through IDs with the @valid handle (for example name.brk@validhdfc), and never promise guaranteed returns. Check any adviser at sebi.gov.in before paying.";

describe("N1 investment rule reasons", () => {
  const ids = Object.keys(INVEST_REASONS);
  test("twelve rules, each with an English reason within the title limit", () => {
    expect(ids).toHaveLength(12);
    expect(Object.keys(INVEST_TAGS).sort()).toEqual([...ids].sort());
    for (const id of ids) {
      const r = INVEST_REASONS[id];
      expect(id.startsWith(INVEST_PREFIX)).toBe(true);
      expect(r.length).toBeGreaterThan(10);
      expect(r.length).toBeLessThanOrEqual(120);   // the contract's title limit
    }
  });
  test("the English reasons and tags are the ones the API sends (real Reports)", () => {
    const seen = new Set<string>();
    for (const f of FIXTURES) {
      for (const e of f.report.evidence.filter((e) => e.id.startsWith(INVEST_PREFIX))) {
        seen.add(e.id);
        expect(INVEST_REASONS[e.id], e.id).toBeDefined();
        expect(e.title).toBe(INVEST_REASONS[e.id]);
        expect(e.tag).toBe(INVEST_TAGS[e.id]);
        expect(e.quote).not.toBeNull();
      }
    }
    expect(seen.size).toBeGreaterThanOrEqual(5);   // the fixtures exercise several rules
  });
  test("the three examples the user named read as asked", () => {
    expect(INVEST_REASONS["rule.invest_guaranteed"]).toBe("Promises guaranteed returns. No real investment can guarantee returns.");
    expect(INVEST_REASONS["rule.invest_vip_group"]).toBe("Invites you to a paid or VIP tips group.");
    expect(INVEST_REASONS["rule.invest_upi"]).toBe("Asks for investment money to a UPI ID that is not a SEBI @valid ID.");
  });
});

describe("N2 the investment card", () => {
  test("the API's advice line is the card's English text, and only that line is the card", () => {
    expect(INVEST_ADVICE).toBe(SEBI_LINE);
    expect(isInvestAdvice(SEBI_LINE)).toBe(true);
    expect(isInvestAdvice("Don't reply, click the link or call back.")).toBe(false);
  });
  test("a Report whose rule fired carries the line first, and it is the card, not a step", () => {
    const rep = fx("invest-vip-group-tips");
    expect(rep.advice[0]).toBe(SEBI_LINE);
    const html = renderToStaticMarkup(<WhatToDo advice={rep.advice} level={rep.level} tip={null} />);
    expect(html).toContain('class="investcard"');
    expect(html).toContain(SEBI_LINE);
    expect(html).toContain(INVEST_HEADING);
    expect(html.match(/<li>/g)).toHaveLength(rep.advice.length - 1);
    expect(html.indexOf("investcard")).toBeLessThan(html.indexOf("steplist"));
    expect(html).toContain("Cyber crime helpline");   // the helpline row is still under the steps
  });
  test("the English helpline and investment wording is unchanged", () => {
    const rep = fx("invest-vip-group-tips");
    const html = renderToStaticMarkup(<WhatToDo advice={rep.advice} level={rep.level} tip={null} />);
    expect(html).toContain(`<aside class="investcard" lang="en" aria-label="Before you invest"><b>Before you invest</b><p>${SEBI_LINE}</p></aside>`);
    expect(html).toContain('lang="en">Cyber crime helpline</span>');
    expect(html).toContain('aria-label="Call 1930. If money was lost, call within one hour so the bank can hold the funds." title="If money was lost, call within one hour so the bank can hold the funds.">Call 1930</a>');
    expect(html).toContain('>File a complaint on cybercrime.gov.in<span class="arrow" aria-hidden="true">↗</span></span>');
    expect(INVEST_REASONS).toEqual({
      "rule.invest_upi": "Asks for investment money to a UPI ID that is not a SEBI @valid ID.",
      "rule.invest_sebi_claim": "Claims to be SEBI registered but gives no registration number.",
      "rule.invest_guaranteed": "Promises guaranteed returns. No real investment can guarantee returns.",
      "rule.invest_pay_to_withdraw": "Asks you to pay a fee or tax before you can withdraw your money.",
      "rule.invest_vip_group": "Invites you to a paid or VIP tips group.",
      "rule.invest_credentials": "Asks for your trading login or offers to run your account.",
      "rule.invest_task_pay": "Promises daily pay for simple online tasks.",
      "rule.invest_task_prepaid": "Asks for a deposit to unlock tasks or higher levels.",
      "rule.invest_app": "Asks you to install a trading app from a link.",
      "rule.invest_ipo_allotment": "Offers IPO pre-allotment or an institutional account through a group or app.",
      "rule.invest_celebrity": "Uses a minister's or celebrity's name to promote an investment.",
      "rule.invest_crypto": "Asks you to deposit or pay in crypto to earn or trade.",
    });
  });
  test("no card without the line: other reports, and a no-warning verdict", () => {
    for (const label of ["otp-share-kyc", "invest-sebi-valid-template", "invest-valid-id-pay", "bank-example"]) {
      const rep = fx(label);
      expect(rep.advice.some(isInvestAdvice), label).toBe(false);
      expect(renderToStaticMarkup(<WhatToDo advice={rep.advice} level={rep.level} tip={null} />)).not.toContain("investcard");
    }
  });
  test("the line is on every report whose rule fired, and on none whose rule did not", () => {
    for (const f of FIXTURES) {
      const fired = f.report.evidence.some((e) => e.id.startsWith(INVEST_PREFIX));
      expect(f.report.advice.some(isInvestAdvice), f.label).toBe(fired);
      if (fired) expect(["suspicious", "likely_scam"]).toContain(f.report.level);   // the rules raise to at least Suspicious
    }
  });
  test("the rules do not fire on SEBI's own @valid template or a genuine broker's @valid payment line", () => {
    for (const label of ["invest-sebi-valid-template", "invest-valid-id-pay"]) {
      expect(fx(label).evidence.filter((e) => e.id.startsWith(INVEST_PREFIX)), label).toEqual([]);
    }
  });
});

describe("N3 the Why reasons", () => {
  const rep = fx("demo-d07");   // A3 + A5 (two investment reasons) and the model's wording line
  const targets = reasonTargets(rep);
  test("English: the reasons as sent", () => {
    const html = renderToStaticMarkup(<WhyPanel reasons={rep.reasons} targets={targets} pointable={rep.reasons.map(() => false)} onPoint={() => {}} />);
    for (const r of rep.reasons) expect(html).toContain(r.replace("'", "&#x27;"));
    expect(html).toContain("The wording is very similar to known scam messages");
  });
  test("an unknown or missing evidence keeps the sent text", () => {
    for (const target of [null, { ...rep.evidence[0], id: "rule.otp_request" }]) {
      const html = renderToStaticMarkup(<WhyPanel reasons={["sent"]} targets={[target]} pointable={[false]} onPoint={() => {}} />);
      expect(html).toContain("<span>sent</span>");
    }
  });
});
