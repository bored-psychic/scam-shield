export const DEFAULT_APP_ADDRESS = "http://127.0.0.1:5173";
export const APP_UNAVAILABLE = "The Scam Shield app is not running. Start it with ./run.sh.";
export const HANDOFF_EXPIRED = "Check the item again to open its full result.";
const HANDOFF_MS = 15000;
const LOAD_MS = 10000;

export function appAddress(value) {
  const address = value.trim();
  const match = /^http:\/\/(?:localhost|127\.0\.0\.1)(?::(\d{1,5}))?\/?$/i.exec(address);
  if (!match || (match[1] && (+match[1] < 1 || +match[1] > 65535)))
    throw new Error("Enter a plain HTTP address on localhost or 127.0.0.1.");
  return new URL(address);
}

export function buildPayload(body, mode) {
  const envelope = {source: "scam-shield-extension", version: 1};
  switch (body.kind) {
    case "email":
      return {...envelope, kind: "email", subject: body.subject, body: body.body, from_address: body.from_address};
    case "message":
      return {...envelope, kind: mode === "page" ? "page" : "message", text: body.text};
    case "link":
    case "upi_id":
    case "payment_request":
      return {...envelope, kind: body.kind, text: body.text};
  }
}

// Serialized by Chrome into the new tab's top frame, in the isolated world.
export function postToApp(url, payload, deadline, wait = true) {
  return new Promise(resolve => {
    const finish = sent => {
      observer.disconnect();
      clearTimeout(timer);
      resolve(sent);
    };
    const sendWhenReady = () => {
      if (Date.now() >= deadline || location.href !== url) return finish(false);
      if (!document.documentElement.hasAttribute("data-scam-shield-handoff")) {
        if (!wait) finish(false);
        return;
      }
      if (payload) window.postMessage(payload, location.origin);
      finish(true);
    };
    const observer = new MutationObserver(sendWhenReady);
    const timer = setTimeout(() => finish(false), Math.max(0, deadline - Date.now()));
    observer.observe(document.documentElement, {attributeFilter: ["data-scam-shield-handoff"]});
    sendWhenReady();
  });
}

function waitForLoad(tabs, tabId, url, signal) {
  return new Promise((resolve, reject) => {
    const finish = ok => {
      tabs.onUpdated.removeListener(updated);
      tabs.onRemoved.removeListener(removed);
      signal.removeEventListener("abort", abort);
      if (ok) resolve();
      else reject(new Error(APP_UNAVAILABLE));
    };
    const inspect = tab => {
      if (tab.status === "complete" && !tab.pendingUrl) finish(tab.url === url);
    };
    const updated = (id, change, tab) => {
      if (id === tabId && change.status === "complete") inspect(tab);
    };
    const removed = id => { if (id === tabId) finish(false); };
    const abort = () => finish(false);
    tabs.onUpdated.addListener(updated);
    tabs.onRemoved.addListener(removed);
    signal.addEventListener("abort", abort, {once: true});
    // The load can finish while tabs.create is resolving.
    tabs.get(tabId).then(inspect, abort);
  });
}

export function createHandoffs(tabs, executeScript, getAddress, waitForApp) {
  const {create: createTab} = tabs;
  const pending = new Map();
  function drop(token) {
    const entry = pending.get(token);
    if (!entry) return;
    entry.controller.abort();
    entry.payload = null;
    pending.delete(token);
  }
  function remember(payload) {
    if (!payload) return;
    const token = crypto.randomUUID();
    pending.set(token, {payload, controller: new AbortController(), opening: false});
    return token;
  }
  async function open(token, windowId) {
    const entry = pending.get(token);
    if (!entry || entry.opening) return {error: HANDOFF_EXPIRED};
    entry.opening = true;
    const deadline = Date.now() + HANDOFF_MS;
    const signal = entry.controller.signal;
    const loadTimer = setTimeout(() => entry.controller.abort(), LOAD_MS);
    const timer = setTimeout(() => entry.controller.abort(), HANDOFF_MS);
    const cancelled = new Promise((_, reject) => {
      signal.addEventListener("abort", () => reject(new Error(APP_UNAVAILABLE)), {once: true});
    });
    async function deliver() {
      const url = appAddress(await getAddress()).href;
      signal.throwIfAborted();
      const {id} = await createTab.call(tabs, {url, windowId});
      signal.throwIfAborted();
      await waitForLoad(tabs, id, url, signal);
      clearTimeout(loadTimer);
      signal.throwIfAborted();
      let target = {tabId: id};
      if (waitForApp) {
        // Wait for the app before sending the checked input into its document.
        const [ready] = await waitForApp({target, func: postToApp, args: [url, null, deadline]});
        signal.throwIfAborted();
        if (!ready?.result) throw new Error(APP_UNAVAILABLE);
        target = {...target, documentIds: [ready.documentId]};
      }
      if (!entry.payload || Date.now() >= deadline) throw new Error(APP_UNAVAILABLE);
      const [{result}] = await executeScript({target, func: postToApp, args: [url, entry.payload, deadline, false]});
      if (!result) throw new Error(APP_UNAVAILABLE);
    }
    try {
      await Promise.race([deliver(), cancelled]);
      return {};
    } catch {
      return {error: APP_UNAVAILABLE};
    } finally {
      clearTimeout(timer);
      clearTimeout(loadTimer);
      drop(token);
    }
  }
  return {remember, open, drop};
}
