import { beforeEach, describe, expect, it, vi } from "vitest";

/**
 * Store-level regressions for round-4 audit findings:
 * - AUD-10: pricesFresh must go false when a refresh round gets no answers
 *   (frozen quotes must be marked by the UI, not shown as live);
 * - AUD-16: default symbol/interval persistence failures must be surfaced
 *   via settingsSaveError instead of being swallowed.
 */

vi.mock("../api/client", () => ({
  api: {
    price: vi.fn(),
    putSettings: vi.fn(),
    symbols: vi.fn(),
    systemStatus: vi.fn(),
    getSettings: vi.fn(),
  },
  ApiError: class ApiError extends Error {},
}));

import { api, ApiError } from "../api/client";
import { useAppStore } from "../store";

const priceMock = vi.mocked(api.price);
const putSettingsMock = vi.mocked(api.putSettings);

const okPrice = {
  symbol: "BTCUSDT",
  status: "connected" as const,
  data: {
    symbol: "BTCUSDT",
    bid: "1",
    ask: "1",
    last: "1",
    spread_absolute: "0",
    spread_percent: "0",
    spread_bps: "0",
    quote_volume_24h: "0",
    price_change_percent_24h: "0",
    event_time_ms: null,
    received_at_utc: 0,
    inconsistent_quote: false,
  },
  freshness: { age_seconds: 0.1, basis: "local_receive_time" },
};

function resetStore() {
  useAppStore.setState({
    symbols: [{ symbol: "BTCUSDT" } as never],
    prices: {},
    pricesFresh: true,
    settingsSaveError: null,
    selectedSymbol: "BTCUSDT",
    interval: "1m",
    error: null,
  });
}

describe("store pricesFresh (AUD-10)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetStore();
  });

  it("stays true when at least one price fetch succeeds", async () => {
    priceMock.mockResolvedValue(okPrice as never);
    await useAppStore.getState().refreshPrices();
    expect(useAppStore.getState().pricesFresh).toBe(true);
  });

  it("turns false when every price fetch fails — frozen quotes must be marked", async () => {
    priceMock.mockRejectedValue(new ApiError(0, "backend down"));
    await useAppStore.getState().refreshPrices();
    expect(useAppStore.getState().pricesFresh).toBe(false);
    // …and recovers on the next successful round.
    priceMock.mockResolvedValue(okPrice as never);
    await useAppStore.getState().refreshPrices();
    expect(useAppStore.getState().pricesFresh).toBe(true);
  });
});

describe("store settings persistence (AUD-16)", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetStore();
  });

  it("selectSymbol persists default_symbol and clears the error on success", async () => {
    putSettingsMock.mockResolvedValue({} as never);
    useAppStore.getState().selectSymbol("ETHUSDT");
    expect(useAppStore.getState().selectedSymbol).toBe("ETHUSDT");
    await vi.waitFor(() => {
      expect(putSettingsMock).toHaveBeenCalledWith({ default_symbol: "ETHUSDT" });
      expect(useAppStore.getState().settingsSaveError).toBeNull();
    });
  });

  it("surfaces a failed default_symbol PUT instead of dropping it silently", async () => {
    putSettingsMock.mockRejectedValue(new ApiError(401, "unauthorized"));
    useAppStore.getState().selectSymbol("ETHUSDT");
    await vi.waitFor(() => {
      expect(useAppStore.getState().settingsSaveError).toMatch(/символ/);
    });
  });

  it("setInterval persists default_interval and reports failures", async () => {
    putSettingsMock.mockRejectedValue(new ApiError(401, "unauthorized"));
    useAppStore.getState().setInterval("5m");
    expect(useAppStore.getState().interval).toBe("5m");
    await vi.waitFor(() => {
      expect(putSettingsMock).toHaveBeenCalledWith({ default_interval: "5m" });
      expect(useAppStore.getState().settingsSaveError).toMatch(/інтервал/);
    });
  });
});
