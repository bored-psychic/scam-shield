import "./chat.mjs";
import "./handoff.mjs";
import "./result-context.mjs";
import test from "node:test";
import assert from "node:assert/strict";
import {readdirSync, readFileSync} from "node:fs";
import {fixture, read} from "./fixtures.mjs";
import {link, validPort, message} from "../src/request.mjs";

test("visible prose preserves inline words, discards controls and hidden content", () => {
  const html = '<p>Two   pocket <b>sq</b>uares.</p><div style="display:none">secret</div><style>secret</style><script>secret</script><p hidden>secret</p><textarea>secret</textarea><input value="secret">';
  assert.equal(read(html).text, "Two pocket squares.");
});
test("over budget retains policy paragraphs and footer before top text", () => {
  const result = read("<p>Top " + "x".repeat(21000) + "</p><p>Return policy.</p><footer>Studio.</footer>");
  assert.equal(result.text.length, 20000);
  assert.ok(result.text.startsWith("Return policy. Studio. Top "));
  assert.equal(message("x".repeat(22000)).text.length, 20000);
});
test("refuses password and card fields that are shown, ignores fields that are not rendered (D47)", () => {
  for (const field of ['type="password"', 'autocomplete="cc-number"']) {
    for (const wrap of ['<div>%</div>', '<form><p>%</p></form>', '<div style="visibility:visible">%</div>'])
      assert.match(read(wrap.replace("%", '<input ' + field + '>')).error, /password or payment card/, field + " in " + wrap);
    // Not rendered: the page is read as usual.
    for (const wrap of ['<div hidden>%</div>', '<div style="display:none"><p>%</p></div>', '<div style="content-visibility:hidden">%</div>'])
      assert.equal(read("<p>Visible text.</p>" + wrap.replace("%", '<input ' + field + '>')).error, undefined, field + " in " + wrap);
    assert.equal(read('<p>Visible text.</p><input ' + field + ' hidden>').error, undefined, field + " hidden itself");
    assert.equal(read('<p>Visible text.</p><input ' + field + ' style="visibility:hidden">').error, undefined, field + " visibility hidden");
    // Less certain than not rendered: still refuses.
    for (const wrap of ['<div aria-hidden="true">%</div>', '<div style="opacity:0">%</div>', '<div inert>%</div>'])
      assert.match(read(wrap.replace("%", '<input ' + field + '>')).error, /password or payment card/, field + " in " + wrap);
  }
});
test("reads one expanded Gmail message and refuses ambiguous structures", () => {
  const html = fixture("mail");
  assert.deepEqual(read(html, "email"), {subject: "Moonbeam locker renewal", from_address: "renewal@moonbeam.invalid",
    body: "Your locker expires this evening. Reply with your OTP to prevent closure.", hostname: "mail.google.com"});
  assert.match(read(html + html, "email").error, /select its text/);
});
test("unwraps recognised destinations without rewriting their contents", () => {
  const target = "https://inkstand.invalid/p?a=%2F&b=2#receipt";
  for (const prefix of ["www.google.com/url?q=", "l.facebook.com/l.php?u=", "l.instagram.com/?u=",
    "eu.safelinks.protection.outlook.com/?url=", "safelinks.protection.outlook.com/?url="])
    assert.deepEqual(link("https://" + prefix + encodeURIComponent(target)), {kind: "link", text: target});
  for (const raw of ["", "%%", "https://google.com/url?q=%xx", "https://google.com.invalid/url?q=https://x.invalid"])
    assert.equal(link(raw).text, raw);
});
test("two scoped loopback transports, constrained port, no navigation or remote resources", () => {
  const root = new URL("../", import.meta.url);
  const files = readdirSync(root, {recursive: true}).filter(s => !s.startsWith("test/") && /\.(m?js|css|html)$/.test(s));
  const calls = [];
  for (const file of files) {
    const code = readFileSync(new URL(file, root), "utf8");
    for (const hit of code.matchAll(/\b(fetch|XMLHttpRequest|sendBeacon|WebSocket|EventSource|WebTransport)\s*\(/g))
      calls.push([file, hit[1]]);
    assert.doesNotMatch(code, /<(?:iframe|img|object|a)\s|(?:src|href)=["'](?:https?:|\/\/)|tabs\.(?:create|update)\(|window\.open\(/i);
  }
  assert.deepEqual(calls.sort(), [["src/chat/answer.js", "fetch"], ["src/request.mjs", "fetch"]]);
  const helper = readFileSync(new URL("src/chat/answer.js", root), "utf8");
  assert.ok(helper.includes('fetch' + '(`http://127.0.0.1:${validPort(port)}/chat`'));
  assert.match(helper, /redirect: "error"/);
  const code = readFileSync(new URL("src/request.mjs", root), "utf8");
  assert.ok(code.includes('fetch' + '(`http://127.0.0.1:${validPort(port)}/api/check`'));
  assert.match(code, /redirect: "error"/);
  for (const port of [0, 65536, "8000@host.invalid", "1/path"]) assert.throws(() => validPort(port));
});

test("policy has a separate 6000-character cap and preserves short page text order", () => {
  const policy = "Return " + "a".repeat(6200);
  const result = read("<h1>Title</h1><footer>Studio</footer><p>" + policy + "</p><div hidden>Contact</div>");
  assert.equal(result.policy, ("Studio " + policy).slice(0, 6000));
  assert.equal(result.text, "Title Studio " + policy);
});

test("D44 signals exclude qualified refusals, hidden contacts and collapsed identity", () => {
  const html = '<button>Add to cart</button><p>COD is not available for some pincodes. COD available elsewhere.</p>' +
    '<details><summary>Details</summary>Grievance Officer</details><a hidden href="https://wa.me/desk">Chat</a>';
  const result = read(html);
  assert.equal(result.isShop, true);
  assert.deepEqual(result.signs, {prepaidOnly: false, whatsapp: false, sellerIdentity: false, shopify: false});
  assert.deepEqual(read(fixture("workshop")).signs, {...result.signs, sellerIdentity: true});
  assert.equal(read("<p>Tonight’s episode</p>").isShop, false);
  assert.equal(read("<button>Add to cart</button>").isShop, true);
  assert.equal(read("<button><span hidden>Add to cart</span></button>").isShop, false);
});

test("each COD refusal and each limited exception is recognized independently", () => {
  for (const text of ["COD is not available", "No COD", "COD not available", "Cash on delivery is not available",
    "We do not offer COD", "We do not offer cash on delivery", "Prepaid only", "Only prepaid orders",
    "COD is not feasible"])
    assert.equal(read("<p>" + text + "</p>").signs.prepaidOnly, true, text);
  for (const text of ["in some areas", "for certain pincodes", "for select pincodes", "for your pincode", "on sale items"])
    assert.equal(read("<p>COD is not available " + text + "</p>").signs.prepaidOnly, false, text);
});

test("visible contact methods and individual identity markers are detected locally", () => {
  for (const contact of ["https://wa.me/desk", "https://api.whatsapp.com/send", "https://chat.whatsapp.com/group", "whatsapp:send"])
    assert.equal(read('<p><a href="' + contact + '">Desk</a></p>').signs.whatsapp, true);
  for (const contact of ["Contact our team on WhatsApp", "WhatsApp our support desk"])
    assert.equal(read("<p>" + contact + "</p>").signs.whatsapp, true);
  for (const marker of ["Loom Pvt. Ltd", "Loom Private Limited", "Loom LLP", "Loom Limited", "Proprietor",
    "Registered office", "Grievance Officer", "Grievance Redressal", "12ABCDE1234F1Z9"])
    assert.equal(read("<div>" + marker + "</div>").signs.sellerIdentity, true, marker);
});

test("a bare mention of grievances is not seller identity (D47)", () => {
  for (const text of ["Grievance", "Grievances policy", "Redressal"])
    assert.equal(read("<footer>" + text + "</footer>").signs.sellerIdentity, false, text);
});

test("repository, docs and video fixtures have no shop markers", () => {
  for (const name of ["repository-readme", "api-docs", "video-feature"])
    assert.equal(read(fixture(name)).isShop, false, name);
  assert.equal(read(fixture("video-feature")).signs.whatsapp, false);
  assert.equal(read("<p>WhatsApp us</p>").signs.whatsapp, true);
});

test("purchase controls and priced cart prompts identify shops", () => {
  for (const html of ["<button>Add to bag</button>", "<a>Buy now</a>", "₹399 Add to cart",
    "Rs. 25 Add to bag", "INR 74 add to cart"])
    assert.equal(read(html).isShop, true, html);
  for (const html of ["<a>How to add to cart</a>", "Add to bag", "INR 74 Buy now",
    "<span hidden>₹399</span>Add to cart", "<details><summary>Example</summary><a>Buy now</a></details>"])
    assert.equal(read(html).isShop, false, html);
});

test("waived delivery fees do not indicate prepaid-only orders", () => {
  const shop = read(fixture("delivery-fees"));
  assert.equal(shop.isShop, true);
  assert.equal(shop.signs.prepaidOnly, false);
  for (const phrase of ["No COD fee", "No cash on delivery fees"])
    assert.equal(read("<p>" + phrase + "</p>").signs.prepaidOnly, false);
});

test("a page with no footer and no policy paragraph has unknown seller identity (D52)", () => {
  // FirstCry-like product page: price and cart button, no footer, no legal text.
  const shop = read("<h1>Moss Cradle rash cream</h1><div>₹249</div><button>Add to cart</button><div>Easy returns</div>");
  assert.equal(shop.isShop, true);
  assert.equal(shop.signs.sellerIdentity, null);
  assert.equal(read("<p>Hand poured in small batches.</p>").signs.sellerIdentity, null);
  // A place where the seller would be named, but is not: still missing.
  for (const html of ["<footer>About us</footer>", '<div role="contentinfo">About us</div>', "<p>Return within a week.</p>"])
    assert.equal(read("<button>Add to cart</button>" + html).signs.sellerIdentity, false, html);
});

test("a copyright line naming an owner is seller identity (D52)", () => {
  for (const line of ["© 2026 SUGAR Cosmetics", "Copyright 2026 Mosslight", "Copyright © 2024-2026 Rowan Fold",
    "(c) 2026, Mosslight", "© 2026 | boAt", "© Mosslight Studio 2026", "© 2026 All Rights Reserved by Mosslight",
    "© 2026 <a>Mosslight</a>"])
    assert.equal(read("<footer>About us<div>" + line + "</div></footer>").signs.sellerIdentity, true, line);
  for (const line of ["© 2026", "Copyright 2026", "© 2026.", "© 2026 All rights reserved.", "© All Rights Reserved 2026",
    "© 2026 | Privacy Policy", "© 2026, Powered by Shopify", "Copyright Act, 2019 applies", "© 2026</div><div>Mosslight"])
    assert.equal(read("<footer><div>" + line + "</div></footer>").signs.sellerIdentity, false, line);
});

test("a copyright line beside a Powered by Shopify credit is not seller identity (D52)", () => {
  const identity = html => read("<button>Add to cart</button>" + html).signs.sellerIdentity;
  // Default theme: both lines are printed automatically, in one block or in two.
  for (const footer of ["© 2026, Example Store Powered by Shopify",
    "<div>© 2026, <a>Example Store</a></div><div><a>Powered by Shopify</a></div>",
    "<div>POWERED BY SHOPIFY</div><div>© Example Store 2026</div>"])
    assert.equal(identity("<footer>" + footer + "</footer>"), false, footer);
  assert.equal(identity("<div>© 2026 Example Store</div><footer>Powered by Shopify</footer>"), false);
  assert.equal(identity("<footer>© 2026 SUGAR Cosmetics</footer>"), true);
  // The credit cancels only the copyright line, not the other identity wording.
  assert.equal(identity("<footer><div>Example Store Pvt. Ltd</div><div>Powered by Shopify</div></footer>"), true);
});

test("a rendered purchase control inside a hidden-style container marks a shop, without reading its text (D52)", () => {
  for (const wrap of ['aria-hidden="true"', "inert", 'contenteditable="true"']) {
    // Wakefit-like: visible buttons inside the wrapper.
    for (const control of ["<button>Add To Cart</button>", "<a>Buy now</a>"]) {
      const result = read("<h1>Fern mattress</h1><div " + wrap + '><div><p>Refund draft ₹9,999</p><a href="https://wa.me/desk">Chat</a>' +
        control + "</div></div>");
      assert.equal(result.isShop, true, wrap + " " + control);
      assert.equal(result.text, "Fern mattress", wrap);
      assert.equal(result.policy, "", wrap);
      assert.equal(result.signs.whatsapp, false, wrap);
    }
  }
});

test("a page wrapped away behind a pop-up has unknown seller identity (D52)", () => {
  const page = '<div>₹9,999</div><button>Add To Cart</button>' +
    "<footer>Registered Office: 4 Fern Lane. Fern Rest Innovations Pvt. Ltd.</footer>";
  const popup = '<div role="dialog"><p>Enter your address to see delivery dates.</p></div>';
  for (const wrap of ['aria-hidden="true"', "inert", 'contenteditable="true"'])
    for (const extra of ["", popup]) {
      const result = read("<div " + wrap + ">" + page + "</div>" + extra);
      assert.equal(result.isShop, true, wrap);
      assert.equal(result.signs.sellerIdentity, null, wrap + extra);
      assert.ok(!result.text.includes("Registered Office"), wrap);
    }
  // A readable footer without identity is still missing identity, though the button is wrapped.
  const wrapped = "<div inert><button>Add To Cart</button></div>";
  assert.equal(read(wrapped + "<footer>About us</footer>").signs.sellerIdentity, false);
  // With a purchase control outside the wrapper, the usual rule applies.
  for (const seen of ["<footer>About us</footer>", "<p>Return within a week.</p>"])
    assert.equal(read("<button>Add to cart</button>" + wrapped + seen).signs.sellerIdentity, false, seen);
});

test("a purchase control that is not rendered does not make a page a shop (D52)", () => {
  const button = "<button>Add to cart</button>";
  for (const html of ['<button style="display:none">Add to cart</button>', '<button style="visibility:hidden">Add to cart</button>',
    "<button hidden>Add to cart</button>", '<div style="display:none">' + button + "</div>", "<div hidden>" + button + "</div>",
    '<div style="content-visibility:hidden">' + button + "</div>", "<details><summary>More</summary>" + button + "</details>",
    "<noscript>" + button + "</noscript>", "<button><span hidden>Add to cart</span></button>"]) {
    assert.equal(read(html).isShop, false, html);
    assert.equal(read('<div aria-hidden="true">' + html + "</div>").isShop, false, "wrapped " + html);
  }
});
