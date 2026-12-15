import { renderToStaticMarkup } from "react-dom/server";
import { expect, test, vi } from "vitest";
import type { PreviewServer } from "vite";
import landing from "../../index.html?raw";
import notFound from "../../404.html?raw";
import pages from "../../vite.pages.mjs";
import App from "../App";
import { HERO } from "./tabs";

vi.mock("../components/Tip", () => ({ default: () => null }));

const messageHeadline = `${HERO.message.lead} ${HERO.message.accent}?`;

test("the initial HTML contains the real headline and description inside the React root", () => {
  const fallback = landing.match(/<div id="root">([\s\S]*?)<\/div>/)?.[1];
  expect(fallback).toContain("<main ");
  const heading = fallback?.match(/<h1>(.*?)<\/h1>/)?.[1].replace(/<\/?em>/g, "");
  expect(heading).toBe(messageHeadline);
  expect(fallback).toContain(`<p class="sub">${HERO.message.sub}</p>`);
});

test("the landing head contains same-origin sharing metadata and a token-based theme color", async () => {
  const html = await pages().transformIndexHtml(landing);
  const description = "Check suspicious messages, links, payments, and apps for signs of a scam.";
  const metadata = [
    ["name", "description", description],
    ["property", "og:type", "website"],
    ["property", "og:title", "Scam Shield"],
    ["property", "og:description", description],
    ["property", "og:url", "/"],
    ["property", "og:image", "/sharing.png"],
    ["property", "og:image:alt", "Scam Shield"],
    ["name", "twitter:card", "summary_large_image"],
    ["name", "twitter:title", "Scam Shield"],
    ["name", "twitter:description", description],
    ["name", "twitter:image", "/sharing.png"],
    ["name", "twitter:image:alt", "Scam Shield"],
  ];
  for (const [attribute, name, content] of metadata) {
    expect(html).toContain(`<meta ${attribute}="${name}" content="${content}"`);
  }
  expect(html).toMatch(/name="theme-color" content="#[\da-f]{6}"/i);
  expect(html).toContain('rel="icon" href="/favicon.svg"');
  expect(html).toContain('rel="canonical" href="/"');
});

test("unknown paths render the 404 and link back to the checker", () => {
  const html = renderToStaticMarkup(<App pathname="/missing/nested" />);
  for (const page of [html, notFound]) {
    expect(page).toContain("<h1>Page not found</h1>");
    expect(page).toContain('<a href="/">Return to the checker</a>');
  }
  expect(html).not.toContain('role="tablist"');
});

test.each(["/", "/index.html"])("the checker renders normally at %s", (pathname) => {
  const html = renderToStaticMarkup(<App pathname={pathname} />);
  expect(html).toContain('data-tab="message"');
  expect(html).toContain('role="tablist"');
  expect(html).not.toContain("Page not found");
  expect(html.match(/<h1\b/g)).toHaveLength(1);
});

test("the preview middleware answers unknown document requests with HTTP 404", async () => {
  const use = vi.fn();
  const preview = { config: { root: ".", build: { outDir: "." } }, middlewares: { use } };
  pages().configurePreviewServer(preview as unknown as PreviewServer)();
  const [[handler]] = use.mock.calls;
  const next = vi.fn();
  const response = { statusCode: 200, setHeader: vi.fn(), end: vi.fn() };
  const headers = { accept: "text/html" };
  await handler({ url: "/missing/nested", method: "GET", headers }, response, next);
  expect(next).not.toHaveBeenCalled();
  expect(response.statusCode).toBe(404);
  expect(response.end).toHaveBeenCalledWith(expect.stringContaining("<h1>Page not found</h1>"));
  await handler({ url: "/index.html", originalUrl: "/?check=1", method: "GET", headers }, response, next);
  expect(next).toHaveBeenCalledExactlyOnceWith();
});
