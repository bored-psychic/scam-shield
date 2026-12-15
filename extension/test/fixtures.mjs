import {readFileSync} from "node:fs";
import {fileURLToPath} from "node:url";
import {execFileSync} from "node:child_process";
import {extract, selectors} from "../src/extract.mjs";
import {message, email, link} from "../src/request.mjs";
const path = rel => fileURLToPath(new URL(rel, import.meta.url));
export const fixture = name => readFileSync(path("./fixtures/" + name + ".html"), "utf8");

export function snapshot(html, hostname) {
  const data = execFileSync(path("../../.venv/bin/python"), [path("./dom.py")], {
    input: JSON.stringify([html, Object.values(selectors)]), encoding: "utf8"
  });
  function build(raw, parentElement) {
    if (typeof raw === "string") return {nodeType: 3, nodeValue: raw};
    const node = {
      nodeType: 1, tagName: raw.tag.toUpperCase(), parentElement,
      matches: selector => raw.matches.includes(selector),
      getAttribute: key => raw.attrs[key],
      closest(selector) { return this.matches(selector) ? this : parentElement?.closest(selector); },
      querySelectorAll(selector) {
        return this.childNodes.filter(c => c.nodeType === 1).flatMap(c =>
          [...(c.matches(selector) ? [c] : []), ...c.querySelectorAll(selector)]);
      }
    };
    node.childNodes = raw.children.map(child => build(child, node));
    return node;
  }
  const body = build(JSON.parse(data));
  return {body, location: {hostname}, querySelectorAll: s => body.querySelectorAll(s),
    querySelector: s => body.querySelectorAll(s)[0]};
}
export function read(html, mode = "page") {
  const doc = snapshot(html, mode === "page" ? "shop.invalid" : "mail.google.com");
  function style(el) {
    const display = ["SPAN", "B", "A"].includes(el.tagName) ? "inline" : "block";
    const pairs = (el.getAttribute("style") || "").split(";").filter(Boolean)
      .map(rule => rule.split(":").map(s => s.trim()));
    return {display, ...Object.fromEntries(pairs)};
  }
  return extract(mode, selectors, doc, style);
}
export function requests() {
  const href = fixture("links").match(/href="([^"]+)"/)[1];
  return {workshop: message(read(fixture("workshop")).policy), advance: message(read(fixture("advance")).policy),
    mail: email(read(fixture("mail"), "email")), links: link(href)};
}
