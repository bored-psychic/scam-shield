import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

function serveNotFound(loadPage, hasDevPage = false) {
  return async (req, res, next) => {
    const pathname = req.url?.split("?")[0];
    const originalPath = (req.originalUrl ?? req.url)?.split("?")[0];
    const accept = req.headers.accept;
    if (
      (req.method !== "GET" && req.method !== "HEAD") ||
      (accept && !accept.includes("text/html") && !accept.includes("*/*")) ||
      pathname === "/api" || pathname?.startsWith("/api/") ||
      (pathname === "/index.html" && (originalPath === "/" || originalPath === "/index.html")) ||
      (hasDevPage && pathname === "/dev.html")
    ) return next();

    try {
      const page = await loadPage();
      res.statusCode = 404;
      res.setHeader("Content-Type", "text/html; charset=utf-8");
      res.end(req.method === "HEAD" ? undefined : page);
    } catch (error) {
      next(error);
    }
  };
}

export default function pages() {
  let siteUrl;
  return {
    name: "shield-pages",
    configResolved(config) {
      if (config.command !== "build") return;

      const value = process.env.SITE_URL;
      if (value === undefined) {
        config.logger.warn("SITE_URL is unset. Sharing URLs will remain relative.");
        return;
      }
      // Check the written form before the URL parser can normalise paths or whitespace.
      if (!/^https:\/\/[^/\\?#@"&\s\p{Cc}]+\/?$/u.test(value) || !URL.canParse(value)) {
        const error = new Error("SITE_URL must be an HTTPS origin (an optional trailing slash is allowed).");
        // Vite should report the configuration error in one line without a stack trace.
        error.stack = undefined;
        throw error;
      }
      siteUrl = value.replace(/\/$/, "");
    },
    async transformIndexHtml(html, context) {
      if (siteUrl && context?.bundle && context.path === "/index.html") {
        html = html.replace(
          /(<link rel="canonical" href="|<meta property="og:(?:url|image)" content="|<meta name="twitter:image" content=")(\/(?:sharing\.png)?)"/g,
          (_, attribute, path) => `${attribute}${siteUrl}${path}"`,
        );
      }
      if (!html.includes("__SHIELD_DARK_BG__")) return html;
      const css = await readFile(new URL("./src/styles.css", import.meta.url), "utf8");
      const [dark, light] = [...css.matchAll(/--bg:\s*(#[\da-f]{6});/gi)].map((match) => match[1]);
      if (!dark || !light) throw new Error("Missing dark or light background token");
      return html.replaceAll("__SHIELD_DARK_BG__", dark).replaceAll("__SHIELD_LIGHT_BG__", light);
    },
    generateBundle: {
      order: "post",
      async handler(_options, bundle) {
        // The static error page uses the checker's built stylesheet without a second entry point.
        const index = bundle["index.html"];
        const styles = typeof index?.source === "string"
          ? index.source.match(/<link rel="stylesheet"[^>]*>/g)
          : null;
        if (!styles) throw new Error("Missing built styles for the 404 page");
        const template = await readFile(new URL("./404.html", import.meta.url), "utf8");
        const source = template.replace('<link rel="stylesheet" href="/src/styles.css" />', styles.join("\n    "));
        this.emitFile({ type: "asset", fileName: "404.html", source });
      },
    },
    configureServer(server) {
      const loadPage = async () => server.transformIndexHtml(
        "/404.html",
        await readFile(resolve(server.config.root, "404.html"), "utf8"),
      );
      return () => server.middlewares.use(serveNotFound(loadPage, true));
    },
    configurePreviewServer(server) {
      const path = resolve(server.config.root, server.config.build.outDir, "404.html");
      return () => server.middlewares.use(serveNotFound(() => readFile(path, "utf8")));
    },
  };
}
