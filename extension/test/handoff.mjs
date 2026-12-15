import assert from "node:assert/strict";
import test from "node:test";
import {runInNewContext} from "node:vm";
import {
  appAddress, APP_UNAVAILABLE, buildPayload, createHandoffs, DEFAULT_APP_ADDRESS, HANDOFF_EXPIRED, postToApp
} from "../src/handoff.mjs";
import {projectReport} from "../src/chat/context.js";
import {message, payment} from "../src/request.mjs";

const origin = DEFAULT_APP_ADDRESS;
const url = origin + "/";
const text = "https://example.invalid/?secret=checked#fragment";
const payload = buildPayload({kind: "link", text});

test("builds an input-only payload for every result kind", () => {
  const envelope = {source: "scam-shield-extension", version: 1};
  for (const [kind, body, mode, fields] of [
    ["message", {kind: "message", text}, undefined, {text}],
    ["page", {kind: "message", text}, "page", {text}],
    ["link", {kind: "link", text}, undefined, {text}],
    ["email", {kind: "email", subject: "Subject", body: text, from_address: "x@example.invalid"}, "email",
      {subject: "Subject", body: text, from_address: "x@example.invalid"}],
    ["upi_id", payment(" example@upi "), undefined, {text: "example@upi"}],
    ["payment_request", payment("Pay ₹20 to example@upi"), undefined, {text: "Pay ₹20 to example@upi"}],
  ]) {
    assert.deepEqual(buildPayload({...body, report: {level: "safe"}}, mode), {...envelope, kind, ...fields});
  }
});

test("the app address accepts only plain HTTP loopback origins", () => {
  assert.equal(appAddress("http://localhost:4321/").href, "http://localhost:4321/");
  assert.equal(appAddress(DEFAULT_APP_ADDRESS).href, url);
  for (const address of [
    "https://localhost:5173", "http://localhost.example.invalid", "http://localhost@127.0.0.1",
    "http://127.0.0.1:0", "http://127.0.0.1:99999", "http://2130706433", "http://127.1",
    url + "?checked", url + "#checked", url + "checked", url + "?"
  ]) assert.throws(() => appAddress(address));
});

function chromeEvent() {
  const listeners = new Set();
  return {
    addListener: listener => listeners.add(listener),
    removeListener: listener => listeners.delete(listener),
    emit: (...args) => { for (const listener of listeners) listener(...args); },
    count: () => listeners.size
  };
}

function fakeChrome(initialStatus = "loading", initialUrl = url) {
  const opened = [], injections = [];
  const tabs = {
    onUpdated: chromeEvent(),
    onRemoved: chromeEvent(),
    async create(options) { opened.push(options); return {id: 7}; },
    async get() { return {status: initialStatus, url: initialUrl}; }
  };
  const handoffs = createHandoffs(tabs, async details => {
    injections.push(details);
    return [{result: true}];
  }, async () => origin);
  return {handoffs, tabs, opened, injections};
}

test("opens only the plain app URL and injects once in its loaded tab", async () => {
  const {handoffs, tabs, opened, injections} = fakeChrome();
  const token = handoffs.remember(payload);
  const result = handoffs.open(token, 3);
  await new Promise(setImmediate);
  assert.deepEqual(opened, [{url, windowId: 3}]);
  assert.deepEqual(injections, []);
  tabs.onUpdated.emit(8, {status: "complete"}, {status: "complete", url});
  assert.deepEqual(injections, []);
  tabs.onUpdated.emit(7, {status: "complete"}, {status: "complete", url});
  assert.deepEqual(await result, {});
  assert.equal(injections.length, 1);
  assert.deepEqual(injections[0].target, {tabId: 7});
  assert.equal(injections[0].func, postToApp);
  assert.deepEqual(injections[0].args.slice(0, 2), [url, payload]);
  assert.deepEqual(await handoffs.open(token, 3), {error: HANDOFF_EXPIRED});
  assert.equal(tabs.onUpdated.count(), 0);
  assert.equal(tabs.onRemoved.count(), 0);
});

async function fakePanel(t) {
  const {tabs, opened} = fakeChrome("complete");
  const elements = new Map();
  const element = id => {
    if (!elements.has(id)) elements.set(id, {append() {}, replaceChildren() {}, classList: {toggle() {}}});
    return elements.get(id);
  };
  const pagehide = chromeEvent(), checks = chromeEvent(), probes = [], deliveries = [];
  const report = {level: "suspicious", reasons: [], advice: [], evidence: []};
  globalThis.window = {
    addEventListener(name, listener) { if (name === "pagehide") pagehide.addListener(listener); }
  };
  globalThis.document = {getElementById: element, createElement: () => ({append() {}})};
  globalThis.chrome = {
    windows: {getCurrent: async () => ({id: 3})},
    tabs: {...tabs, query: async () => [], onActivated: chromeEvent()},
    storage: {local: {get: async defaults => defaults}},
    runtime: {
      connect: () => ({onMessage: checks, onDisconnect: chromeEvent()}),
      sendMessage: async ({body}) => ({
        report, chat: projectReport(report, body.kind, [body.text]), fingerprints: {}, fullResult: buildPayload(body)
      })
    },
    scripting: {
      executeScript(details) {
        if (details.args[1] === null) {
          return new Promise(resolve => probes.push({
            details, ready: () => resolve([{result: true, documentId: "app-document"}])
          }));
        }
        deliveries.push(details);
        return Promise.resolve([{result: true}]);
      }
    }
  };
  t.after(() => { delete globalThis.window; delete globalThis.document; delete globalThis.chrome; });
  await import("../panel.js?test=" + encodeURIComponent(t.name));
  return {
    opened, probes, deliveries, button: element("full-result"), status: element("full-status"),
    close: () => pagehide.emit(),
    async check(text) {
      checks.emit({body: message(text)});
      await new Promise(setImmediate);
    }
  };
}

test("the panel opens the result 60 seconds after the verdict and clears it on delivery", async t => {
  t.mock.timers.enable({apis: ["Date", "setTimeout"]});
  const {check, button, opened, probes, deliveries} = await fakePanel(t);
  await check(text);
  t.mock.timers.tick(60000);
  const attempt = button.onclick();
  await new Promise(setImmediate);
  assert.deepEqual(opened, [{url, windowId: 3}]);
  assert.deepEqual(probes[0].details.args, [url, null, 75000]);
  probes[0].ready();
  await attempt;
  assert.equal(deliveries.length, 1);
  assert.deepEqual(deliveries[0].target, {tabId: 7, documentIds: ["app-document"]});
  assert.deepEqual(deliveries[0].args, [url, buildPayload(message(text)), 75000, false]);
  assert.equal(button.hidden, true);
  await button.onclick();
  assert.equal(opened.length, 1);
});

test("the panel clears a closed result and cancels its pending hand-off", async t => {
  const {check, close, button, opened, probes, deliveries} = await fakePanel(t);
  await check(text);
  const attempt = button.onclick();
  await new Promise(setImmediate);
  close();
  await attempt;
  probes[0].ready();
  await button.onclick();
  assert.equal(button.hidden, true);
  assert.equal(opened.length, 1);
  assert.deepEqual(deliveries, []);
});

test("a new check clears the old result and cancels its pending hand-off", async t => {
  const {check, button, status, opened, probes, deliveries} = await fakePanel(t);
  await check(text);
  const oldAttempt = button.onclick();
  await new Promise(setImmediate);
  const replacement = check("Next message");
  assert.equal(button.hidden, true);
  await button.onclick();
  await replacement;
  await oldAttempt;
  probes[0].ready();
  assert.equal(opened.length, 1);
  assert.deepEqual(deliveries, []);
  assert.equal(status.hidden, true);
  const newAttempt = button.onclick();
  await new Promise(setImmediate);
  probes[1].ready();
  await newAttempt;
  assert.deepEqual(deliveries.map(details => details.args[1]), [buildPayload(message("Next message"))]);
});

test("app readiness times out at 15 seconds and the panel can retry the same result", async t => {
  t.mock.timers.enable({apis: ["Date", "setTimeout"]});
  const {check, button, status, opened, probes, deliveries} = await fakePanel(t);
  await check(text);
  const firstAttempt = button.onclick();
  await new Promise(setImmediate);
  t.mock.timers.tick(14999);
  assert.equal(button.disabled, true);
  assert.equal(status.hidden, true);
  t.mock.timers.tick(1);
  await firstAttempt;
  assert.equal(button.disabled, false);
  assert.equal(status.textContent, APP_UNAVAILABLE);
  const retry = button.onclick();
  await new Promise(setImmediate);
  probes[0].ready();
  await new Promise(setImmediate);
  assert.deepEqual(deliveries, []);
  assert.equal(button.disabled, true);
  assert.equal(opened.length, 2);
  assert.deepEqual(probes[1].details.args, [url, null, 30000]);
  probes[1].ready();
  await retry;
  assert.deepEqual(deliveries.map(details => details.args[1]), [buildPayload(message(text))]);
});

test("a stalled load fails at 10 seconds and cannot inject on late completion", async t => {
  t.mock.timers.enable({apis: ["Date", "setTimeout"]});
  const {handoffs, tabs, injections} = fakeChrome();
  const token = handoffs.remember(payload);
  const pending = handoffs.open(token, 3);
  await new Promise(setImmediate);
  t.mock.timers.tick(10000);
  assert.deepEqual(await pending, {error: APP_UNAVAILABLE});
  tabs.onUpdated.emit(7, {status: "complete"}, {status: "complete", url});
  assert.deepEqual(injections, []);
  assert.deepEqual(await handoffs.open(token, 3), {error: HANDOFF_EXPIRED});
});

test("a fast load is handled and a different destination receives no payload", async () => {
  const loaded = fakeChrome("complete");
  assert.deepEqual(await loaded.handoffs.open(loaded.handoffs.remember(payload), 3), {});
  assert.equal(loaded.injections.length, 1);
  const redirected = fakeChrome("complete", "http://localhost:5173/");
  assert.deepEqual(await redirected.handoffs.open(redirected.handoffs.remember(payload), 3), {error: APP_UNAVAILABLE});
  assert.deepEqual(redirected.injections, []);
});

test("the serialized script waits for app readiness and posts once to the verified origin", async () => {
  let ready = false, notify, disconnected = false;
  const sent = [];
  const result = runInNewContext("(" + postToApp + ")(url, payload, deadline)", {
    url, payload, deadline: Date.now() + 1000,
    location: {href: url, origin},
    document: {documentElement: {hasAttribute: () => ready}},
    window: {postMessage: (...args) => sent.push(args)},
    MutationObserver: class {
      constructor(callback) { notify = callback; }
      observe() {}
      disconnect() { disconnected = true; }
    },
    setTimeout, clearTimeout
  });
  assert.deepEqual(sent, []);
  ready = true;
  notify();
  assert.equal(await result, true);
  assert.deepEqual(sent, [[payload, origin]]);
  assert.equal(disconnected, true);
});
