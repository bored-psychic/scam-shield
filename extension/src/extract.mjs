export const selectors = {
  "sensitive": "input[type=\"password\" i], [autocomplete^=\"cc-\" i]",
  "excluded": "script,style,template,noscript,input,textarea,select,button,iframe,object,canvas,svg,[hidden],[inert],[aria-hidden=true i],[contenteditable]:not([contenteditable=false i])",
  "shopify": 'script[src*="cdn.shopify.com" i],link[href*="cdn.shopify.com" i],meta[name="shopify-checkout-api-token" i]',
  "hiddenButton": "[hidden],[inert],[aria-hidden=true i],[contenteditable]:not([contenteditable=false i])",
  "footer": "footer,[role=contentinfo]",
  "hiddenField": "[hidden]",
  "unrendered": "script,style,template,noscript,iframe,object,canvas,svg",
  "paragraph": "p",
  "subject": "h2.hP",
  "body": ".adn .a3s",
  "container": ".adn",
  "sender": ".gD[email]"
};

// Chrome serialises this function into the isolated world. All selectors live here.
// The optional document and style reader allow fixtures to exercise the same traversal.
export function extract(mode, selectors, doc = document, styleOf = getComputedStyle) {
  const gmail = mode === "email";
  const {hostname} = doc.location;
  const fail = () => ({error: "The open Gmail message could not be identified. Please select its text instead."});
  if (gmail !== (hostname === "mail.google.com"))
    return {error: "The active page changed. Please try again."};
  // D47: only a field that is rendered refuses the page. A field that is not shown (display:none or [hidden] on it or an ancestor,
  // content-visibility:hidden, visibility hidden) is ignored. Anything less certain (aria-hidden, inert, opacity 0, off-screen) still refuses.
  function shown(field) {
    for (let node = field; node; node = node.parentElement) {
      const s = styleOf(node);
      if (node.matches(selectors.hiddenField) || s.display === "none" || (s.contentVisibility || s["content-visibility"]) === "hidden") return false;
    }
    const visibility = styleOf(field).visibility;
    return visibility !== "hidden" && visibility !== "collapse";
  }
  if (!gmail && [...doc.querySelectorAll(selectors.sensitive)].some(shown))
    return {error: "This page contains a password or payment card field. Please select the relevant text instead."};

  const excluded = selectors.excluded;
  function hidden(el, selector = excluded) {
    if (el.matches(selector)) return true;
    const s = styleOf(el);
    return s.display === "none" || s.visibility === "hidden" || s.visibility === "collapse" ||
      s.contentVisibility === "hidden" || s.opacity === "0";
  }
  function visible(el) {
    for (; el; el = el.parentElement) if (hidden(el)) return false;
    return true;
  }
  let whatsappLink = false, shopifyLink = false;
  // A closed details element renders only its first summary.
  const rendered = el => el.tagName === "DETAILS" && !el.open
    ? [...el.childNodes].filter(n => n.tagName === "SUMMARY").slice(0, 1)
    : [...el.childNodes];
  const purchaseLabel = /^(?:add to (?:cart|bag)|buy now)$/i;
  function collect(root, controlLabel = false) {
    const parts = [];
    let current = null;
    function walk(el, group, footer) {
      if (hidden(el, controlLabel && el === root ? selectors.hiddenButton : excluded)) return;
      if (!gmail && !controlLabel && el.tagName === "A") {
        const href = el.getAttribute("href") || "";
        whatsappLink ||= /^(?:https:\/\/(?:wa\.me|(?:api|chat)\.whatsapp\.com)\/|whatsapp:)/i.test(href);
        shopifyLink ||= /myshopify\.com/i.test(href);
      }
      footer ||= el.matches(selectors.footer);
      if (el.tagName === "BR") { current = null; return; }
      if (!["inline", "contents"].includes(styleOf(el).display)) group = el;
      for (const node of rendered(el)) {
        if (node.nodeType === 1) walk(node, group, footer);
        if (node.nodeType !== 3) continue;
        if (!current || current.group !== group || current.footer !== footer) {
          current = {group, footer, raw: ""};
          parts.push(current);
        }
        current.raw += node.nodeValue;
      }
    }
    walk(root, root, false);
    return parts.map(p => ({text: p.raw.replace(/\s+/g, " ").trim(), footer: p.footer,
      paragraph: !!p.group.closest(selectors.paragraph)})).filter(p => p.text);
  }
  const join = parts => parts.map(p => p.text).join(" ");
  if (gmail) {
    // Gmail conversation subject, expanded message container, sender and body.
    const subjects = [...doc.querySelectorAll(selectors.subject)].filter(visible);
    const bodies = [...doc.querySelectorAll(selectors.body)].filter(visible);
    if (subjects.length !== 1 || bodies.length !== 1) return fail();
    const bodyEl = bodies[0];
    const sender = [...bodyEl.closest(selectors.container).querySelectorAll(selectors.sender)].find(visible);
    const subject = join(collect(subjects[0]));
    // Leave room for "Subject: " and two line breaks in the web app's email box.
    const body = join(collect(bodyEl)).slice(0, Math.max(0, 19989 - subject.length));
    const from_address = sender?.getAttribute("email");
    return subject && body && from_address ? {subject, body, from_address, hostname} : fail();
  }
  // D52: for shop detection only, a rendered purchase control also counts inside an aria-hidden, inert or contenteditable
  // container, because some shops wrap visible buttons in one. Only a boolean leaves this walk; text extraction is unchanged.
  // With skip set, the walk does not enter matching containers, to tell whether any control is outside them.
  function purchaseControl(el, skip) {
    if (el.matches(selectors.unrendered) || el.matches(selectors.hiddenField) || (skip && el.matches(skip))) return false;
    const s = styleOf(el);
    if (s.display === "none" || (s.contentVisibility || s["content-visibility"]) === "hidden") return false;
    if (el.tagName === "BUTTON" || el.tagName === "A") {
      // The label read rejects a control that is itself invisible or carries one of the attributes above.
      const label = join(collect(el, true));
      if (purchaseLabel.test(label) || (el.tagName === "BUTTON" && /\b(add to cart|buy now|checkout)\b/i.test(label))) return true;
    }
    return rendered(el).some(n => n.nodeType === 1 && purchaseControl(n, skip));
  }
  const parts = collect(doc.body);
  const all = join(parts);
  const title = doc.title?.trim().slice(0, 140);
  const priority = [], rest = [];
  let policyParagraph = false;
  for (const p of parts) {
    const policy = p.paragraph && /refund|return|cancel|cash on delivery|\bcod\b|contact|address|grievance|\bgst/i.test(p.text);
    policyParagraph ||= policy;
    (p.footer || policy ? priority : rest).push(p);
  }
  const text = all.length <= 20000 ? all : join([...priority, ...rest]).slice(0, 20000);
  const policy = join(priority).slice(0, 6000);
  const shopify = shopifyLink || !!doc.querySelector(selectors.shopify);
  const openControl = purchaseControl(doc.body, selectors.hiddenButton);
  const wrappedOnly = !openControl && purchaseControl(doc.body);
  const isShop = shopify || openControl || wrappedOnly || (/(?:₹|\bRs\.?|\bINR)\s*\d/i.test(all) && /\badd to (?:cart|bag)\b/i.test(all));
  const refusal = /\b(?:(?:cod|cash on delivery) (?:is )?not (?:available|feasible)|no (?:cod|cash on delivery)(?!\s+(?:charges|fees?)\b)|(?:do not|don't) offer (?:cod|cash on delivery)|prepaid only|only prepaid orders)\b/gi;
  const limited = /^\s*[,;:]?\s*(?:for|in|on|at|to)\s+(?:(?:some|certain|select(?:ed)?|your)\b|sale items\b)/i;
  const prepaidOnly = parts.some(({text}) => Array.from(text.matchAll(refusal)).some(match =>
    !limited.test(text.slice(match.index + match[0].length))));
  const whatsapp = whatsappLink || /\bwhatsapp us\b|\bwhatsapp\b.{0,60}\b(contact|chat|message|order|support)\b|\b(contact|chat|message|order|support)\b.{0,60}\bwhatsapp\b/i.test(all);
  // D52: a copyright line naming an owner ("© 2026 Name", "Copyright 2026 Name", "© Name 2026") counts. It is read one text
  // block at a time, so words from the next block are never taken as the name. It does not count when the footer also says
  // "Powered by Shopify": the default theme prints both by itself, so the line says nothing about the seller.
  const copyright = [
    /(?:©|\([Cc]\)|[Cc]opyright|COPYRIGHT)(?:\s*(?:©|\([Cc]\)))?\s*(?:19|20)\d\d(?:\s*[-–—]\s*\d{2,4})?[\s,|·:–—-]*(?:(?:[Aa]ll [Rr]ights [Rr]eserved )?[Bb]y )?(\p{L}[\p{L}\p{N}'’&.-]+)/gu,
    /©\s*(\p{L}[\p{L}\p{N}'’&.-]+)(?: [\p{L}\p{N}'’&.-]+){0,5}?[ ,|]+20\d\d\b/gu];
  const notName = /^(?:all|rights?|reserved|copyright|by|powered|designed|developed|made|privacy|terms|policy|about|contact|help|home|sitemap)\b/i;
  const owned = ({text}) => copyright.some(pattern => [...text.matchAll(pattern)].some(([, name]) =>
    /\p{Lu}/u.test(name) && !notName.test(name)));
  const themeFooter = /powered by shopify/i.test(join(parts.filter(p => p.footer)));
  const named = /\b(proprietor|registered office|grievance officer|grievance redressal)\b/i.test(all) ||
    /\b[A-Z][\w'-]*\s+(?:Pvt\.?\s+Ltd|Private Limited|LLP|Limited)\b|\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b/.test(all) ||
    (!themeFooter && parts.some(owned));
  // D52: identity is unknown (null), not missing (false), when there was nowhere to look: no footer element and no
  // policy-like paragraph, or the only purchase controls are wrapped and no footer text could be read (an open pop-up
  // hides the whole page this way, and its own paragraphs say nothing about the seller).
  const nowhere = wrappedOnly ? !parts.some(p => p.footer) : !policyParagraph && !doc.querySelector(selectors.footer);
  const sellerIdentity = named || (nowhere ? null : false);
  return {text, policy, isShop, signs: {prepaidOnly, whatsapp, sellerIdentity, shopify}, hostname, ...(title && {title})};
}
