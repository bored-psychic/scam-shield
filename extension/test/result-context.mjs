import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import test from "node:test";
import {guard} from "../src/chat/guard.js";
import {fixture, snapshot} from "./fixtures.mjs";

const windowId = 3;
const first = {id: 7, windowId, url: "https://shop.invalid/private?order=123#receipt"};
const second = {id: 8, windowId, url: "https://mail.google.com/mail/u/0/?private=123#inbox"};
const otherShop = {id: 10, windowId, url: "https://other-shop.invalid/terms"};
const panelUrl = "chrome-extension://mock/panel.html";
const tick = () => new Promise(setImmediate);

function event() {
  const listeners = [];
  return {addListener: listener => listeners.push(listener), emit: (...args) => listeners.map(fn => fn(...args))};
}

function node() {
  return {
    children: [],
    append(...children) { this.children.push(...children); },
    replaceChildren(...children) { this.children = children; }
  };
}

async function setup(t, openPanel = true, shortcut = "Alt+Shift+K", settings = {}) {
  let active = first, onCheck;
  let apiReport = () => ({level: "suspicious", reasons: [], advice: [], evidence: []});
  const elements = new Map(), requests = [], responses = [], bodies = [];
  const menus = [], opens = [], injections = [], unreadable = new Set(), documents = new Map(), ungranted = new Set();
  // Optional host access, off unless a test installs a chrome.permissions mock and it is granted.
  const hostAccess = {on: false};
  function element(id) {
    if (!elements.has(id)) elements.set(id, {
      ...node(), classes: new Set(),
      focus() { document.activeElement = this; },
      querySelectorAll() { return []; },
      classList: {toggle(name, force) {
        const classes = element(id).classes;
        if (force) classes.add(name);
        else classes.delete(name);
      }}
    });
    return elements.get(id);
  }
  const onMessage = event(), onConnect = event(), onClick = event(), onCommand = event(), onInstalled = event();
  const onActivated = event(), onUpdated = event();
  const toPanel = event();
  function setPage(tab, html, title) {
    const url = new URL(tab.url);
    const doc = snapshot(html, url.hostname);
    doc.location = url;
    doc.title = title;
    documents.set(tab.id, doc);
  }
  setPage(first, "<p>Shop text.</p>", "Shop terms");
  setPage(second, fixture("mail"));
  t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url, "http://127.0.0.1:8000/api/check");
    const body = JSON.parse(options.body);
    bodies.push(body);
    await onCheck?.();
    return {ok: true, json: async () => apiReport(body)};
  });
  globalThis.window = {addEventListener() {}};
  globalThis.document = {getElementById: element, createElement: node};
  globalThis.chrome = {
    windows: {getCurrent: async () => ({id: windowId})},
    tabs: {onActivated, onUpdated, query: async () => [ungranted.has(active.id) && !hostAccess.on ? {id: active.id, windowId: active.windowId} : active]},
    action: {onClicked: event()},
    sidePanel: {open: async options => { opens.push(options); }},
    contextMenus: {onClicked: onClick, create: options => menus.push(options)},
    commands: {onCommand, getAll: async () => [{name: "check-page", shortcut}]},
    storage: {local: {
      get: async defaults => Object.fromEntries(
        Object.entries(defaults).map(([key, value]) => [key, settings[key] ?? value])),
      set: async values => { Object.assign(settings, values); }
    }},
    scripting: {async executeScript({target, func, args, injectImmediately}) {
      const {tabId} = target;
      injections.push({tabId, mode: args[0], injectImmediately});
      if (unreadable.has(tabId) || (ungranted.has(tabId) && !hostAccess.on)) throw new Error("Cannot access contents of the page.");
      return [{result: func(...args, documents.get(tabId), () => ({display: "block"}))}];
    }},
    runtime: {
      onInstalled, onConnect, onMessage, getURL: () => panelUrl,
      connect({name}) {
        const port = {name, sender: {url: panelUrl}, onDisconnect: event(), onMessage: toPanel,
          postMessage: message => queueMicrotask(() => toPanel.emit(message))};
        onConnect.emit(port);
        return port;
      },
      sendMessage(request) {
        requests.push(request);
        return new Promise(resolve => {
          onMessage.emit(request, {url: panelUrl}, response => { responses.push(response); resolve(response); });
        });
      }
    }
  };
  t.after(() => { delete globalThis.window; delete globalThis.document; delete globalThis.chrome; });
  const moduleName = "?test=" + encodeURIComponent(t.name);
  const open = () => import("../panel.js" + moduleName);
  await import("../worker.js" + moduleName);
  onInstalled.emit();
  if (openPanel) await open();
  return {
    element, open, requests, responses, hostAccess, bodies, menus, opens, injections, unreadable, setPage,
    respondWith(fn) { apiReport = fn; },
    // Installs a chrome.permissions mock. A grant gives host access to every tab, as the real request does.
    permissions({granted = false, answer = true} = {}) {
      const calls = {contains: 0, request: []};
      hostAccess.on = granted;
      globalThis.chrome.permissions = {
        contains: async () => { calls.contains++; return hostAccess.on; },
        request: async details => {
          calls.request.push(details);
          if (answer) hostAccess.on = true;
          return answer;
        }
      };
      return calls;
    },
    check: (id = "page") => element(id).onclick(),
    activate(tab) {
      if (tab.windowId === windowId) active = tab;
      onActivated.emit({tabId: tab.id, windowId: tab.windowId});
    },
    update: (tab, change) => onUpdated.emit(tab.id, change, tab),
    // Chrome's activeTab rule: a tab shows its address and accepts a script only after a gesture on it.
    // A toolbar click grants it and tells the panel nothing; a cross-site navigation takes it away.
    grant: tab => { ungranted.delete(tab.id); },
    revoke: tab => { ungranted.add(tab.id); },
    // A disabled button never fires a click.
    press: id => element(id).disabled ? undefined : element(id).onclick(),
    navigate(tab, url, html = "<p>Moved shop text.</p>") {
      const moved = {...tab, url};
      if (active.id === tab.id) active = moved;
      setPage(moved, html, "Moved shop");
      ungranted.add(tab.id);
      onUpdated.emit(tab.id, {status: "loading"}, moved);
      onUpdated.emit(tab.id, {url}, moved);
      onUpdated.emit(tab.id, {status: "complete"}, moved);
      return moved;
    },
    contextMenu: (info, tab) => onClick.emit(info, tab),
    command: (tab, name = "check-page") => onCommand.emit(name, tab),
    delayCheck() {
      return new Promise(started => {
        onCheck = () => {
          onCheck = undefined;
          return new Promise(finish => started(finish));
        };
      });
    }
  };
}

test("a fresh result selects Ask and the user can switch back to Check", async t => {
  const {element, check} = await setup(t);
  await check();
  assert.equal(element("ask-mode").ariaPressed, "true");
  assert.equal(element("ask-mode").disabled, false);
  assert.equal(element("check-mode").ariaPressed, "false");
  assert.equal(element("question").hidden, false);
  assert.equal(element("question").disabled, false);
  assert.equal(element("paste").hidden, true);
  assert.equal(element("payment").hidden, true);
  await check("check-mode");
  assert.equal(element("check-mode").ariaPressed, "true");
  assert.equal(element("paste").hidden, false);
});

test("each quick question sends its button label through the same path as a typed question", async t => {
  const {element, check} = await setup(t);
  const html = readFileSync(new URL("../panel.html", import.meta.url), "utf8");
  const group = html.match(/<div id="quick-questions"[^>]* hidden>([\s\S]*?)<\/div>\s*<form id="follow"/)?.[1];
  assert.ok(group);
  const chips = [...group.matchAll(/<button type="button" id="([^"]+)">([^<]+)<\/button>/g)]
    .map(([, id, question]) => [id, question]);
  assert.deepEqual(chips.map(([, question]) => question),
    ["Why was it flagged?", "What should I do now?", "I already paid or shared details"]);

  await check();
  const history = element("history");
  assert.equal(history.children[0].children[2], "Suspicious means the check found some warning signs that need a second look.");
  for (const [id, question] of chips) {
    element(id).textContent = question;
    await check("check-mode");
    const before = history.children.length;
    await check(id);
    assert.equal(element("ask-mode").ariaPressed, "true");
    assert.equal(history.children.length, before + 2);
    assert.equal(history.children.at(-2).textContent, question);
    const chipReply = history.children.at(-1).children[2];
    assert.ok(chipReply);
    element("question").value = question;
    await element("follow").onsubmit({preventDefault() {}});
    assert.equal(history.children.length, before + 4);
    assert.equal(history.children.at(-2).textContent, question);
    assert.equal(history.children.at(-1).children[2], chipReply);
  }
});

test("quick questions are hidden without a usable result or while an answer is pending", async t => {
  const {element, check, activate, delayCheck} = await setup(t);
  const hidden = expected => {
    assert.equal(element("ask").disabled, expected);
    assert.equal(element("ask-mode").disabled, expected);
    assert.equal(element("quick-questions").hidden, expected);
  };
  hidden(true);
  const waiting = delayCheck();
  const checking = check();
  const finishCheck = await waiting;
  hidden(true);
  finishCheck();
  await checking;
  hidden(false);

  activate(second);
  hidden(true);
  await check("show-anyway");
  hidden(false);

  let finishAnswer;
  const settings = t.mock.method(chrome.storage.local, "get", defaults =>
    new Promise(resolve => { finishAnswer = () => resolve(defaults); }));
  element("ask-why").textContent = "Why was it flagged?";
  const answering = check("ask-why");
  hidden(true);
  await check("ask-why");
  assert.equal(settings.mock.callCount(), 1);
  finishAnswer();
  await answering;
  hidden(false);

  await check("new");
  hidden(true);
});

test("a stale result switches to Check and Show anyway enables Ask again", async t => {
  const {element, check, activate} = await setup(t);
  await check();
  activate(second);
  assert.equal(element("check-mode").ariaPressed, "true");
  assert.equal(element("ask-mode").ariaPressed, "false");
  assert.equal(element("ask-mode").disabled, true);
  assert.equal(element("question").hidden, true);
  assert.equal(element("question").disabled, true);
  assert.equal(element("ask").disabled, true);
  assert.equal(element("paste").hidden, false);
  assert.equal(element("payment").hidden, false);
  await check("show-anyway");
  assert.equal(element("ask-mode").disabled, false);
  assert.equal(element("check-mode").ariaPressed, "true");
  await check("ask-mode");
  assert.equal(element("question").hidden, false);
});

test("New check resets the result and composer to the empty Check state", async t => {
  const {element, check} = await setup(t);
  await check();
  element("question").value = "Follow-up question";
  await check("new");
  assert.equal(element("check-mode").ariaPressed, "true");
  assert.equal(element("ask-mode").disabled, true);
  assert.equal(element("paste").hidden, false);
  assert.equal(element("paste").value, "");
  assert.equal(element("question").value, "");
  assert.equal(element("empty").hidden, false);
  assert.equal(element("result").hidden, true);
  assert.equal(element("chat").hidden, true);
});

test("a fresh result keeps keyboard focus on the previously focused control", async t => {
  const {element, check} = await setup(t);
  const control = element("options");
  control.focus();
  await check();
  assert.equal(document.activeElement, control);
  assert.equal(element("ask-mode").ariaPressed, "true");
});

test("Check again is available for page and email checks and hidden for text and link checks", async t => {
  const {element, check, activate, contextMenu} = await setup(t);
  await check();
  assert.equal(element("again").hidden, false);
  activate(second);
  await check();
  assert.equal(element("again").hidden, false);

  element("paste").value = "Pasted text";
  await check("submit");
  assert.equal(element("again").hidden, true);
  contextMenu({menuItemId: "link", linkUrl: "https://target.invalid/example"}, second);
  await tick();
  assert.equal(element("stale").hidden, true);
  assert.equal(element("again").hidden, true);
});

test("a failed check keeps the composer in Check mode", async t => {
  const {element, check} = await setup(t);
  await check();
  await check("check-mode");
  element("paste").value = "";
  await check("submit");
  assert.equal(element("level").textContent, "Check incomplete");
  assert.equal(element("check-mode").ariaPressed, "true");
  assert.equal(element("ask-mode").disabled, true);
});

test("a compact exhibit hides the checked page body and shows email subject, sender and body", async t => {
  const {element, check, activate} = await setup(t);
  await check();
  assert.equal(element("excerpt-title").textContent, "Shop terms");
  assert.equal(element("excerpt-source").textContent, "shop.invalid");
  assert.equal(element("excerpt-body").hidden, true);
  assert.equal(element("excerpt-body").textContent, "");
  activate(second);
  await check();
  assert.equal(element("excerpt-title").textContent, "Moonbeam locker renewal");
  assert.equal(element("excerpt-source").textContent, "renewal@moonbeam.invalid");
  assert.equal(element("excerpt-body").hidden, false);
  assert.match(element("excerpt-body").textContent, /Your locker expires/);
});

test("Copy result announces success in its label and tooltip for two seconds", async t => {
  t.mock.timers.enable({apis: ["setTimeout"]});
  const {element, check} = await setup(t);
  t.mock.getter(globalThis, "navigator", () => ({clipboard: {writeText: async () => {}}}));
  await check();
  const copy = element("copy");
  assert.equal(copy.ariaLabel, "Copy result");
  await check("copy");
  assert.equal(copy.ariaLabel, "Copied");
  assert.equal(copy.title, "Copied");
  t.mock.timers.tick(1999);
  assert.equal(copy.title, "Copied");
  t.mock.timers.tick(1);
  assert.equal(copy.ariaLabel, "Copy result");
  assert.equal(copy.title, "Copy result");
});

test("switching tabs marks the page result stale and returning to the same page clears it", async t => {
  const {element, check, activate, update} = await setup(t);
  await check();
  assert.equal(element("checked-on").textContent, "Checked on shop.invalid");
  activate({id: 23, windowId: 9});
  update(second, {status: "loading"});
  assert.equal(element("stale").hidden, true);
  activate(second);
  assert.equal(element("stale").hidden, false);
  assert.equal(element("stale-message").textContent, "This result is for shop.invalid, not the page you are viewing.");
  assert.equal(element("result").classes.has("dimmed"), true);
  assert.equal(element("full-result").hidden, false);
  assert.equal(element("full-result").disabled, false);
  await check("show-anyway");
  assert.equal(element("stale").hidden, false);
  assert.equal(element("result").classes.has("dimmed"), false);
  activate(first);
  await tick();
  assert.equal(element("stale").hidden, true);
  assert.equal(element("result").classes.has("dimmed"), false);
  update(first, {url: "https://shop.invalid/another-page?private=123"});
  assert.equal(element("stale").hidden, false);
  assert.equal(element("checked-on").textContent, "Checked on shop.invalid");
});

test("navigation stays stale after switching back and checking the current page replaces the result", async t => {
  const {element, check, activate, update, requests} = await setup(t);
  await check();
  update(first, {status: "loading"});
  assert.equal(element("stale").hidden, false);
  update(first, {status: "complete"});
  activate(second);
  activate(first);
  await tick();
  assert.equal(element("stale").hidden, false);
  activate(second);
  await check("check-current");
  assert.deepEqual(requests.at(-1), {mode: "email", tabId: second.id});
  assert.equal(element("checked-on").textContent, "Checked on mail.google.com");
  assert.equal(element("stale").hidden, true);
  assert.equal(element("result").classes.has("dimmed"), false);
});

test("a page navigating during a pending check cannot receive a current verdict", async t => {
  const {element, check, update, activate, delayCheck} = await setup(t);
  const waiting = delayCheck();
  const result = check();
  const finish = await waiting;
  activate(second);
  update(first, {status: "loading"});
  activate(first);
  finish();
  await result;
  assert.equal(element("stale").hidden, false);
  assert.equal(element("result").classes.has("dimmed"), true);
  assert.equal(element("check-mode").ariaPressed, "true");
  assert.equal(element("ask-mode").disabled, true);
});

test("page, email and link labels use hostname only and text checks keep their source tab", async t => {
  const {element, check, activate, contextMenu, responses, bodies} = await setup(t);
  await check();
  assert.deepEqual(bodies, [{kind: "link", text: "https://shop.invalid/", live: true}]);
  const envelope = {source: "scam-shield-extension", version: 1};
  assert.deepEqual(responses.at(-1).fullResult, {...envelope, kind: "link", text: "https://shop.invalid/"});
  assert.equal(responses.at(-1).hostname, "shop.invalid");
  assert.doesNotMatch(JSON.stringify(responses.at(-1)), /private|order=|receipt/);
  activate(second);
  await check();
  assert.equal(responses.at(-1).hostname, "mail.google.com");
  assert.doesNotMatch(JSON.stringify(responses.at(-1)), /\/mail\/|private=|#inbox/);

  const url = "https://target.invalid:8443/private?token=123#fragment";
  contextMenu({menuItemId: "link", linkUrl: "https://google.com/url?q=" + encodeURIComponent(url)}, first);
  await tick();
  assert.equal(responses.at(-1).hostname, "target.invalid");
  assert.equal(element("checked-on").textContent, "Checked on target.invalid");
  assert.equal(element("stale-message").textContent, "This result is for target.invalid, not the page you are viewing.");
  assert.deepEqual(bodies.at(-1), {kind: "link", text: url});

  contextMenu({menuItemId: "selection", selectionText: "Selected text"}, first);
  await tick();
  assert.equal(responses.at(-1).hostname, undefined);
  assert.equal(element("checked-on").textContent, "Checked on another tab");
  assert.equal(element("stale-message").textContent, "This result is for another tab.");
  element("paste").value = "Pasted text";
  await check("submit");
  assert.equal(responses.at(-1).hostname, undefined);
  assert.equal(element("checked-on").textContent, "Pasted text");
  assert.deepEqual(bodies.slice(1), [
    {kind: "email", subject: "Moonbeam locker renewal", from_address: "renewal@moonbeam.invalid",
      body: "Your locker expires this evening. Reply with your OTP to prevent closure."},
    {kind: "link", text: url},
    {kind: "message", text: "Selected text"},
    {kind: "message", text: "Pasted text"}
  ]);
  assert.deepEqual(responses.slice(1).map(r => r.fullResult),
    bodies.slice(1).map(body => ({...envelope, ...body})));
  activate(first);
  assert.equal(element("checked-on").textContent, "Pasted text");
});

test("navigation while the context-menu check is queued still makes the result stale", async t => {
  t.mock.timers.enable({apis: ["setTimeout"]});
  const {element, open, contextMenu, update} = await setup(t, false);
  contextMenu({menuItemId: "selection", selectionText: "Selected text"}, first);
  update(first, {status: "loading"});
  await open();
  await tick();
  assert.equal(element("level").textContent, "Suspicious");
  assert.equal(element("stale").hidden, false);
});

test("the stale action shows the assigned shortcut when the current tab has no grant", async t => {
  const {element, check, activate, requests} = await setup(t);
  await check();
  activate({id: 10, windowId});
  await check("check-current");
  assert.equal(element("page-access").hidden, false);
  assert.equal(element("page-access").textContent,
    "Access to this page has not been granted. To allow it, select the Scam Shield icon in the toolbar while viewing the page, right-click the page and choose Check this page with Scam Shield, or press Alt+Shift+K.");
  assert.equal(element("stale").hidden, false);
  assert.equal(element("check-current").disabled, false);
  assert.equal(requests.length, 1);
  activate(second);
  await tick();
  assert.equal(element("page-access").hidden, true);
  assert.equal(element("check-current").disabled, false);
});

test("the page context menu checks the new tab and updates the already open panel", async t => {
  const {element, check, activate, contextMenu, bodies, menus, opens, injections, setPage} = await setup(t);
  assert.ok(menus.some(menu => menu.contexts[0] === "selection"));
  assert.ok(menus.some(menu => menu.contexts[0] === "link"));
  assert.deepEqual(menus.find(menu => menu.id === "page"),
    {id: "page", title: "Check this page with Scam Shield", contexts: ["page"]});
  setPage(otherShop, "<p>Other shop terms.</p>", "Other shop");
  await check();
  activate(otherShop);
  assert.equal(injections.length, 1);
  contextMenu({menuItemId: "page"}, otherShop);
  assert.deepEqual(opens, [{windowId}]);
  assert.deepEqual(injections.at(-1), {tabId: otherShop.id, mode: "page", injectImmediately: true});
  await tick();
  assert.deepEqual(bodies, [{kind: "link", text: "https://shop.invalid/", live: true},
    {kind: "link", text: "https://other-shop.invalid/", live: true}]);
  assert.equal(injections.length, 2);
  assert.equal(element("checked-on").textContent, "Checked on other-shop.invalid");
  assert.equal(element("stale").hidden, true);
  activate(first);
  assert.equal(element("stale").hidden, false);
});

test("the command checks its source tab immediately and delivers the result when the panel connects", async t => {
  t.mock.timers.enable({apis: ["setTimeout"]});
  const {element, open, activate, command, injections, bodies, opens} = await setup(t, false);
  activate(second);
  command(second, "other-command");
  command(undefined);
  assert.equal(injections.length, 0);
  command(second);
  assert.deepEqual(opens, [{windowId}]);
  assert.deepEqual(injections, [{tabId: second.id, mode: "email", injectImmediately: true}]);
  activate(first);
  await open();
  await tick();
  assert.equal(bodies.at(-1).kind, "email");
  assert.equal(element("checked-on").textContent, "Checked on mail.google.com");
  assert.equal(element("stale").hidden, false);
  activate(second);
  assert.equal(element("stale").hidden, true);
});

test("navigation during a queued page check makes the delivered result stale", async t => {
  t.mock.timers.enable({apis: ["setTimeout"]});
  const {element, open, command, update} = await setup(t, false);
  command(first);
  update(first, {status: "loading"});
  await open();
  await tick();
  assert.equal(element("checked-on").textContent, "Checked on shop.invalid");
  assert.equal(element("stale").hidden, false);
});

test("a slower gesture check cannot replace a newer result from another tab", async t => {
  const {element, activate, contextMenu, command, delayCheck, setPage} = await setup(t);
  setPage(otherShop, "<p>Other shop terms.</p>");
  activate(otherShop);
  const waiting = delayCheck();
  contextMenu({menuItemId: "page"}, otherShop);
  const finish = await waiting;
  activate(first);
  command(first);
  await tick();
  assert.equal(element("checked-on").textContent, "Checked on shop.invalid");
  finish();
  await tick();
  assert.equal(element("checked-on").textContent, "Checked on shop.invalid");
  assert.equal(element("stale").hidden, true);
});

test("Chrome refusing injection preserves the stale result and a successful page check clears the hint", async t => {
  const {element, check, activate, command, injections, unreadable, setPage} = await setup(t, true, "Ctrl+Shift+Y");
  setPage(otherShop, "<p>Other shop terms.</p>");
  await check();
  activate(otherShop);
  unreadable.add(otherShop.id);
  await check("check-current");
  assert.equal(injections.length, 2);
  assert.equal(element("level").textContent, "Suspicious");
  assert.equal(element("checked-on").textContent, "Checked on shop.invalid");
  assert.equal(element("stale").hidden, false);
  assert.equal(element("page-access").hidden, false);
  assert.equal(element("page-access").textContent,
    "Access to this page has not been granted. To allow it, select the Scam Shield icon in the toolbar while viewing the page, right-click the page and choose Check this page with Scam Shield, or press Ctrl+Shift+Y.");
  assert.match(element("page-how-to").textContent, /or press Ctrl\+Shift\+Y\.$/);
  assert.equal(element("check-current").disabled, false);
  await check("check-current");
  assert.equal(injections.length, 3);
  unreadable.delete(otherShop.id);
  command(otherShop);
  await tick();
  assert.equal(element("checked-on").textContent, "Checked on other-shop.invalid");
  assert.equal(element("stale").hidden, true);
  assert.equal(element("page-access").hidden, true);
  assert.equal(element("check-current").disabled, false);
});

test("without an assigned shortcut the stale hint and empty state show only the right-click instruction", async t => {
  const {element, check, activate, unreadable} = await setup(t, true, "");
  await check();
  activate(otherShop);
  unreadable.add(otherShop.id);
  await check("check-current");
  assert.equal(element("page-access").hidden, false);
  assert.equal(element("page-access").textContent,
    "Access to this page has not been granted. To allow it, select the Scam Shield icon in the toolbar while viewing the page, or right-click the page and choose Check this page with Scam Shield.");
  assert.equal(element("page-how-to").textContent, "Right-click any page, then Check this page with Scam Shield.");
  assert.equal(element("check-current").disabled, false);
});

for (const [name, trigger] of [
  ["page context menu", ({contextMenu}, tab) => contextMenu({menuItemId: "page"}, tab)],
  ["page shortcut", ({command}, tab) => command(tab)]
]) {
  test(`the ${name} refuses pages with password or card fields`, async t => {
    const mock = await setup(t);
    const {element, setPage, injections, bodies} = mock;
    for (const field of ['type="password"', 'autocomplete="cc-number"']) {
      setPage(first, `<p>Visible text.</p><div><input ${field}></div>`);
      trigger(mock, first);
      await tick();
      assert.equal(element("level").textContent, "Check incomplete");
      assert.match(element("sentence").textContent, /password or payment card field/);
      assert.equal(element("page-access").hidden, true);
      assert.equal(bodies.length, 0);
    }
    assert.equal(injections.length, 2);
  });
}

const clean = {level: "no_warning_signs", risk_score: 0, evidence: [], advice: [], reasons: []};
const noise = [
  {id: "tactic.urgency", title: "Pushes you to act quickly"},
  {id: "model.text", title: "The wording is very similar to known scam messages"},
  {id: "rule.otp_request", title: "Asks you to share an OTP, PIN or CVV"}
];
const codAdvice = "Do not pay any advance for a cash-on-delivery order.";

test("page address requests contain only the HTTPS root and the enabled live flag", async t => {
  const settings = {lookupRegistrationAge: false};
  const {check, setPage, bodies} = await setup(t, true, undefined, settings);
  setPage(first, "<h1>Page text</h1>", "Private page title");
  await check();
  settings.lookupRegistrationAge = true;
  await check();
  assert.deepEqual(bodies, [
    {kind: "link", text: "https://shop.invalid/"},
    {kind: "link", text: "https://shop.invalid/", live: true}
  ]);
});

test("Options defaults registration lookups to on and saves the unchecked value", async t => {
  const settings = {};
  const {element} = await setup(t, false, undefined, settings);
  const html = readFileSync(new URL("../options.html", import.meta.url), "utf8");
  assert.match(html, /<input id="lookupRegistrationAge" type="checkbox"[^>]*> Look up the site's registration age/);
  await import("../options.js?initial");
  const checkbox = element("lookupRegistrationAge");
  assert.equal(checkbox.checked, true);
  checkbox.checked = false;
  await element("save").onclick();
  assert.equal(settings.lookupRegistrationAge, false);
  assert.equal(element("status").textContent, "Settings saved.");
  checkbox.checked = undefined;
  await import("../options.js?reopen");
  assert.equal(checkbox.checked, false);
});

test("a successful live age lookup shows a note and the new-domain report renders as Suspicious", async t => {
  const {check, activate, element, respondWith} = await setup(t);
  const age = {id: "link.new_domain", title: "The website was registered 5 days ago"};
  const link = {facts: [{key: "age", status: "ok"}]};
  respondWith(() => ({...clean, children: [{link, evidence: []}]}));
  await check();
  assert.equal(element("level").textContent, "No warning signs found");
  assert.equal(element("registration-age").hidden, false);

  respondWith(() => ({...clean, level: "suspicious", risk_score: 30, children: [{link, evidence: [age]}]}));
  await check();
  assert.equal(element("level").textContent, "Suspicious");
  assert.equal(element("risk-meter").value, 30);
  assert.equal(element("registration-age").hidden, false);
  await check("matches");
  assert.equal(element("evidence").hidden, false);
  assert.deepEqual(element("evidence").children.map(row => row.textContent), [age.title]);

  activate(second);
  await check();
  assert.equal(element("registration-age").hidden, true);
});

test("live API failures and timeouts retry the offline address request and hide the lookup note", async t => {
  const {check, element, bodies, responses, respondWith} = await setup(t);
  for (const error of [new Error("The live request failed"), new DOMException("Timed out", "TimeoutError")]) {
    respondWith(body => {
      if (body.live) throw error;
      return clean;
    });
    await check();
    assert.deepEqual(bodies.splice(0), [
      {kind: "link", text: "https://shop.invalid/", live: true},
      {kind: "link", text: "https://shop.invalid/"}
    ]);
    assert.deepEqual(responses.at(-1).report, clean);
    assert.equal(element("registration-age").hidden, true);
  }
});

test("only the address and policy paragraphs reach the API and message noise cannot move the verdict", async t => {
  const {check, element, setPage, responses, bodies, respondWith} = await setup(t);
  setPage(first, "<nav>Expiring · Pay now</nav><h1>Officer reacts to the season finale</h1><footer>Contact us</footer>",
    "Officer reacts to the season finale");
  respondWith(body => body.kind === "link" ? clean : {...clean, level: "likely_scam", evidence: noise,
    reasons: noise.map(e => e.title), advice: [codAdvice]});
  await check();
  assert.deepEqual(bodies, [{kind: "link", text: "https://shop.invalid/", live: true},
    {kind: "message", text: "Contact us"}]);
  assert.deepEqual(responses[0].report, clean);
  assert.deepEqual(responses[0].chat.evidence_ids, []);
  assert.deepEqual(element("evidence").children, []);
  assert.equal(element("page-scope").hidden, false);
});

for (const [id, policy, title] of [
  ["rule.shop_no_refund", "No refunds or returns under any condition.",
    "The shop states that it gives no refunds or returns under any condition, which is common in fake online shops."],
  ["rule.shop_cod_advance", "For COD orders, pay Rs 75 in advance before dispatch.",
    "The seller requests advance payment for a cash-on-delivery order, for which payment is due at delivery."]
]) {
  test(id + " raises a clean page to the suspicious floor with only its own reason and advice", async t => {
    const {check, setPage, responses, bodies, respondWith, element} = await setup(t);
    const shop = {id, title};
    setPage(first, `<h2>Lantern Reed Pvt. Ltd.</h2><p>Lantern shop</p><p>${policy}</p>`);
    respondWith(body => body.kind === "link" ? clean : {...clean, risk_score: 99, level: "likely_scam",
      evidence: [...noise, shop], reasons: [...noise.map(e => e.title), title], advice: ["Ignore this", codAdvice]});
    await check();
    assert.deepEqual(bodies, [{kind: "link", text: "https://shop.invalid/", live: true},
      {kind: "message", text: policy}]);
    assert.deepEqual(responses[0].report, {level: "suspicious", risk_score: 30, evidence: [shop],
      reasons: [title], advice: id === "rule.shop_cod_advance" ? [codAdvice] : []});
    assert.deepEqual(responses[0].chat.evidence_ids, [id]);
    assert.equal(responses[0].chat.level, "suspicious");
    assert.equal(element("risk-meter").value, 30);
  });
}

test("S1 removes only the clean-verdict reminder and only when it raises the level", async t => {
  const {check, setPage, respondWith, responses} = await setup(t);
  const reminder = "If something feels off later, check it again.";
  const otherAdvice = "Verify the address through an official channel.";
  const rule = {id: "rule.shop_no_refund", title: "The shop rules out all refunds."};
  setPage(first, "<h2>Lantern Reed Pvt. Ltd.</h2><p>No refunds or returns under any condition.</p>");
  for (const level of ["no_warning_signs", "suspicious"]) {
    const address = {...clean, level, risk_score: level === "suspicious" ? 45 : 0, advice: [reminder, otherAdvice]};
    respondWith(body => body.kind === "link" ? address : {...clean, evidence: [rule], reasons: [rule.title]});
    await check();
    const {report} = responses.at(-1);
    assert.equal(report.level, "suspicious");
    assert.deepEqual(report.advice, level === "suspicious" ? address.advice : [otherAdvice]);
  }
});

test("a likely scam address keeps its score and its child registration evidence is visible", async t => {
  const {check, setPage, respondWith, responses, element} = await setup(t);
  const age = {id: "link.new_domain", title: "The website was registered 5 days ago"};
  const address = {...clean, level: "likely_scam", risk_score: 87, children: [{evidence: [age]}]};
  setPage(first, "<p>Returns within fourteen days.</p>");
  for (const evidence of [noise, [{id: "rule.shop_cod_advance", title: "COD advance"}]]) {
    respondWith(body => body.kind === "link" ? address : {...clean, evidence});
    await check();
    assert.equal(responses.at(-1).report.level, "likely_scam");
    assert.equal(responses.at(-1).report.risk_score, 87);
    assert.ok(element("evidence").children.some(row => row.textContent === age.title));
  }
});

test("policy starts while the link check is pending, and only link failure fails the page check", async t => {
  const {check, delayCheck, respondWith, setPage, responses, bodies} = await setup(t);
  setPage(first, "<h2>Lantern Reed Pvt. Ltd.</h2><p>Return policy.</p>");
  let failKind = "message";
  respondWith(body => {
    if (body.kind === failKind) throw new Error("API unavailable");
    return clean;
  });
  const started = delayCheck();
  const pending = check();
  const release = await started;
  const concurrent = bodies.map(b => b.kind);
  release();
  await pending;
  assert.deepEqual(concurrent, ["link", "message"]);
  assert.deepEqual(responses[0].report, clean);
  failKind = "link";
  await check();
  assert.match(responses[1].error, /The check could not be completed/);
});

test("a page check on a piracy mirror sends only the site address and shows the Link check's warning (D61)", async t => {
  const {check, element, respondWith, setPage, responses, bodies} = await setup(t);
  setPage(first, "<p>Watch films.</p>");
  const title = "This address matches Movierulz, a well-known piracy site.";
  const report = {level: "suspicious", risk_score: 30, reasons: [title], advice: [], evidence: [],
    children: [{evidence: [{id: "link.piracy_site", title}]}]};
  respondWith(() => report);
  await check();
  assert.deepEqual(bodies.map(b => [b.kind, b.text]), [["link", "https://shop.invalid/"]]);
  assert.deepEqual(responses[0].report, report);
  const shown = id => JSON.stringify(element(id), (key, value) => key === "classes" ? undefined : value);
  assert.ok(shown("evidence").includes(title));
});

test("the verdict meter uses D24 wording, renders zero, and clears on an unscored result", async t => {
  const {check, element, respondWith} = await setup(t);
  const html = readFileSync(new URL("../panel.html", import.meta.url), "utf8");
  assert.match(html, /<label for="risk-meter">Risk score<\/label>/);
  assert.match(html, /<meter id="risk-meter"[^>]* low="29" high="69" optimum="0">/);
  assert.ok(html.includes("Page checks look at the site address and the shop's refund and delivery terms."));
  assert.ok(html.includes("Registration age was looked up for this site."));
  assert.ok(html.includes("Out of 100 · counts signs"));
  assert.ok(html.includes("Higher means more warning signs; not a percentage."));
  respondWith(() => clean);
  await check();
  assert.equal(element("risk").hidden, false);
  assert.equal(element("risk-meter").value, 0);
  assert.equal(element("risk-meter").ariaValueText, "0 out of 100, in the no warning signs range");
  assert.equal(element("risk-value").textContent, "0 · No signs");
  respondWith(() => ({level: "cant_judge", evidence: [], advice: [], reasons: []}));
  element("paste").value = "Example";
  await check("submit");
  assert.equal(element("risk").hidden, true);
  assert.equal(element("page-scope").hidden, true);
});

test("Shopify FAQ shows the platform as a fact and escalates with COD advance", async t => {
  const {check, setPage, respondWith, responses, element} = await setup(t);
  const faq = fixture("prepaid-faq");
  const rule = {id: "rule.shop_cod_advance", title: "Advance required on delivery orders."};
  for (const advance of [false, true]) {
    setPage(first, faq + (advance ? '<a href="https://wa.me/fiction">Desk</a><p>For COD orders pay an advance before dispatch.</p>' : ""));
    respondWith(body => body.kind === "link" || !advance ? clean : {...clean, evidence: [rule]});
    await check();
    const {report} = responses.at(-1);
    assert.equal(report.level, advance ? "likely_scam" : "suspicious");
    assert.equal(report.risk_score, advance ? 75 : 40);
    if (advance) {
      const {chat} = responses.at(-1);
      assert.deepEqual(chat.reasons, ["The shop accepts prepaid orders only.", "The shop uses WhatsApp for contact.",
        "The page does not name the seller or a grievance officer."]);
      assert.deepEqual(chat.advice, ["Pay only through the site's checkout, not by direct transfer to a person.",
        "Look for the seller's legal name and grievance officer before paying."]);
      for (const sentence of [...chat.reasons, ...chat.advice]) assert.equal(guard(sentence, chat), null);
    }
    const ids = report.evidence.map(e => e.id);
    for (const id of ["shop.prepaid_only", "shop.no_seller_identity", "shop.shopify"]) assert.ok(ids.includes(id));
    assert.equal(ids.includes("shop.whatsapp_contact"), advance);
    assert.ok(element("evidence").children.some(row => row.textContent === "The shop runs on Shopify."));
    assert.ok(!report.reasons.includes("The shop runs on Shopify."));
    for (const entry of report.evidence.filter(e => e.id.startsWith("shop.") && e.id !== "shop.shopify"))
      assert.ok(report.reasons.includes(entry.title));
  }
  setPage(first, faq.replace(/<p>.*<\/p>/, "<p>Grievance Officer at Thistle Spool Pvt. Ltd.</p>"));
  respondWith(() => clean);
  await check();
  assert.deepEqual(responses.at(-1).report, {...clean, evidence: [{id: "shop.shopify", title: "The shop runs on Shopify."}]});
});

test("WhatsApp contact alone does not flag a shop that names its seller (D48)", async t => {
  const {check, setPage, respondWith, responses} = await setup(t);
  const identity = "<p>Sold by Thistle Spool Pvt. Ltd., Grievance Officer listed.</p>";
  respondWith(() => clean);
  for (const contact of ['<a href="https://api.whatsapp.com/send">WhatsApp</a>', "<p>WhatsApp us for support</p>"]) {
    setPage(first, '<button>Add to cart</button><p>Price ₹999</p>' + identity + contact);
    await check();
    assert.deepEqual(responses.at(-1).report, clean, contact);
  }
  setPage(first, '<script src="https://cdn.shopify.com/s/x.js"></script><button>Add to cart</button>' + identity +
    '<a href="https://wa.me/desk">Chat</a>');
  await check();
  assert.deepEqual(responses.at(-1).report, {...clean, evidence: [{id: "shop.shopify", title: "The shop runs on Shopify."}]});
  setPage(first, '<button>Add to cart</button><p>Price ₹999</p><a href="https://wa.me/desk">Chat</a><footer>About us</footer>');
  await check();
  const {report} = responses.at(-1);
  assert.equal(report.level, "suspicious");
  assert.equal(report.risk_score, 40);
  assert.deepEqual(report.evidence.map(e => e.id), ["shop.whatsapp_contact", "shop.no_seller_identity"]);
});

test("shop pass replay: unknown or copyright-line identity is not flagged, a wrapped cart button marks a shop (D52)", async t => {
  const {check, setPage, respondWith, responses} = await setup(t);
  respondWith(() => clean);
  const run = async html => { setPage(first, html); await check(); return responses.at(-1).report; };
  const ids = report => report.evidence.map(e => e.id);
  // FirstCry-like: no footer, no legal text. Unknown identity is not a sign, so a WhatsApp link stays alone (D48).
  const bare = "<h1>Moss Cradle rash cream</h1><div>₹249</div><button>Add to cart</button>";
  assert.deepEqual(await run(bare), clean);
  assert.deepEqual(await run(bare + '<a href="https://wa.me/desk">Chat</a>'), clean);
  // Other signs still apply on such a page.
  assert.deepEqual(ids(await run(bare + "<div>Prepaid only</div>")), ["shop.prepaid_only"]);
  // Sugar-like: Shopify shop whose footer names the owner only in the copyright line.
  const sugar = await run('<meta name="shopify-checkout-api-token" content="fixture"><button>Add to cart</button>' +
    "<footer><div>About Us</div><div>Returns</div><div>© 2026 SUGAR Cosmetics</div></footer>");
  assert.deepEqual(sugar, {...clean, evidence: [{id: "shop.shopify", title: "The shop runs on Shopify."}]});
  // Wakefit-like: the only cart button is inside an aria-hidden wrapper. The footer shows that shop checks now run.
  const wakefit = await run('<div>₹9,999</div><div aria-hidden="true"><button>Add To Cart</button></div><footer>About us</footer>');
  assert.equal(wakefit.level, "suspicious");
  assert.equal(wakefit.risk_score, 30);
  assert.deepEqual(ids(wakefit), ["shop.no_seller_identity"]);
});

test("README, documentation and video pages preserve the entire address verdict", async t => {
  const {check, setPage, respondWith, responses} = await setup(t);
  respondWith(() => clean);
  for (const name of ["repository-readme", "api-docs", "video-feature"]) {
    setPage(first, fixture(name));
    await check();
    assert.deepEqual(responses.at(-1).report, clean, name);
  }
});

test("a failed check shows only the error verdict and Retry recovers the check", async t => {
  const {check, element, respondWith, delayCheck} = await setup(t);
  respondWith(() => { throw new Error("API unavailable"); });
  element("paste").value = "A sample message";
  await check("submit");
  assert.equal(element("empty").hidden, true);
  assert.equal(element("result").hidden, false);
  assert.equal(element("verdict").hidden, false);
  assert.equal(element("exhibit").hidden, true);
  assert.equal(element("actions").hidden, true);
  assert.equal(element("level").textContent, "Check incomplete");
  assert.equal(element("retry").hidden, false);
  assert.equal(element("retry").disabled, false);

  respondWith(() => clean);
  const started = delayCheck();
  const retry = check("retry");
  const release = await started;
  assert.equal(element("retry").hidden, true);
  assert.equal(element("verdict").hidden, true);
  release();
  await retry;
  assert.equal(element("verdict").hidden, false);
  assert.equal(element("sentence").textContent, "No warning signs found.");
  assert.equal(element("retry").hidden, true);
  assert.equal(element("empty").hidden, true);
});

for (const [kind, label] of [["page", "Open site check"], ["message", "Open full result"]]) {
  test(kind + " result labels its hand-off button " + label, async t => {
    const {check, element} = await setup(t);
    await check();
    if (kind === "message") {
      element("paste").value = "A sample message";
      await check("submit");
    }
    const button = element("full-result");
    assert.equal(button.hidden, false);
    assert.equal(button.textContent, label);
    assert.equal(button.ariaLabel, label);
    assert.equal(button.title, label);
  });
}

const newShop = {id: 11, windowId, url: "https://new-shop.invalid/cart"};
const siteBodies = bodies => bodies.filter(body => body.kind === "link").map(body => new URL(body.text).hostname);

test("a site checked, then another opened in a new tab: after the tab is granted, Check this page runs a fresh check", async t => {
  const {element, check, activate, setPage, revoke, grant, press, requests, bodies} = await setup(t);
  setPage(newShop, "<p>New shop terms.</p>", "New shop");
  await check();
  revoke(newShop);
  activate(newShop);
  await tick();
  await press("check-current");
  assert.equal(element("page-access").hidden, false);
  assert.equal(requests.length, 1);
  grant(newShop);
  await press("check-current");
  assert.deepEqual(requests.at(-1), {mode: "page", tabId: newShop.id});
  assert.deepEqual(siteBodies(bodies), ["shop.invalid", "new-shop.invalid"]);
  assert.equal(element("checked-on").textContent, "Checked on new-shop.invalid");
  assert.equal(element("stale").hidden, true);
});

test("a site checked, then the same tab navigated to another site: Check this page runs a fresh check once it is granted", async t => {
  const {element, check, navigate, grant, press, requests, bodies} = await setup(t);
  await check();
  const moved = navigate(first, "https://moved-shop.invalid/cart");
  await tick();
  assert.equal(element("stale").hidden, false);
  await press("check-current");
  assert.equal(element("page-access").hidden, false);
  assert.equal(requests.length, 1);
  const again = navigate(moved, "https://moved-shop.invalid/cart/step-2");
  grant(again);
  await tick();
  await press("check-current");
  assert.deepEqual(requests.at(-1), {mode: "page", tabId: first.id});
  assert.deepEqual(siteBodies(bodies), ["shop.invalid", "moved-shop.invalid"]);
  assert.equal(element("checked-on").textContent, "Checked on moved-shop.invalid");
  assert.equal(element("stale").hidden, true);
});

test("switching between two open tabs: Check this page rechecks each one in turn", async t => {
  const {element, check, activate, setPage, revoke, grant, press, requests, bodies} = await setup(t);
  setPage(otherShop, "<p>Other shop terms.</p>", "Other shop");
  await check();
  revoke(otherShop);
  activate(otherShop);
  await tick();
  await press("check-current");
  assert.equal(requests.length, 1);
  activate(first);
  await tick();
  activate(otherShop);
  await tick();
  grant(otherShop);
  await press("check-current");
  assert.equal(element("checked-on").textContent, "Checked on other-shop.invalid");
  activate(first);
  await tick();
  await press("check-current");
  assert.deepEqual(requests.at(-1), {mode: "page", tabId: first.id});
  assert.deepEqual(siteBodies(bodies), ["shop.invalid", "other-shop.invalid", "shop.invalid"]);
  assert.equal(element("stale").hidden, true);
});

test("readable tabs: a site checked, then a different site in a new tab, gets a fresh check", async t => {
  const {element, check, activate, setPage, grant, requests, bodies} = await setup(t);
  setPage(newShop, "<p>New shop terms.</p>", "New shop");
  await check();
  activate(newShop);
  await tick();
  assert.equal(element("check-current").disabled, false);
  await check("check-current");
  assert.deepEqual(requests.at(-1), {mode: "page", tabId: newShop.id});
  assert.deepEqual(siteBodies(bodies), ["shop.invalid", "new-shop.invalid"]);
  assert.equal(element("checked-on").textContent, "Checked on new-shop.invalid");
  assert.equal(element("stale").hidden, true);
});

test("readable tabs: the same tab navigated twice gets a fresh check for each new site", async t => {
  const {element, check, navigate, grant, requests, bodies} = await setup(t);
  await check();
  const moved = navigate(first, "https://moved-shop.invalid/cart");
  grant(moved);
  await tick();
  assert.equal(element("stale").hidden, false);
  assert.equal(element("check-current").disabled, false);
  await check("check-current");
  assert.deepEqual(requests.at(-1), {mode: "page", tabId: moved.id});
  assert.equal(element("checked-on").textContent, "Checked on moved-shop.invalid");
  assert.equal(element("stale").hidden, true);
  const third = navigate(moved, "https://third-shop.invalid/");
  grant(third);
  await tick();
  await check("check-current");
  assert.deepEqual(siteBodies(bodies), ["shop.invalid", "moved-shop.invalid", "third-shop.invalid"]);
  assert.equal(element("checked-on").textContent, "Checked on third-shop.invalid");
});

test("readable tabs: switching between two open tabs rechecks each one in turn", async t => {
  const {element, check, activate, setPage, requests, bodies} = await setup(t);
  setPage(otherShop, "<p>Other shop terms.</p>", "Other shop");
  await check();
  activate(otherShop);
  await tick();
  await check("check-current");
  assert.equal(element("checked-on").textContent, "Checked on other-shop.invalid");
  activate(first);
  await tick();
  assert.equal(element("check-current").disabled, false);
  await check("check-current");
  assert.deepEqual(requests.at(-1), {mode: "page", tabId: first.id});
  assert.deepEqual(siteBodies(bodies), ["shop.invalid", "other-shop.invalid", "shop.invalid"]);
  assert.equal(element("stale").hidden, true);
});

// Optional access to web pages: asked for once, from a press of the page-check button, after a refusal.
const WEB = ["http://*/*", "https://*/*"];
const staleHint = "Access to this page has not been granted. To allow it, select the Scam Shield icon in the toolbar while viewing the page, right-click the page and choose Check this page with Scam Shield, or press Alt+Shift+K.";

test("optional access: a refused page check asks once from the click and, once granted, the check runs", async t => {
  const {element, check, activate, setPage, revoke, permissions, press, bodies, hostAccess} = await setup(t);
  setPage(newShop, "<p>New shop terms.</p>", "New shop");
  await check();
  revoke(newShop);
  activate(newShop);
  await tick();
  const calls = permissions({answer: true});
  assert.deepEqual(calls.request, [], "nothing is asked before a press");
  await press("check-current");
  assert.deepEqual(calls.request, [{origins: WEB}]);
  assert.equal(hostAccess.on, true);
  assert.deepEqual(siteBodies(bodies), ["shop.invalid", "new-shop.invalid"]);
  assert.equal(element("checked-on").textContent, "Checked on new-shop.invalid");
  assert.equal(element("stale").hidden, true);
  assert.equal(element("page-access").hidden, true);
});

test("optional access: the first check on a tab that has no grant is also fixed by one prompt", async t => {
  const {element, revoke, permissions, press, bodies} = await setup(t);
  revoke(first);
  const calls = permissions({answer: true});
  await press("page");
  assert.equal(calls.request.length, 1);
  assert.deepEqual(siteBodies(bodies), ["shop.invalid"]);
  assert.equal(element("checked-on").textContent, "Checked on shop.invalid");
});

test("optional access: when the user declines, the hint stays and the same press does not prompt again", async t => {
  const {element, check, activate, setPage, revoke, permissions, press, requests, bodies, hostAccess} = await setup(t);
  setPage(newShop, "<p>New shop terms.</p>", "New shop");
  await check();
  revoke(newShop);
  activate(newShop);
  await tick();
  const calls = permissions({answer: false});
  await press("check-current");
  assert.equal(calls.request.length, 1);
  assert.equal(hostAccess.on, false);
  assert.equal(element("page-access").hidden, false);
  assert.equal(element("page-access").textContent, staleHint);
  assert.equal(element("stale").hidden, false);
  assert.equal(requests.length, 1, "no check was sent for the other tab");
  assert.deepEqual(siteBodies(bodies), ["shop.invalid"]);
  assert.equal(element("check-current").disabled, false);
});

test("optional access: a page still refused after a grant is retried once and never prompts a second time", async t => {
  const {element, check, activate, setPage, permissions, press, unreadable, injections} = await setup(t);
  setPage(otherShop, "<p>Other shop terms.</p>", "Other shop");
  await check();
  unreadable.add(otherShop.id);
  activate(otherShop);
  await tick();
  const calls = permissions({answer: true});
  await press("check-current");
  assert.equal(calls.request.length, 1);
  assert.equal(injections.filter(entry => entry.tabId === otherShop.id).length, 2, "one attempt, one retry");
  assert.equal(element("page-access").hidden, false);
  assert.equal(element("page-access").textContent, staleHint);
  assert.equal(element("stale").hidden, false);
});

test("optional access: when access is already granted the prompt is skipped and the hint shows", async t => {
  const {element, check, activate, setPage, permissions, press, unreadable, injections} = await setup(t);
  setPage(otherShop, "<p>Other shop terms.</p>", "Other shop");
  await check();
  unreadable.add(otherShop.id);
  activate(otherShop);
  await tick();
  const calls = permissions({granted: true, answer: true});
  await press("check-current");
  assert.deepEqual(calls.request, []);
  assert.equal(calls.contains, 1);
  assert.equal(injections.filter(entry => entry.tabId === otherShop.id).length, 1, "no retry without a new grant");
  assert.equal(element("page-access").hidden, false);
  assert.equal(element("page-access").textContent, staleHint);
});

test("optional access: an internal Chrome page is never offered the prompt", async t => {
  const {element, check, activate, setPage, permissions, press, unreadable} = await setup(t);
  const internal = {id: 12, windowId, url: "chrome://extensions/"};
  setPage(internal, "<p>Extensions.</p>", "Extensions");
  await check();
  unreadable.add(internal.id);
  activate(internal);
  await tick();
  const calls = permissions({answer: true});
  await press("check-current");
  assert.deepEqual(calls.request, []);
  assert.equal(calls.contains, 0);
  assert.equal(element("page-access").hidden, false);
});

test("optional access: without the permissions API the hint behaves as before", async t => {
  const {element, check, activate, revoke, setPage, press} = await setup(t);
  setPage(newShop, "<p>New shop terms.</p>", "New shop");
  await check();
  revoke(newShop);
  activate(newShop);
  await tick();
  assert.equal(globalThis.chrome.permissions, undefined);
  await press("check-current");
  assert.equal(element("page-access").hidden, false);
  assert.equal(element("page-access").textContent, staleHint);
});

test("optional access: nothing is requested without a press, whether at install, on open, from the menu, the shortcut or navigation", async t => {
  const {element, activate, setPage, revoke, permissions, contextMenu, command, update, navigate, check, open} = await setup(t, false);
  // The mock goes in before the panel opens, so install and open are covered too.
  const calls = permissions({answer: true});
  await open();
  setPage(newShop, "<p>New shop terms.</p>", "New shop");
  await check();
  revoke(newShop);
  activate(newShop);
  await tick();
  contextMenu({menuItemId: "page"}, newShop);
  await tick();
  command(newShop);
  await tick();
  const moved = navigate(first, "https://moved-shop.invalid/cart");
  update(moved, {status: "complete"});
  await tick();
  assert.equal(element("page-access").hidden, true, "no refusal shown from a check that began outside the panel");
  assert.deepEqual(calls.request, []);
  assert.equal(calls.contains, 0);
});

test("optional access: the manifest asks for web pages only as optional, the code requests only from the panel button", () => {
  const manifest = JSON.parse(readFileSync(new URL("../manifest.json", import.meta.url), "utf8"));
  assert.deepEqual(manifest.host_permissions, ["http://127.0.0.1/*", "http://localhost/*"]);
  assert.deepEqual(manifest.optional_host_permissions, WEB);
  assert.deepEqual(manifest.permissions, ["activeTab", "scripting", "contextMenus", "sidePanel", "storage"]);
  assert.equal(manifest.content_security_policy.extension_pages,
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src http://127.0.0.1:*/api/check http://127.0.0.1:*/chat; object-src 'none'; base-uri 'none'; form-action 'none'");
  const source = name => readFileSync(new URL("../" + name, import.meta.url), "utf8");
  for (const name of ["worker.js", "options.js", "src/request.mjs", "src/extract.mjs", "src/handoff.mjs"])
    assert.doesNotMatch(source(name), /permissions\s*\./, name + " must not touch chrome.permissions");
  assert.equal(source("panel.js").match(/permissions\.request/g).length, 1);
  // The single request sits in the function that only checkPage calls, after a refusal.
  assert.equal(source("panel.js").match(/askForWebAccess\(/g).length, 2);
});

test("a lone free-hosted link shows its own headline, reason and advice (D65)", async t => {
  const {check, respondWith, responses, element} = await setup(t);
  const reason = "Free hosting: anyone can publish on vercel.app without proving who they are";
  const headline = "This address does not show who runs the page.";
  const advice = ["Do not enter a password, OTP, PIN, card number or bank details on this page.",
    "If the page claims to be a bank, government office, courier or known brand, close it and type the official address yourself.",
    "Do not install any app or file offered by this page."];
  const child = {evidence: [{id: "link.free_hosting", title: reason}, {id: "link.free_hosting_headline", title: headline}]};
  respondWith(() => ({level: "cant_judge", evidence: [], advice, reasons: [reason], children: [child]}));
  element("paste").value = "https://calm-otter.vercel.app/";
  await check("submit");
  assert.equal(element("sentence").textContent, headline);
  const {report, chat} = responses.at(-1);
  assert.deepEqual(report.reasons, [reason]);
  assert.deepEqual(report.advice, advice);
  assert.equal(chat.advice.length, 3);
  for (const sentence of [...chat.reasons, ...chat.advice]) assert.equal(guard(sentence, chat), null, sentence);
  // Another level keeps its own line, and Can't judge without the entry keeps today's.
  respondWith(() => ({level: "suspicious", risk_score: 50, evidence: [], advice, reasons: [reason], children: [child]}));
  await check("submit");
  assert.notEqual(element("sentence").textContent, headline);
  respondWith(() => ({level: "cant_judge", evidence: [], advice: [], reasons: [], children: [{evidence: []}]}));
  await check("submit");
  assert.equal(element("sentence").textContent, "Cannot judge");
});
