// English titles and radar tags for the investment-scam rules A1-A12. The fixture tests check these against the API.

/** The Evidence id prefix of every rule in this file. A Report has the investment card exactly when one of its evidence ids starts with it. */
export const INVEST_PREFIX = "rule.invest_";

export const INVEST_REASONS: Record<string, string> = {
  "rule.invest_upi": "Asks for investment money to a UPI ID that is not a SEBI @valid ID.",   // A1
  "rule.invest_sebi_claim": "Claims to be SEBI registered but gives no registration number.",   // A2
  "rule.invest_guaranteed": "Promises guaranteed returns. No real investment can guarantee returns.",   // A3
  "rule.invest_pay_to_withdraw": "Asks you to pay a fee or tax before you can withdraw your money.",   // A4
  "rule.invest_vip_group": "Invites you to a paid or VIP tips group.",   // A5
  "rule.invest_credentials": "Asks for your trading login or offers to run your account.",   // A6
  "rule.invest_task_pay": "Promises daily pay for simple online tasks.",   // A7
  "rule.invest_task_prepaid": "Asks for a deposit to unlock tasks or higher levels.",   // A8
  "rule.invest_app": "Asks you to install a trading app from a link.",   // A9
  "rule.invest_ipo_allotment": "Offers IPO pre-allotment or an institutional account through a group or app.",   // A10
  "rule.invest_celebrity": "Uses a minister's or celebrity's name to promote an investment.",   // A11
  "rule.invest_crypto": "Asks you to deposit or pay in crypto to earn or trade.",   // A12
};

/** Short radar labels, English only (the radar is not translated). Equal to the API's Evidence.tag; here for the test that keeps the two in step. */
export const INVEST_TAGS: Record<string, string> = {
  "rule.invest_upi": "Non-@valid UPI", "rule.invest_sebi_claim": "SEBI claim", "rule.invest_guaranteed": "Guaranteed returns",
  "rule.invest_pay_to_withdraw": "Pay to withdraw", "rule.invest_vip_group": "VIP tips group", "rule.invest_credentials": "Login sharing",
  "rule.invest_task_pay": "Task pay promise", "rule.invest_task_prepaid": "Prepaid task", "rule.invest_app": "Install app",
  "rule.invest_ipo_allotment": "IPO allotment", "rule.invest_celebrity": "Celebrity scheme", "rule.invest_crypto": "Crypto deposit",
};

/** The exact SEBI advice line the API adds to Report.advice when an investment-scam rule fires. */
export const INVEST_ADVICE = "SEBI-registered brokers and advisers collect UPI payments only through IDs with the @valid handle (for example name.brk@validhdfc), and never promise guaranteed returns. Check any adviser at sebi.gov.in before paying.";
export const INVEST_HEADING = "Before you invest";

/** Whether this advice line is the investment card's. */
export const isInvestAdvice = (line: string): boolean => line === INVEST_ADVICE;

/** The SEBI line cut down for the What to do tile; the opened tile shows the full card. */
export const INVEST_STEP = "Check any adviser at sebi.gov.in before paying. Registered advisers never promise guaranteed returns.";

/** The What to do tile's steps: the SEBI line in its short form, after the immediate steps and before the "call 1930" one. Other advice is as sent. */
export function tileSteps(advice: string[]): string[] {
  if (!advice.some(isInvestAdvice)) return advice;
  const steps = advice.filter((a) => !isInvestAdvice(a));
  const call = steps.findIndex((a) => a.includes("1930"));
  steps.splice(call < 0 ? steps.length : call, 0, INVEST_STEP);
  return steps;
}
