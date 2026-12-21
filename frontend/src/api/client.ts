/**
 * Local backend API client.
 *
 * Security model (spec section 09):
 * - Renderer only talks to the local backend (relative /api paths via Vite
 *   proxy in dev, or Electron main proxy in packaged app).
 * - Session token comes from Electron preload when available, otherwise from
 *   the dev-only VITE_SESSION_TOKEN env (never committed as a real secret).
 * - No Binance keys, no private endpoints, no trading calls (spec section 56).
 */

import type {
  AppSettings,
  CandlesResponse,
  PriceResponse,
  SymbolInfo,
  SystemStatus,
} from "../types";

interface CaiApiResult {
  status: number;
  ok: boolean;
  body: unknown;
}

interface CaiApiBridge {
  /**
   * The ONLY renderer-visible method. The session token and backend metadata
   * stay inside the isolated preload world and are never returned to page JS
   * (audit AUD-SEC-001).
   */
  request: (path: string, init?: RequestInit) => Promise<CaiApiResult>;
}

declare global {
  interface Window {
    /** Injected by the Electron preload (production path). Token stays there. */
    caiApi?: CaiApiBridge;
  }
}

function resolveToken(): string {
  // Dev (Vite) path: token provided via env; Electron path uses caiApi bridge
  // so the token never becomes a page-level global.
  return import.meta.env.VITE_SESSION_TOKEN ?? "";
}

export class ApiError extends Error {
  constructor(
    public readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (window.caiApi) {
    const result = await window.caiApi.request(path, init);
    if (!result.ok) {
      const body = result.body as { detail?: string } | undefined;
      throw new ApiError(result.status, body?.detail ?? `HTTP ${result.status}`);
    }
    return result.body as T;
  }

  const response = await fetch(path, {
    ...init,
    headers: {
      "X-Session-Token": resolveToken(),
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = (await response.json()) as { detail?: string };
      if (body.detail) detail = body.detail;
    } catch {
      /* keep statusText */
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

export const api = {
  health: () => request<{ status: string; version: string; time_utc: string }>("/api/health"),
  systemStatus: () => request<SystemStatus>("/api/system/status"),
  symbols: () => request<{ symbols: SymbolInfo[]; total: number }>("/api/market/symbols"),
  price: (symbol: string) => request<PriceResponse>(`/api/market/prices/${symbol}`),
  candles: (symbol: string, interval: string, limit = 150) =>
    request<CandlesResponse>(
      `/api/market/candles/${symbol}?interval=${encodeURIComponent(interval)}&limit=${limit}`,
    ),
  getSettings: () => request<AppSettings>("/api/settings"),
  putSettings: (patch: Partial<AppSettings>) =>
    request<AppSettings>("/api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(patch),
    }),
};
