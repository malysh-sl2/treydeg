/** Global UI state (Zustand). Polling lives here; no business logic. */

import { create } from "zustand";
import { api, ApiError } from "./api/client";
import type {
  AppSettings,
  ConnectionStatus,
  PriceResponse,
  SymbolInfo,
  SystemStatus,
} from "./types";

interface AppState {
  symbols: SymbolInfo[];
  prices: Record<string, PriceResponse>;
  system: SystemStatus | null;
  settings: AppSettings | null;
  selectedSymbol: string;
  interval: string;
  backendReachable: boolean;
  /** True when the LAST prices refresh got at least one answer. When false,
   * displayed quotes are frozen — the UI must mark them (audit AUD-10). */
  pricesFresh: boolean;
  /** Last failure of settings persistence (default symbol/interval PUT). */
  settingsSaveError: string | null;
  error: string | null;

  refreshSymbols: () => Promise<void>;
  refreshPrices: () => Promise<void>;
  refreshSystem: () => Promise<void>;
  loadSettings: () => Promise<void>;
  selectSymbol: (symbol: string) => void;
  setInterval: (interval: string) => void;
}

export const useAppStore = create<AppState>((set, get) => ({
  symbols: [],
  prices: {},
  system: null,
  settings: null,
  selectedSymbol: "BTCUSDT",
  interval: "1m",
  backendReachable: false,
  pricesFresh: true,
  settingsSaveError: null,
  error: null,

  refreshSymbols: async () => {
    try {
      const res = await api.symbols();
      set({ symbols: res.symbols, backendReachable: true, error: null });
    } catch (err) {
      set({
        backendReachable: false,
        error: err instanceof ApiError ? err.message : "Не вдалося зв'язатися з backend",
      });
    }
  },

  refreshPrices: async () => {
    const { symbols, selectedSymbol } = get();
    const targets = symbols.length > 0 ? symbols.map((s) => s.symbol) : [selectedSymbol];
    const next: Record<string, PriceResponse> = { ...get().prices };
    let anyOk = false;
    for (const symbol of targets) {
      try {
        next[symbol] = await api.price(symbol);
        anyOk = true;
      } catch {
        /* keep previous value; staleness is decided by backend freshness */
      }
    }
    set({
      prices: next,
      backendReachable: anyOk || get().backendReachable,
      // Zero successful fetches this round → the quotes on screen are
      // frozen; components must mark them (audit AUD-10).
      pricesFresh: anyOk,
    });
  },

  refreshSystem: async () => {
    try {
      const status = await api.systemStatus();
      set({ system: status, backendReachable: true, error: null });
    } catch (err) {
      set({
        backendReachable: false,
        error: err instanceof ApiError ? err.message : "Не вдалося отримати системний статус",
      });
    }
  },

  loadSettings: async () => {
    try {
      const settings = await api.getSettings();
      set({
        settings,
        selectedSymbol: settings.default_symbol,
        interval: settings.default_interval,
      });
    } catch {
      /* defaults remain; settings failure is non-fatal */
    }
  },

  selectSymbol: (symbol) => {
    set({ selectedSymbol: symbol });
    // Persist the default symbol (same contract as the interval handler) —
    // a failed PUT is surfaced in the UI, never silently dropped
    // (round-4 audit AUD-16).
    void api
      .putSettings({ default_symbol: symbol })
      .then(() => set({ settingsSaveError: null }))
      .catch(() =>
        set({ settingsSaveError: "Не вдалося зберегти символ за замовчуванням" }),
      );
  },
  setInterval: (interval) => {
    set({ interval });
    void api
      .putSettings({ default_interval: interval })
      .then(() => set({ settingsSaveError: null }))
      .catch(() =>
        set({ settingsSaveError: "Не вдалося зберегти інтервал за замовчуванням" }),
      );
  },
}));

export function overallStatus(system: SystemStatus | null): ConnectionStatus {
  return system?.market_stream.status ?? "no_data";
}
