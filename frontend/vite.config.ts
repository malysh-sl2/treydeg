import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react";

// Dev server proxies /api to the local Python backend (loopback only).
// The renderer never talks to Binance directly (spec section 08/09).

// DEVELOPMENT-only CSP (audit AUD3-006): Vite injects an inline
// react-refresh preamble (head-prepend) and opens an HMR WebSocket to
// ws://127.0.0.1:5173 — the strict production CSP in index.html would block
// both. This replaces the meta content EXPLICITLY in dev instead of relying
// on the preamble happening to be injected before the <meta> tag. Production
// builds keep the strict source CSP: no inline scripts remain there
// (modulepreload polyfill disabled) and assets load relatively (base './').
const DEV_CSP = [
  "default-src 'self'",
  "script-src 'self' 'unsafe-inline'",
  "style-src 'self' 'unsafe-inline'",
  "img-src 'self' data:",
  "connect-src 'self' http://127.0.0.1:8420 ws://127.0.0.1:8420 ws://127.0.0.1:5173",
  "object-src 'none'",
  "base-uri 'self'",
  "form-action 'none'",
].join("; ");

function devCspPlugin(): Plugin {
  return {
    name: "cai-dev-csp",
    transformIndexHtml: {
      order: "pre",
      handler(html, ctx) {
        if (!ctx.server) return html; // build: keep the strict source CSP
        return html.replace(
          /(http-equiv="Content-Security-Policy"\s+content=")[^"]*(")/,
          `$1${DEV_CSP}$2`,
        );
      },
    },
  };
}

export default defineConfig({
  // Relative asset URLs so the packaged Electron `loadFile` path works —
  // absolute /assets/ would white-screen outside a web server (AUD3-005).
  base: "./",
  plugins: [react(), devCspPlugin()],
  build: {
    // No inline modulepreload polyfill in built HTML => the strict CSP in
    // index.html governs every script with no accidental bypass (AUD3-006).
    modulePreload: { polyfill: false },
  },
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    // Dev-only: accept the sandbox preview host (and any other Host
    // header) — production never runs this server, and the strict CSP in
    // index.html still governs the built app.
    allowedHosts: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8420",
        changeOrigin: false,
      },
    },
  },
  test: {
    globals: true,
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
  },
} as never);
