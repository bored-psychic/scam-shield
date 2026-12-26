import type { Evidence } from "../types/report";

// Proposed reason hints from the final design. Unmapped findings retain the report explanation.
const hints: Record<string, string> = {
  "Asks you to share an OTP, PIN or CVV": "No bank, police or company will ask for one.",
  "The link looks like known phishing links": "Read as text only. It was not opened.",
  "Claims to be from a bank, government body or company": "Check with the company through its official app.",
  "Asks for money or payment details": "An OTP can approve a payment from your account.",
  "Mentions a bank, government body or company": "Normal in genuine bank alerts.",
  "Mentions money or payments": "Normal in genuine bank alerts.",
  "The wording does not resemble known scam messages": "Checked against known scam messages.",
  "Too little text to judge": "Paste the whole message, including the sender.",
  "The manifest combines contacts, SMS and additional personal-data access.": "A loan does not need your contacts or messages.",
  "Your answer says personal-data access was requested before loan approval.": "A real lender does not ask for this before approval.",
  "The manifest requests access to read or receive SMS.": "SMS access can read the codes your bank sends you.",
  "Approving a payment request sends money from your account. It never receives money.": "Receiving money never needs your UPI PIN or an approval.",
  "Free-hosted site with a brand or scam word in its name": "Anyone can publish a site on a free hosting service.",
};

export function reasonHint(reason: string, target: Evidence | null) {
  // The wording check's own detail is a raw score with its cut-offs, which means nothing to a reader.
  if (target?.id === "model.text") return "Checked against known scam messages.";
  if (reason.startsWith("Uses the name ") && reason.includes("but the site")) return "Check the owner in the website details.";
  // The API marks names in a link's detail with backticks (`vercel.app`). They are not part of the text to read.
  const detail = target?.module === "links" ? target.detail.replace(/`([^`]*)`/g, "$1") : target?.detail;
  return hints[reason] ?? detail ?? "See the details of this check.";
}
