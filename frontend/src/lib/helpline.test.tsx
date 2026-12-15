import { describe, expect, test } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { CALL_URL, canGetHelp, CYBERCRIME_URL } from "./helpline";
import Helpline from "../components/Helpline";
import WhatToDo from "../components/WhatToDo";
import * as lib from "./helpline";

// npm test. H1 covers when the helpline row appears. H7 covers its links, wording and markup.

describe("H1 who gets the row", () => {
  test("canGetHelp: suspicious and likely_scam only", () => {
    expect(["likely_scam", "suspicious", "no_warning_signs", "cant_judge", "promotional"].map((l) => canGetHelp(l as never)))
      .toEqual([true, true, false, false, false]);
  });
  test("WhatToDo shows the row, with no toggle, on a warning level only, under the steps", () => {
    for (const level of ["likely_scam", "suspicious"] as const) {
      const html = renderToStaticMarkup(<WhatToDo advice={["a"]} level={level} tip={null} />);
      expect(html).toContain("Cyber crime helpline");
      expect(html).toContain('href="tel:1930"');
      expect(html).toContain('href="https://cybercrime.gov.in"');
      expect(html).not.toContain("Get help");
      expect(html).not.toContain("aria-expanded");
      expect(html.indexOf("steplist")).toBeLessThan(html.indexOf("helprow"));
    }
    for (const level of ["no_warning_signs", "cant_judge", "promotional"] as const) {
      const html = renderToStaticMarkup(<WhatToDo advice={["a"]} level={level} tip={null} />);
      expect(html).not.toContain("1930");
      expect(html).not.toContain("helprow");
    }
  });
});

describe("H7 the helpline row", () => {
  test("the two official links", () => {
    expect(CALL_URL).toBe("tel:1930");
    expect(CYBERCRIME_URL).toBe("https://cybercrime.gov.in");
  });
  test("English wording, the first-hour hint only as aria-label and title of the Call button", () => {
    const html = renderToStaticMarkup(<Helpline />);
    expect(html).toContain("Cyber crime helpline");
    expect(html).toContain(">Call 1930<");
    expect(html).toContain("File a complaint on cybercrime.gov.in<span class=\"arrow\"");
    expect(html).toContain('aria-label="Call 1930. If money was lost, call within one hour so the bank can hold the funds."');
    expect(html).toContain('title="If money was lost, call within one hour so the bank can hold the funds."');
    expect(html).not.toContain("Chakshu");
  });
  test("the helpline row has no language switch", () => {
    const html = renderToStaticMarkup(<Helpline />);
    expect(html).not.toMatch(/\bclass="[^"]*\bhelplangbtn\b/);
    expect(html).not.toContain('aria-label="Language"');
  });
  test("dropped features are gone from the module (the user's decision, do not re-add)", () => {
    for (const gone of ["maskPii", "defang", "reportableMessage", "linkQuotes", "CHAKSHU_URL", "helpOrder", "buildNote", "whatsappUrl", "smsUrl", "shareableMessage"])
      expect(gone in lib, gone).toBe(false);
  });
});
