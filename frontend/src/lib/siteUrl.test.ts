import { afterEach, expect, test, vi } from "vitest";
import landing from "../../index.html?raw";
import pages from "../../vite.pages.mjs";

const origin = "https://example.test";
const buildContext = { path: "/index.html", bundle: {} };
const relativeAttributes = [
  'rel="canonical" href="/"',
  'property="og:url" content="/"',
  'property="og:image" content="/sharing.png"',
  'name="twitter:image" content="/sharing.png"',
];

afterEach(() => vi.unstubAllEnvs());

test("an unset SITE_URL keeps relative sharing URLs and warns once", async () => {
  vi.stubEnv("SITE_URL", undefined);
  const plugin = pages();
  const warn = vi.fn();
  plugin.configResolved({ command: "build", logger: { warn } });
  const html = await plugin.transformIndexHtml(landing, buildContext);

  for (const attribute of relativeAttributes) expect(html).toContain(attribute);
  expect(html).toBe(await pages().transformIndexHtml(landing));
  expect(warn).toHaveBeenCalledExactlyOnceWith("SITE_URL is unset. Sharing URLs will remain relative.");
});

test.each([origin, `${origin}/`])("SITE_URL %s adds the origin to the four sharing URLs", async (value) => {
  vi.stubEnv("SITE_URL", value);
  const plugin = pages();
  const warn = vi.fn();
  plugin.configResolved({ command: "build", logger: { warn } });
  const html = await plugin.transformIndexHtml(landing, buildContext);

  const relativeHtml = await pages().transformIndexHtml(landing);
  const expected = relativeAttributes.reduce(
    (result, attribute) => result.replace(attribute, attribute.replace('="/', `="${origin}/`)),
    relativeHtml,
  );
  expect(html).toBe(expected);
  expect(warn).not.toHaveBeenCalled();
});

test.each([
  "",
  "http://example.test",
  `${origin}/nested`,
  `${origin}/.`,
  `${origin}//`,
  `${origin}?key=value`,
  `${origin}?`,
  `${origin}#section`,
  `${origin}#`,
  "https://",
  "https://user@example.test",
  "https://example.test:99999",
  "https://example.test\\",
  `${origin}\n`,
])("a build rejects invalid SITE_URL %j", (value) => {
  vi.stubEnv("SITE_URL", value);
  const warn = vi.fn();
  expect(() => pages().configResolved({ command: "build", logger: { warn } }))
    .toThrow("SITE_URL must be an HTTPS origin (an optional trailing slash is allowed).");
  expect(warn).not.toHaveBeenCalled();
});

test("serving does not validate or rewrite SITE_URL", async () => {
  vi.stubEnv("SITE_URL", "http://example.test");
  const plugin = pages();
  const warn = vi.fn();
  plugin.configResolved({ command: "serve", logger: { warn } });
  expect(await plugin.transformIndexHtml(landing, { path: "/index.html" }))
    .toBe(await pages().transformIndexHtml(landing));
  expect(warn).not.toHaveBeenCalled();
});
