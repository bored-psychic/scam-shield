import {answer} from "./src/chat/answer.js";
import {levels, repeatsItem} from "./src/chat/context.js";
import {message, payment} from "./src/request.mjs";
import {createHandoffs, DEFAULT_APP_ADDRESS} from "./src/handoff.mjs";
const el = id => document.getElementById(id);
const {id: windowId} = await chrome.windows.getCurrent();
const executeScript = details => chrome.scripting.executeScript(details);
const handoffs = createHandoffs(chrome.tabs, executeScript, async () => {
  const {appUrl} = await chrome.storage.local.get({appUrl: DEFAULT_APP_ADDRESS});
  return appUrl;
}, executeScript);
let activeTabId, context, showAnyway, deniedTabId, pendingPage, version = 0, refreshId = 0;
async function refresh() {
  const call = ++refreshId;
  const [[tab], commands] = await Promise.all([
    chrome.tabs.query({active: true, windowId}),
    chrome.commands?.getAll().catch(() => [])
  ]);
  if (call !== refreshId) return;
  if (activeTabId !== tab?.id) deniedTabId = undefined;
  activeTabId = tab?.id;
  const gmail = tab?.url && new URL(tab.url).hostname === "mail.google.com";
  el("page").textContent = gmail ? "Check this email" : "Check this page";
  const shortcut = commands?.find(command => command.name === "check-page")?.shortcut;
  el("page-access").textContent = "Access to this page has not been granted. To allow it, select the Scam Shield icon in the toolbar " +
    "while viewing the page, " + (shortcut ? "right-click the page and choose Check this page with Scam Shield, " +
    `or press ${shortcut}.` : "or right-click the page and choose Check this page with Scam Shield.");
  el("page-how-to").textContent = "Right-click any page, then Check this page with Scam Shield" +
    (shortcut ? `, or press ${shortcut}.` : ".");
  renderContext();
  // An unreadable address may belong to a web page, so only a known non-web address rules out asking for access.
  if (tab) return {tabId: tab.id, mode: gmail ? "email" : "page", canRead: Boolean(tab.url),
    web: !tab.url || /^https?:/i.test(tab.url)};
}
function line(tag, value, parent = el("details")) {
  const node = document.createElement(tag);
  node.textContent = value;
  parent.append(node);
  return node;
}
function renderPageAccess() {
  const denied = deniedTabId !== undefined && deniedTabId === activeTabId;
  el("page-access").hidden = el("stale").hidden || !denied;
  el("page").disabled = el("check-current").disabled = activeTabId === undefined ||
    pendingPage?.tabId === activeTabId;
}
function denyPageAccess(tabId) {
  if (tabId === activeTabId) deniedTabId = tabId;
  renderPageAccess();
}
let item, busy, pendingAnswer;
function renderContext() {
  const otherTab = context?.tabId !== activeTabId;
  const stale = Boolean(item && (otherTab || context.navigated));
  const hostname = context?.hostname;
  const checkedOn = hostname || (otherTab ? "another tab" : "this tab");
  el("retry").disabled = Boolean(context?.mode && (otherTab || context.navigated));
  el("checked-on").hidden = !item;
  el("checked-on").textContent = context?.pasted ? "Pasted text" : item ? `Checked on ${checkedOn}` : "";
  el("stale").hidden = !stale;
  renderPageAccess();
  el("stale-message").textContent = hostname ?
    `This result is for ${hostname}, not the page you are viewing.` : "This result is for another tab.";
  if (hostname) {
    const host = document.createElement("b");
    host.textContent = hostname;
    el("stale-message").replaceChildren("This result is for ", host, ", not the page you are viewing.");
  }
  const dimmed = stale && !showAnyway;
  el("result").classList.toggle("dimmed", dimmed);
  // Keep the verdict actions available while the stale result is dimmed.
  for (const id of ["exhibit", "verdict-summary", "details", "tools"]) el(id).inert = dimmed;
  el("again").hidden = !context?.mode || stale;
  el("show-anyway").hidden = Boolean(showAnyway);
  if (dimmed) composer(false);
  enableChat();
  return stale;
}
function enableChat() {
  const disabled = !item || busy || (!el("stale").hidden && !showAnyway);
  el("ask-mode").disabled = el("question").disabled = el("ask").disabled = disabled;
  el("quick-questions").hidden = disabled;
}
function turn(label, text) {
  const p = document.createElement("p");
  const heading = document.createElement("strong");
  heading.textContent = label;
  if (label === "You") {
    p.className = "question";
    p.textContent = text;
  } else {
    const split = text.lastIndexOf("\n\n");
    p.append(heading, document.createElement("br"), split < 0 ? text : text.slice(0, split));
    if (split >= 0) {
      const note = line("span", text.slice(split + 2), p);
      note.className = "ground";
    }
  }
  el("history").append(p);
}
async function ask(input) {
  const question = input.trim();
  if (el("ask").disabled || !question) return;
  const current = item;
  composer(true);
  busy = true;
  enableChat();
  el("question").value = "";
  turn("You", question);
  const controller = pendingAnswer = new AbortController();
  const timer = setTimeout(() => controller.abort(), 20000);
  try {
    const options = await chrome.storage.local.get({provider: "templates", helperPort: 8002})
      .catch(() => ({provider: "templates"}));
    if (item !== current) return;
    if (repeatsItem(question, current.fingerprints)) options.provider = "templates";
    const reply = await answer(current.chat, question, {...options, signal: controller.signal});
    if (item !== current) return;
    current.lastCode = reply.code;
    turn("Scam Shield", reply.text);
  } finally {
    clearTimeout(timer);
    if (item === current) {
      busy = false;
      enableChat();
      if (!el("question").hidden) el("question").focus();
    }
  }
}
el("follow").onsubmit = event => {
  event.preventDefault();
  return ask(el("question").value);
};
for (const id of ["ask-why", "ask-next", "ask-paid"]) {
  const chip = el(id);
  chip.onclick = () => ask(chip.textContent);
}
function clearChat() {
  pendingAnswer?.abort();
  item = null;
  busy = false;
  enableChat();
  el("question").value = "";
  el("history").replaceChildren();
  el("hint").hidden = false;
}
let fullResult, handoff;
function clearFullResult() {
  fullResult = undefined;
  handoffs.drop(handoff);
  handoff = undefined;
  el("full-result").hidden = true;
  el("full-status").hidden = true;
  el("full-status").textContent = "";
}
el("full-result").onclick = async () => {
  const current = version;
  if (!fullResult || handoff) return;
  handoff = handoffs.remember(fullResult);
  el("full-result").disabled = true;
  el("full-status").hidden = true;
  const {error} = await handoffs.open(handoff, windowId);
  if (current !== version) return;
  handoff = undefined;
  if (error) {
    el("full-status").textContent = error;
    el("full-status").hidden = false;
    el("full-result").disabled = false;
  } else {
    clearFullResult();
  }
};
window.addEventListener("pagehide", () => {
  ++version;
  context = pendingPage = undefined;
  clearChat();
  clearFullResult();
});
let exhibitNumber = 0;
function composer(ask) {
  el("question").hidden = el("ask").hidden = !ask;
  el("paste").hidden = el("payment").hidden = el("submit").hidden = ask;
  el("check-mode").ariaPressed = String(!ask);
  el("ask-mode").ariaPressed = String(ask);
}
function reading(active) {
  el("reading").hidden = !active;
  el("excerpt").classList.toggle("scanning", active);
  el("verdict").hidden = active;
}
function exhibit(title, source, body) {
  for (const [id, value] of [["excerpt-title", title], ["excerpt-source", source], ["excerpt-body", body]]) {
    el(id).textContent = value || "";
    el(id).hidden = !value;
  }
}
function displayRows(heading, type, rows) {
  if (!rows.length) return;
  line("h3", heading);
  const list = line(type, "");
  for (const row of rows) line("li", row, list);
}
async function requestCheck(input, tabId) {
  try {
    return await chrome.runtime.sendMessage({...input, tabId});
  } catch {
    return {error: "The check could not be completed."};
  }
}
async function show(request) {
  const current = ++version;
  const {tabId = activeTabId, navigated = false, ...input} = request;
  // Track the source before awaiting the verdict so a load can invalidate an in-flight check.
  const target = {tabId, navigated, mode: input.mode, pasted: request.tabId === undefined && !!input.body};
  if (input.mode || input.body?.kind === "link") target.windowId = windowId;
  // A permission refusal from the stale button leaves the previous verdict available.
  pendingPage = input.mode && !input.checkId && !el("stale").hidden && item ? target : undefined;
  let response;
  if (pendingPage) {
    renderPageAccess();
    response = await requestCheck(input, tabId);
    if (current !== version) return;
    pendingPage = undefined;
    if (response.accessDenied) {
      denyPageAccess(tabId);
      return "denied";
    }
  }
  el("retry").hidden = true;
  el("retry").onclick = null;
  context = target;
  showAnyway = false;
  clearChat();
  clearFullResult();
  renderContext();
  el("details").replaceChildren();
  composer(false);
  el("empty").hidden = el("chat").hidden = el("actions").hidden = el("tools").hidden = true;
  el("result").hidden = el("exhibit").hidden = false;
  const kind = input.mode || (input.body?.kind === "link" ? "link" : "text");
  const time = new Date().toTimeString().slice(0, 5);
  el("stamp").textContent = `Exhibit ${String(++exhibitNumber).padStart(2, "0")} · ${kind} · Received ${time}`;
  exhibit("", "", input.body?.text || "…");
  setCopyLabel("Copy result");
  el("reading-label").textContent = `Reading the ${kind}${kind === "page" ? " text" : ""}`;
  el("sentence").textContent = "";
  el("risk").hidden = el("page-scope").hidden = el("registration-age").hidden = el("found").hidden = true;
  reading(true);
  response ??= await requestCheck(input, tabId);
  if (current !== version) return;
  reading(false);
  const {report, chat, fingerprints, error, fullResult: payload, hostname, title} = response;
  if (error) {
    if (response.accessDenied) denyPageAccess(tabId);
    el("level").textContent = "Check incomplete";
    el("sentence").textContent = error;
    el("verdict").className = "glass";
    el("exhibit").hidden = true;
    el("retry").onclick = input.mode ? () => show({mode: input.mode, tabId}) : () => show(request);
    el("retry").hidden = false;
    return response.accessDenied ? "denied" : undefined;
  }
  exhibit(payload?.subject || title, payload?.from_address || hostname,
    kind === "page" ? "" : payload?.body || payload?.text || input.body?.text);
  el("verdict").className = "glass " + report.level;
  el("level").textContent = levels[report.level] || "Unknown level";
  const sentences = {likely_scam: "This looks like a scam.", suspicious: "Some signs need a second look.",
    no_warning_signs: "No warning signs found."};
  // D65: a lone free-hosted link that nothing raised brings its own line.
  const freeHosting = report.level === "cant_judge" &&
    (report.children || []).flatMap(child => child.evidence).find(entry => entry.id === "link.free_hosting_headline")?.title;
  el("sentence").textContent = freeHosting || sentences[report.level] || el("level").textContent;
  el("page-scope").hidden = kind !== "page";
  el("registration-age").hidden = kind !== "page" || !report.children?.some(child =>
    child.link?.facts?.some(fact => fact.key === "age" && fact.status === "ok"));
  const score = report.risk_score;
  if (score != null) {
    const band = score < 30 ? "No signs" : score < 70 ? "Suspicious" : "Likely scam";
    el("risk-value").textContent = `${score} · ${band}`;
    el("risk-meter").value = score;
    el("risk-meter").ariaValueText = `${score} out of 100, in the ${score < 30 ? "no warning signs" : band.toLowerCase()} range`;
    el("risk").hidden = false;
  }
  const quote = report.evidence.find(entry => entry.quote)?.quote;
  if (quote) {
    el("found").textContent = `Found: “${quote}”`;
    el("found").hidden = false;
  }
  displayRows("What to do now", "ul", report.advice);
  displayRows("What looks wrong", "ol", report.reasons.slice(0, 3));
  const evidence = kind === "page"
    ? [...report.evidence, ...(report.children || []).flatMap(child => child.evidence)]
    : report.evidence;
  const count = evidence.length;
  el("matches").textContent = `${count} ${count === 1 ? "check" : "checks"} matched`;
  el("matches").ariaExpanded = "false";
  el("evidence").hidden = true;
  el("evidence").replaceChildren();
  for (const entry of evidence) line("li", entry.title, el("evidence"));
  el("chat").hidden = el("actions").hidden = el("tools").hidden = false;
  fullResult = payload;
  const button = el("full-result");
  const label = kind === "page" ? "Open site check" : "Open full result";
  button.textContent = button.ariaLabel = button.title = label;
  button.hidden = !payload;
  button.disabled = !payload;

  item = {chat, fingerprints};
  if (input.mode && deniedTabId === tabId) deniedTabId = undefined;
  if (hostname) context.hostname = hostname;
  if (!renderContext()) composer(true);
  el("hint").hidden = true;
  const initial = await answer(chat);
  if (current === version) turn("Scam Shield", initial.text);
}
// Optional access to web pages. It is requested only here, from a press of the page-check button after
// a refusal, and never at install, on open, or for a check that began outside the panel.
const WEB_ORIGINS = ["http://*/*", "https://*/*"];
let asking = false;
async function askForWebAccess() {
  try {
    if (!chrome.permissions || await chrome.permissions.contains({origins: WEB_ORIGINS})) return false;
    return await chrome.permissions.request({origins: WEB_ORIGINS}) === true;
  } catch {
    return false;
  }
}
async function checkPage() {
  if (asking) return;
  const target = await refresh();
  if (!target) return;
  const {tabId, mode, canRead, web} = target;
  if (el("check-current").disabled) return;
  let refused = !canRead;
  if (canRead) refused = await show({tabId, mode}) === "denied";
  else denyPageAccess(tabId);
  if (!refused || !web) return;
  // One prompt per press. If Chrome grants it, the check runs once more; a second refusal ends with the hint.
  asking = true;
  let granted;
  try {
    granted = await askForWebAccess();
  } finally {
    asking = false;
  }
  if (!granted) return;
  const again = await refresh();
  if (again?.tabId === tabId && again.canRead) return show({tabId, mode: again.mode});
}
el("page").onclick = el("check-current").onclick = checkPage;
el("show-anyway").onclick = () => {
  showAnyway = true;
  renderContext();
};
chrome.tabs.onActivated.addListener(event => {
  if (event.windowId !== (context?.windowId ?? windowId)) return;
  if (activeTabId !== event.tabId) deniedTabId = undefined;
  activeTabId = event.tabId;
  showAnyway = false;
  renderContext();
  refresh();
});
chrome.tabs.onUpdated.addListener((tabId, change, tab) => {
  // Chrome can also report a same-document navigation as a URL change.
  if (change.status === "loading" || Object.hasOwn(change, "url")) {
    if (pendingPage?.tabId === tabId) pendingPage.navigated = true;
    if (context?.tabId === tabId) {
      context.navigated = true;
      showAnyway = false;
      renderContext();
    }
  }
  if (change.status === "complete" && activeTabId === tabId && tab.windowId === windowId) refresh();
});
function connect() {
  const port = chrome.runtime.connect({name: String(windowId)});
  port.onMessage.addListener(show);
  port.onDisconnect.addListener(() => setTimeout(connect, 100));
}
await refresh();
el("submit").onclick = () => show({body: message(el("paste").value)});
el("payment").onclick = () => show({body: payment(el("paste").value)});
connect();

el("check-mode").onclick = () => { composer(false); el("paste").focus(); };
el("ask-mode").onclick = () => { composer(true); el("question").focus(); };
el("matches").onclick = () => {
  el("evidence").hidden = !el("evidence").hidden;
  el("matches").ariaExpanded = String(!el("evidence").hidden);
};
let copyTimer;
function setCopyLabel(label) {
  el("copy").ariaLabel = el("copy").title = label;
}
el("copy").onclick = async () => {
  const fields = [el("level"), el("sentence"), ...el("details").querySelectorAll("li")];
  const current = version;
  let copied = false;
  try {
    await navigator.clipboard.writeText(fields.map(node => node.textContent).join("\n"));
    copied = true;
  } catch { /* Announce the failure in the verdict footer. */ }
  if (current === version) {
    if (copied) {
      setCopyLabel("Copied");
      clearTimeout(copyTimer);
      copyTimer = setTimeout(() => {
        if (current === version) setCopyLabel("Copy result");
      }, 2000);
    }
    el("full-status").textContent = copied ? "Result copied." : "The result could not be copied.";
    el("full-status").hidden = false;
  }
};
el("again").onclick = async () => {
  const original = context;
  const target = await refresh();
  if (context !== original || !target?.canRead || target.tabId !== original?.tabId ||
      target.mode !== original.mode || original.navigated) return;
  return show({tabId: target.tabId, mode: target.mode});
};
el("options").onclick = () => chrome.runtime.openOptionsPage();
el("new").onclick = () => {
  ++version;
  el("retry").hidden = true;
  el("retry").onclick = null;
  context = undefined;
  pendingPage = undefined;
  clearChat();
  clearFullResult();
  composer(false);
  renderContext();
  el("actions").hidden = el("result").hidden = el("chat").hidden = true;
  el("empty").hidden = false;
  exhibit();
  for (const id of ["details", "found", "evidence", "stamp", "sentence", "level"])
    el(id).replaceChildren();
  el("paste").value = "";
  el("paste").focus();
};
