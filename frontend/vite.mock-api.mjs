import { readFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// Development-only mock of the local checker API ("npm run dev:mock"). Loaded by vite.config.ts only when `vite` serves with SHIELD_MOCK=1,
// so it is never part of `npm run dev` or `npm run build`, and dist/ holds none of it.
//
// It answers /api/* from the recorded outputs in src/lib/__fixtures__/ (read from disk, only that folder). It makes no network request, opens no
// link and never invents a result: an input with no recorded answer gets an error the UI already shows.
//
// Matching, as in e2e/phoneshots.mjs: the submitted text (trimmed) equals a fixture's `text`. The ?mock=<label>[,<label>...] query on the
// PAGE address forces a fixture instead (the browser sends the page address as Referer with every /api call).

const FIXTURES = join(dirname(fileURLToPath(import.meta.url)), "src", "lib", "__fixtures__");
const NO_ANSWER = "Mock mode: no recorded answer for this input. Add ?mock=<label> to the page address to pick a recorded result (labels are listed in the terminal).";
const NO_IMAGE = "Mock mode: no recorded answer for images. Type or paste the input instead.";
const MAX_JSON_BYTES = 1024 * 1024;

const TEXT_KINDS = new Set(["message", "auto", "link", "email"]);
const PAYMENT_KINDS = new Set(["upi_id", "payment_request", "qr", "payment_proof"]);
const APP_KINDS = new Set(["app", "apk"]);

const read = (name) => JSON.parse(readFileSync(join(FIXTURES, name), "utf8"));
const norm = (s) => (typeof s === "string" ? s.replace(/\r\n/g, "\n").trim() : "");

function send(res, status, json) {
  res.statusCode = status;
  res.setHeader("Content-Type", "application/json");
  res.setHeader("X-Shield-Mock", "1");
  res.end(JSON.stringify(json));
}

// The body is read only to find the kind and the text; the multipart APK upload is drained and ignored.
function readBody(req, limit) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on("data", (c) => { size += c.length; if (size <= limit) chunks.push(c); });
    req.on("end", () => resolve(size <= limit ? Buffer.concat(chunks).toString("utf8") : null));
    req.on("error", reject);
  });
}

export default function mockApi() {
  let families;
  const forced = (req) => {
    try {
      const raw = new URL(req.headers.referer ?? "").searchParams.get("mock");
      return raw ? raw.split(",").map((s) => s.trim()).filter(Boolean) : [];
    } catch { return []; }
  };
  const force = (req, list) => {
    const labels = forced(req);
    return list.find((f) => labels.includes(f.label));
  };

  function checkJson(body, req) {
    const { kind } = body;
    if (TEXT_KINDS.has(kind)) {
      const text = kind === "email" ? norm(`${body.subject ?? ""}\n\n${body.body ?? ""}`) : norm(body.text);
      const hit = force(req, families.text) ?? families.text.find((f) => norm(f.text) === text && text !== "");
      return hit?.report;
    }
    if (PAYMENT_KINDS.has(kind)) {
      const text = norm(body.text);
      let hit = force(req, families.payment);
      if (!hit) {
        const same = families.payment.filter((f) => f.report.input === kind && norm(f.text) === text);
        // "started" and "not-started" share one text; the Yes / No answer picks between them.
        hit = same.find((f) => (body.started === true && f.label === "started") || (body.started === false && f.label === "not-started")) ?? same[0];
      }
      return hit?.report;
    }
    if (APP_KINDS.has(kind)) {
      // A forced fixture must be of the same kind (the App tab refuses a report whose `input` is not the kind it asked for).
      const ofKind = families.app.filter(({ request: r }) => r.kind === kind);
      const hit = force(req, ofKind) ?? ofKind.find(({ request: r }) => ["text", "delivery_source", "context", "file_name"].every((k) => r[k] === undefined || r[k] === body[k]));
      return hit?.report;
    }
    return undefined;
  }

  return {
    name: "shield-mock-api",
    apply: "serve",
    configureServer(server) {
      families = { text: read("reports.json"), payment: read("payments.json"), app: read("apps.json"), apk: read("apk.json") };
      server.httpServer?.once("listening", () => {
        const log = (s) => server.config.logger.info(s);
        log("\n  Mock API: /api/* is answered from src/lib/__fixtures__/ (no backend, no models, no data files).");
        log("  Add ?mock=<label>[,<label>...] to the page address to force a recorded result, e.g. /?mock=demo-d01,not-started,apk-likely");
        for (const [name, list] of Object.entries(families)) log(`  ${name} labels: ${list.map((f) => f.label).join(", ")}`);
        log("");
      });

      server.middlewares.use(async (req, res, next) => {
        const url = new URL(req.originalUrl ?? req.url ?? "", "http://mock.invalid");
        if (url.pathname !== "/api" && !url.pathname.startsWith("/api/")) return next();
        try {
          const multipart = String(req.headers["content-type"] ?? "").startsWith("multipart/");
          if (req.method !== "POST") { await readBody(req, 0); return send(res, 404, { detail: "Mock mode: this endpoint has no recorded answer." }); }

          if (url.pathname === "/api/check" && url.searchParams.get("kind") === "apk" && multipart) {
            await readBody(req, 0);
            const hit = force(req, families.apk);
            return hit ? send(res, 200, hit.report) : send(res, 422, { detail: NO_ANSWER });
          }
          if (url.pathname === "/api/ocr" || url.pathname === "/api/qr") {
            await readBody(req, 0);
            return send(res, 422, { detail: NO_IMAGE });   // the fixtures hold images but no recorded reading of them
          }
          if (url.pathname === "/api/check" || url.pathname === "/api/analyse") {
            const raw = await readBody(req, MAX_JSON_BYTES);
            let body;
            try { body = JSON.parse(raw ?? ""); } catch { return send(res, 422, { detail: NO_ANSWER }); }
            if (body === null || typeof body !== "object") return send(res, 422, { detail: NO_ANSWER });
            const report = checkJson(url.pathname === "/api/analyse" ? { kind: "message", ...body } : body, req);
            if (report) return send(res, 200, report);
            server.config.logger.info(`  mock: no recorded answer for a ${String(body.kind ?? "message")} check (add ?mock=<label>)`);
            return send(res, 422, { detail: NO_ANSWER });
          }
          await readBody(req, 0);
          return send(res, 404, { detail: "Mock mode: this endpoint has no recorded answer." });
        } catch {
          send(res, 500, { detail: "Mock mode: the mock could not answer." });
        }
      });
    },
  };
}
