import {projectReport, fingerprints} from "./src/chat/context.js";
import {check, message, link, email} from "./src/request.mjs";
import {extract, selectors} from "./src/extract.mjs";
import {buildPayload} from "./src/handoff.mjs";

chrome.runtime.onInstalled.addListener(() => {
  for (const [id, title] of [["selection", "Check this text with Scam Shield"], ["link", "Check this link with Scam Shield"],
    ["page", "Check this page with Scam Shield"]])
    chrome.contextMenus.create({id, title, contexts: [id]});
});
chrome.action.onClicked.addListener(tab => chrome.sidePanel.open({windowId: tab.windowId}));

// Only bridge panel startup. Results never enter extension storage.
const panels = new Map(), pending = new Map();
const pageChecks = new Map();
chrome.tabs.onUpdated.addListener((tabId, change) => {
  if (change.status !== "loading" && !Object.hasOwn(change, "url")) return;
  for (const item of pending.values()) {
    if (item.tabId === tabId) item.navigated = true;
  }
});
function sendToPanel(id, item, opened) {
  const clear = () => { if (pending.get(id) === item) pending.delete(id); };
  opened.catch(clear);
  if (panels.has(id)) panels.get(id).postMessage(item);
  else {
    pending.set(id, item);
    setTimeout(clear, 15000);
  }
}
function checkFromGesture(tab) {
  if (tab?.id === undefined) return;
  const {id: tabId, windowId, url} = tab;
  const opened = chrome.sidePanel.open({windowId});
  const mode = url && new URL(url).hostname === "mail.google.com" ? "email" : "page";
  // Start extraction in the gesture handler, even if the panel has yet to connect.
  const response = runCheck({tabId, mode}, true).catch(checkFailed);
  const checkId = crypto.randomUUID();
  const timeout = setTimeout(() => pageChecks.delete(checkId), 15000);
  pageChecks.set(checkId, {tabId, response, timeout});
  sendToPanel(windowId, {tabId, mode, checkId}, opened);
}
chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId === "page") return checkFromGesture(tab);
  if (info.editable || tab?.id === undefined) return;
  const opened = chrome.sidePanel.open({windowId: tab.windowId});
  const body = info.menuItemId === "link" ? link(info.linkUrl) : message(info.selectionText);
  sendToPanel(tab.windowId, {body, tabId: tab.id}, opened);
});
chrome.commands.onCommand.addListener((command, tab) => {
  if (command === "check-page") checkFromGesture(tab);
});
chrome.runtime.onConnect.addListener(port => {
  if (port.sender.url !== chrome.runtime.getURL("panel.html")) return;
  const id = Number(port.name);
  panels.set(id, port);
  if (pending.has(id)) port.postMessage(pending.get(id));
  pending.delete(id);
  port.onDisconnect.addListener(() => { if (panels.get(id) === port) panels.delete(id); });
});
function checkFailed() {
  return {error: "The check could not be completed. Verify page access and the local API port."};
}
async function checkPage(hostname, policy, signs, isShop, port, lookupRegistrationAge) {
  const body = link(`https://${hostname}/`);
  const addressCheck = lookupRegistrationAge
    ? check({...body, live: true}, port).catch(() => check(body, port))
    : check(body, port);
  const [address, shop] = await Promise.all([
    addressCheck,
    policy ? check(message(policy), port).catch(() => null) : null
  ]);
  const evidence = shop?.evidence.filter(e =>
    e.id === "rule.shop_no_refund" || e.id === "rule.shop_cod_advance");
  const rules = evidence || [];
  const findings = [...rules];
  const advice = new Set(address.advice);
  if (rules.some(e => e.id === "rule.shop_cod_advance"))
    for (const line of shop.advice)
      if (line === "Do not pay any advance for a cash-on-delivery order.") advice.add(line);
  if (isShop && signs.prepaidOnly) {
    findings.push({id: "shop.prepaid_only", title: "The shop does not offer cash on delivery, so you must pay before anything is shipped."});
    advice.add("Pay only through the site's checkout, never by direct UPI transfer to a person.");
  }
  // D48: WhatsApp contact is common on genuine shops (support or share buttons), so it only adds to another sign or rule.
  if (isShop && signs.whatsapp && (findings.length || signs.sellerIdentity === false)) {
    findings.push({id: "shop.whatsapp_contact", title: "The shop asks you to contact it on WhatsApp."});
  }
  // D52: null means the page gave nowhere to look, so only a definite false is a sign.
  if (isShop && signs.sellerIdentity === false) {
    findings.push({id: "shop.no_seller_identity", title: "The page does not show the seller's legal name or a grievance officer, which Indian e-commerce rules require."});
    advice.add("Before paying, look for the seller's legal name, address and grievance officer on the site.");
  }
  const fact = isShop && signs.shopify ? [{id: "shop.shopify", title: "The shop runs on Shopify."}] : [];
  if (!findings.length) return fact.length ? {...address, evidence: [...address.evidence, ...fact]} : address;
  const signCount = findings.length - rules.length;
  const likely = address.level === "likely_scam" || (rules.length > 0 && signCount >= 2);
  const level = likely ? "likely_scam" : "suspicious";
  if (level !== address.level) advice.delete("If something feels off later, check it again.");
  const floor = likely ? 75 : Math.min(69, 30 + 10 * (findings.length - 1));
  return {...address, level, risk_score: Math.max(address.risk_score ?? 0, floor),
    reasons: [...new Set([...address.reasons, ...findings.map(e => e.title)])],
    evidence: [...address.evidence, ...findings, ...fact], advice: [...advice]};
}
async function runCheck({body, mode, tabId}, injectImmediately = false) {
  let hostname, title, policy, signs, isShop;
  if (mode) {
    let results;
    try {
      results = await chrome.scripting.executeScript({
        target: {tabId}, func: extract, args: [mode, selectors], injectImmediately
      });
    } catch {
      return {error: "Scam Shield could not access this page.", accessDenied: true};
    }
    const [{result}] = results;
    if (result.error) return result;
    ({hostname, title, policy, signs, isShop} = result);
    if (mode === "page" && !hostname) return checkFailed();
    body = mode === "email" ? email(result) : message(result.text);
  } else if (body.kind === "link") {
    try { hostname = new URL(body.text).hostname; } catch { /* The checker handles invalid links. */ }
  }
  if (mode !== "page" && !(body.text ?? body.body)?.trim()) return {error: "There is no text to check."};
  const {port, lookupRegistrationAge} = await chrome.storage.local.get({port: 8000, lookupRegistrationAge: true});
  const report = mode === "page"
    ? await checkPage(hostname, policy, signs, isShop, port, lookupRegistrationAge === true)
    : await check(body, port);
  const sources = [body.text, body.subject, body.body, body.from_address];
  const chat = projectReport(report, mode || body.kind, sources);
  const itemFingerprints = fingerprints(sources);
  const fullResult = mode === "page" ? buildPayload(link(`https://${hostname}/`)) : buildPayload(body);
  return {report, chat, fingerprints: itemFingerprints, fullResult, hostname, title};
}
chrome.runtime.onMessage.addListener((req, sender, reply) => {
  if (sender.url !== chrome.runtime.getURL("panel.html")) return;
  if (req.checkId) {
    const entry = pageChecks.get(req.checkId);
    if (!entry || entry.tabId !== req.tabId) return reply(checkFailed());
    clearTimeout(entry.timeout);
    pageChecks.delete(req.checkId);
    entry.response.then(reply);
  } else {
    runCheck(req).then(reply, () => reply(checkFailed()));
  }
  return true;
});
