/**
 * Secure preload bridge (spec section 09).
 *
 * The session token never becomes a page-level global: renderer code calls
 * `window.caiApi.request(...)`, and the token is injected here, inside the
 * isolated preload world, on every request.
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

contextBridge.exposeInMainWorld("caiApi", {
  request,
  getBackendInfo,
});
