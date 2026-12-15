import { describe, expect, test } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import LendingRights from "../components/LendingRights";
import type { Report } from "../types/report";
import apps from "./__fixtures__/apps.json";
import apks from "./__fixtures__/apk.json";

const lookup = (label: string) => structuredClone(apps.find((f) => f.label === label)!.report) as unknown as Report;
const apk = () => structuredClone(apks.find((f) => f.label === "apk-likely")!.report) as unknown as Report;
const render = (r: Report) => renderToStaticMarkup(<LendingRights report={r} />).replace(/&#x27;/g, "'");
const heading = "Your rights under RBI's Digital Lending Directions, 2025";
const recognised = "Recognised: listed in RBI's directory of lending apps deployed by regulated entities.";

describe("RBI lending information", () => {
  test.each(["rbi-listed", "rbi-package", "rbi-dated"])("listed lookup %s shows the badge and rights", (name) => {
    const r = lookup(name), original = JSON.stringify(r), html = render(r);
    expect(html).toContain("Listed in RBI's Digital Lending Apps directory");
    expect(html).toContain("Lenders report these apps to RBI. RBI does not verify or endorse them.");
    expect(html).toContain(heading);
    expect((html.match(/<li>/g) ?? [])).toHaveLength(5);
    for (const right of [
      "The loan must be paid into your own bank account, and repayments must go directly to the lender's bank account. Do not repay to a personal UPI ID or an agent.",
      "You should receive a Key Fact Statement that shows the annual percentage rate (APR) and all charges.",
      "During the cooling-off period (at least one day) you can exit the loan by repaying the principal and the proportionate APR. The lender may keep a reasonable one-time processing fee.",
      "Lending apps must not access your files and media, contact list or call logs. Camera, microphone or location may be used once, with your consent, for onboarding or KYC.",
      "The app must show the lender's grievance officer. If you get no reply within 30 days, or the reply does not resolve your complaint, you can complain on RBI's CMS portal (cms.rbi.org.in).",
    ]) expect(html).toContain(right);
    expect(html).toContain("Source: Reserve Bank of India (Digital Lending) Directions, 2025.");
    expect(html).not.toContain("href=");
    expect(html).not.toMatch(/\bsafe\b/i);
    expect(JSON.stringify(r)).toBe(original);
    expect(html.includes("copy dated 2026-11-07")).toBe(name === "rbi-dated");
  });
  test("an APK package match shows the origin caveat and retains warnings", () => {
    const r = apk();
    r.details!.facts.find((f) => f.key === "rbi")!.value = recognised;
    r.details!.facts.find((f) => f.key === "rbi")!.status = "ok";
    const before = JSON.stringify(r), html = render(r);
    expect(html).toContain("The package name matches a listed app, but this file's origin is not verified. Install lending apps only from Google Play.");
    expect(html).toContain(heading);
    expect(html).not.toContain("Lenders report these apps to RBI.");
    expect(JSON.stringify(r)).toBe(before);
  });
  test("loan evidence alone shows rights, while unlisted and unchecked unrelated apps do not", () => {
    const loan = apk();
    expect(render(loan)).toContain(heading);
    expect(render(loan)).not.toContain("Listed in RBI's Digital Lending Apps directory");
    expect(render(lookup("rbi-unlisted"))).toBe("");
    const unrelated = apk();
    unrelated.evidence = unrelated.evidence.filter((e) => !["apps.loan_profile", "apps.loan_answer", "apps.advance_fee_answer", "apps.rbi_unlisted", "apps.dex_contacts_network"].includes(e.id));
    expect(render(unrelated)).toBe("");
  });
  test("a label-only match and a skipped RBI fact never claim a package match", () => {
    const r = apk(), fact = r.details!.facts.find((f) => f.key === "rbi")!;
    fact.status = "ok";
    // advice.RBI_MISSING since D38 (was "... This is not proof of a problem."), plus the APK path's label-only suffix
    fact.value = "Not found in the supplied RBI copy. RBI's directory lists digital lending apps only; an unlisted loan app is a major warning sign. A label also matches; labels can be copied and do not verify identity.";
    expect(render(r)).not.toContain("The package name matches a listed app");
    fact.value = recognised;
    fact.status = "skipped";
    expect(render(r)).not.toContain("The package name matches a listed app");
  });
});
