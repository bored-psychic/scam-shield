export const message = text => ({kind: "message", text: text.slice(0, 20000)});
export const email = ({subject, body, from_address}) => ({kind: "email", subject, body, from_address});
export function payment(value) {
  const text = value.trim();
  return {kind: /^\S+$/.test(text) ? "upi_id" : "payment_request", text};
}
export function link(text) {
  let destination = text;
  for (let depth = 0; depth < 8; depth++) {
    try {
      const url = new URL(destination);
      if (!/^https?:$/.test(url.protocol)) break;
      const host = url.hostname;
      let key;
      if (["google.com", "www.google.com"].includes(host) && url.pathname === "/url") key = "q";
      if (host === "l.facebook.com" && url.pathname === "/l.php") key = "u";
      if (host === "l.instagram.com" && url.pathname === "/") key = "u";
      if (/(^|\.)safelinks\.protection\.outlook\.com$/.test(host)) key = "url";
      const next = key && url.searchParams.get(key);
      if (!next || !/^https?:\/\//i.test(next) || !new URL(next).hostname) break;
      destination = next;
    } catch { break; }
  }
  return {kind: "link", text: destination};
}
export function validPort(value) {
  if (!/^\d{1,5}$/.test(String(value)) || +value < 1 || +value > 65535)
    throw new Error("Enter a port between 1 and 65535.");
  return Number(value);
}
export async function check(body, port = 8000) {
  const response = await fetch(`http://127.0.0.1:${validPort(port)}/api/check`, {
    method: "POST", body: JSON.stringify(body), headers: {"Content-Type": "application/json"},
    redirect: "error", credentials: "omit", cache: "no-store", referrerPolicy: "no-referrer",
    signal: AbortSignal.timeout(30000)
  });
  if (!response.ok) throw new Error(`The local API declined this check (HTTP ${response.status}).`);
  return response.json();
}
