/**
 * Secure preload bridge (spec section 09).
 *
 * The session token never becomes a page-level global: renderer code calls
 * `window.caiApi.request(...)`, and the token is injected here, inside the
 * isolated preload world, on every request.
 *
 * Audit AUD-SEC-001: `getBackendInfo` used to be part of the exposed bridge
 * and returned the session token to page JS. The renderer-visible surface is
 * now ONLY `request`; backend metadata and the token never leave this file.
 *
 * NOTE: a sandboxed preload cannot be split into multiple files (Electron
 * docs: its `require` cannot load files), so the logic stays inline here;
 * the compiled dist/preload.js is covered by preload.test.ts, which loads it
 * with an `electron` module stub and asserts the exposed bridge.
 */

import { contextBridge, ipcRenderer } from "electron";

interface BackendInfo {
  port: number;
  baseUrl: string;
  ready: boolean;
  token: string;
}

interface ApiResult {
  status: number;
  ok: boolean;
  body: unknown;
}

/** Internal helper — NOT exposed through contextBridge. */
async function getBackendInfo(): Promise<BackendInfo> {
  return (await ipcRenderer.invoke("cai:get-backend-info")) as BackendInfo;
}

async function request(path: string, init?: RequestInit): Promise<ApiResult> {
  const info = await getBackendInfo();
  const url = `${info.baseUrl}${path}`;
  const headers = new Headers(init?.headers);
  // Token lives only inside this isolated preload world, never in page JS.
  headers.set("X-Session-Token", info.token);
  const response = await fetch(url, { ...init, headers });
  const text = await response.text();
  let body: unknown = text;
  try {
    body = JSON.parse(text);
  } catch {
    /* keep raw text */
  }
  return { status: response.status, ok: response.ok, body };
}

// Renderer-visible bridge: exactly one method; it returns API results only,
// never the token or backend metadata (audit AUD-SEC-001).
contextBridge.exposeInMainWorld("caiApi", {
  request,
});
