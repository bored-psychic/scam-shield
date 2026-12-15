// `npm run dev:mock`: the dev server with the mock API (vite.mock-api.mjs) instead of the /api proxy. A launcher, not "SHIELD_MOCK=1 vite",
// so it works the same in Windows cmd / PowerShell. Same host, port and options as `npm run dev` (they come from vite.config.ts).
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

process.env.SHIELD_MOCK = "1";
const { createServer } = await import("vite");
const server = await createServer({ root: join(dirname(fileURLToPath(import.meta.url)), "..") });
await server.listen();
server.printUrls();
for (const signal of ["SIGINT", "SIGTERM"]) process.on(signal, () => server.close().finally(() => process.exit(0)));
