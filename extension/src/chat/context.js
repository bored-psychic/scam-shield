// Only locally written sentences can cross the report boundary. Some detector
// titles interpolate the sender or domain, even when evidence.quote is absent.
const reasons = new Map([
  ["The shop does not offer cash on delivery, so you must pay before anything is shipped.", "The shop accepts prepaid orders only."],
  ["The shop asks you to contact it on WhatsApp.", "The shop uses WhatsApp for contact."],
  ["The page does not show the seller's legal name or a grievance officer, which Indian e-commerce rules require.", "The page does not name the seller or a grievance officer."],
  ["The sender name shows a different address from the From address.", "The displayed sender name and sending address do not match."],
  ["The sender address uses look-alike letters to imitate another domain.", "The sender address uses letters that imitate another domain."],
  ["The link looks like known phishing links", "The address resembles links used to steal information."],
  ["The link looks somewhat like phishing links", "Parts of the address resemble links used to steal information."],
  ["Pushes you to act quickly", "The item urges you to act quickly."],
  ["Asks for money or payment details", "The item requests money or payment details."],
  ["Asks you to share an OTP, PIN or CVV", "The item asks you to share a private security code."],
  ["Asks you to share a password", "The item asks for a password."],
  ["Tells you to keep this secret or delete it", "The item asks you to keep it secret or delete it."],
  ["The wording is very similar to known scam messages", "The wording closely resembles known scam messages."],
  ["The wording is somewhat similar to known scam messages", "Parts of the wording resemble known scam messages."],
  ["Shortened link: its real destination is hidden", "The shortened link hides its destination."],
  ["The shop states that it gives no refunds or returns under any condition, which is common in fake online shops.", "The shop rules out all refunds and returns."],
  ["The seller requests advance payment for a cash-on-delivery order, for which payment is due at delivery.", "The seller requests payment before delivery for a cash-on-delivery order."]
]);
const advice = new Map([
  ["Pay only through the site's checkout, never by direct UPI transfer to a person.", "Pay only through the site's checkout, not by direct transfer to a person."],
  ["Before paying, look for the seller's legal name, address and grievance officer on the site.", "Look for the seller's legal name and grievance officer before paying."],
  ["Don't reply, click the link or call back.", "Do not reply, click the link or call back."],
  ["Don't click the link or share any code yet.", "Do not click the link or share a code."],
  ["Never share an OTP, PIN or CVV. No bank, police or company will ask for it.", "Keep your one-time password, PIN and card security code private."],
  ["Still never share an OTP, PIN or CVV, even with senders that look genuine.", "Keep your one-time password, PIN and card security code private."],
  ["If you paid or shared details, call 1930 now.", "If you paid or shared details, call 1930 now."],
  ["Contact the company through its official app or the number on your card, not the one in the message.", "Use the official app or the number on your card to contact the company."],
  ["Do not pay, share details or install anything the message asks for.", "Do not pay, share details or install anything the item asks for."],
  ["If you're unsure, verify with the sender through an official channel.", "Contact the sender through an official channel."],
  ["Do not pay any advance for a cash-on-delivery order.", "Do not pay in advance for a cash-on-delivery order."],
  ["Do not open attachments or links you were not expecting. Contact the company through its official website or app.", "Contact the company through its official website or app before opening unexpected attachments or links."],
  ["Never share an OTP or PIN, even with a registered sender.", "Keep your one-time password and PIN private."],
  ["Do not enter a password, OTP, PIN, card number or bank details on this page.", "Do not enter a password, OTP, PIN, card number or bank details on the page."],
  ["If the page claims to be a bank, government office, courier or known brand, close it and type the official address yourself.", "If the page claims to be a bank, government office, courier or known brand, close it and type the official address yourself."],
  ["Do not install any app or file offered by this page.", "Do not install any app or file offered by the page."]
]);
const ids = new Set(["shop.prepaid_only", "shop.whatsapp_contact", "shop.no_seller_identity", "rule.otp_request", "rule.pin_to_receive", "model.text", "model.url", "link.shortener", "tactic.urgency", "tactic.payment", "tactic.isolation", "rule.shop_cod_advance", "rule.shop_no_refund", "rule.email_sender_homograph", "rule.email_display_mismatch"]);
export const levels = {likely_scam: "Likely scam", suspicious: "Suspicious", promotional: "Promotional", cant_judge: "Cannot judge", no_warning_signs: "No warning signs found"};

export function projectReport(report, kind, sources) {
  const normalize = text => text.normalize("NFKC").toLowerCase().replace(/\s+/g, " ");
  const inputs = sources.filter(Boolean).map(normalize);
  function overlaps(line) {
    const value = normalize(line);
    for (let i = 0; i + 20 <= value.length; i++) {
      if (inputs.some(input => input.includes(value.slice(i, i + 20)))) return true;
    }
    return false;
  }
  function approved(lines, catalog) {
    return lines.filter(line => catalog.has(line) && !overlaps(line))
      .map(line => catalog.get(line)).filter(line => !overlaps(line));
  }
  return {
    english: report.meta?.lang === "en",
    kind: ["message", "page", "email", "link"].includes(kind) ? kind : "message",
    level: Object.hasOwn(levels, report.level) ? report.level : "cant_judge",
    reasons: approved(report.reasons, reasons), advice: approved(report.advice, advice),
    evidence_ids: report.evidence.map(e => e.id).filter(id => ids.has(id))
  };
}

// Local-only rolling fingerprints. A collision chooses a template. Include
// complete short fields too, so pasting a short checked link is covered.
function visitWindows(text, width, visit) {
  let hash = 0, factor = 1;
  for (let i = 0; i < width; i++) factor = Math.imul(factor, 31);
  for (let i = 0; i < text.length; i++) {
    hash = (Math.imul(hash, 31) + text.charCodeAt(i)) | 0;
    if (i >= width) hash = (hash - Math.imul(text.charCodeAt(i - width), factor)) | 0;
    if (i + 1 >= width && visit(hash)) return true;
  }
  return false;
}
const canonical = s => s.normalize("NFKC").toLowerCase().replace(/\s+/g, " ").trim();
export function fingerprints(sources) {
  const groups = {};
  for (const source of sources.filter(Boolean)) {
    const text = canonical(source);
    if (!text) continue;
    const width = Math.min(20, text.length);
    const hashes = groups[width] ||= new Set();
    visitWindows(text, width, hash => { hashes.add(hash); });
  }
  return Object.fromEntries(Object.entries(groups).map(([width, hashes]) => [width, [...hashes]]));
}
export function repeatsItem(question, groups) {
  const text = canonical(question);
  return Object.entries(groups).some(([width, values]) => {
    const hashes = new Set(values);
    return visitWindows(text, Number(width), hash => hashes.has(hash));
  });
}
