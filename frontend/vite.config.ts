import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import packedSamples from "./vite.packed-samples.mjs";
import pages from "./vite.pages.mjs";

declare const process: { env: { SHIELD_PROXY_KEY?: string; SHIELD_MOCK?: string } };

// `npm run dev:mock` (scripts/dev-mock.mjs sets SHIELD_MOCK=1) swaps the /api proxy for the mock API in vite.mock-api.mjs (README, "Working without the backend").
// The plugin is imported only then and applies to the dev server only, so `npm run dev` and `npm run build` never load it and dist/ has none of it.
const mock = process.env.SHIELD_MOCK === "1";
const mockPlugins = mock ? [(await import("./vite.mock-api.mjs")).default()] : [];

// Dev server on loopback only. The app calls the relative path /api/...; Vite forwards it to the FastAPI app
// (uvicorn shield.api.main:app --host 127.0.0.1 --port 8000), so the browser only ever talks to 127.0.0.1:5173.
// strictPort: if 5173 is taken, fail instead of moving to another port (the API's CORS list names 5173).
export default defineConfig({
  appType: "mpa",
  plugins: [react(), tailwindcss(), packedSamples(), pages(), ...mockPlugins],
  // Keep font files as files: inlined into the CSS, the small Geist Mono subsets (cyrillic-ext, symbols, vietnamese) tripled the size of
  // the render-blocking stylesheet, and as files the browser fetches a subset only when the page shows one of its characters.
  build: { assetsInlineLimit: (file) => (/\.woff2?$/.test(file) ? false : undefined) },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: mock ? undefined : {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        bypass(req) {
          // This runs before the proxy copies the headers, including on requests with Expect.
          for (const name of Object.keys(req.headers)) {
            if (name === "forwarded" || name === "x-real-ip" || name.startsWith("x-forwarded-") ||
                name === "x-shield-client" || name === "x-shield-proxy-key") delete req.headers[name];
          }
          const key = process.env.SHIELD_PROXY_KEY;
          const peer = req.socket.remoteAddress;
          if (key && peer) {
            req.headers["x-shield-client"] = peer;
            req.headers["x-shield-proxy-key"] = key;
          }
        },
      },
    },
  },
});
