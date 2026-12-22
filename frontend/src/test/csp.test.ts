import { describe, expect, it } from "vitest";
// ?raw keeps this test inside the browser-type sandbox (no node:fs/process).
import html from "../../index.html?raw";
import viteConfig from "../../vite.config.ts?raw";

/**
 * Static guards for packaging + CSP (audits AUD3-005 / AUD3-006).
 * The actual browser render is still USER-verified on a real machine —
 * these tests pin the configuration that makes it possible.
 */

describe("icons (favicon 404 fix, user report 2026-12-22)", () => {
  it("index.html declares an icon so browsers stop auto-requesting /favicon.ico", () => {
    expect(html).toContain('rel="icon"');
    expect(html).toContain("favicon.svg");
    expect(html).toContain("favicon.ico");
  });
});

describe("production CSP (AUD3-006)", () => {
  it("index.html ships a strict CSP without script unsafe-inline", () => {
    expect(html).toContain('http-equiv="Content-Security-Policy"');
    const content = html.match(/content="([^"]*script-src[^"]*)"/)?.[1] ?? "";
    expect(content).not.toBe("");
    expect(content).toContain("script-src 'self'");
    expect(content).not.toContain("script-src 'self' 'unsafe-inline'");
    // Preload fetches the local backend explicitly (file:// origin has no 'self').
    expect(content).toContain("http://127.0.0.1:8420");
  });

  it("CSP meta precedes the first script tag", () => {
    const cspAt = html.indexOf("Content-Security-Policy");
    const scriptAt = html.indexOf("<script");
    expect(cspAt).toBeGreaterThan(-1);
    expect(scriptAt).toBeGreaterThan(cspAt);
  });

  it("dev CSP plugin allows the Vite HMR websocket explicitly", () => {
    expect(viteConfig).toContain("ws://127.0.0.1:5173");
    expect(viteConfig).toContain("cai-dev-csp");
  });
});

describe("packaged build paths (AUD3-005)", () => {
  it("vite uses a relative base so file:// assets resolve", () => {
    expect(viteConfig).toContain('base: "./"');
  });

  it("no inline modulepreload polyfill would bypass the strict CSP", () => {
    expect(viteConfig).toContain("polyfill: false");
  });
});
