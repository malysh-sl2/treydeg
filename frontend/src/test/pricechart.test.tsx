import { act, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { PriceChart } from "../components/PriceChart";
import type { Candle, CandlesResponse } from "../types";

/**
 * Regression: the chart was fetched once per [symbol, interval] and stayed
 * frozen until a manual timeframe switch (user report 2026-12-21).
 * It must now refetch silently every 3 s via series.update() — never
 * setData()/fitContent() on background ticks (that would reset the zoom),
 * and never flash the "Завантаження…" overlay after the initial load.
 */

const { seriesMock, chartMock } = vi.hoisted(() => {
  const seriesMock = {
    setData: vi.fn(),
    update: vi.fn(),
  };
  const chartMock = {
    addCandlestickSeries: vi.fn(() => seriesMock),
    remove: vi.fn(),
    timeScale: vi.fn(() => ({ fitContent: vi.fn() })),
  };
  return { seriesMock, chartMock };
});

vi.mock("lightweight-charts", () => ({
  createChart: vi.fn(() => chartMock),
  ColorType: { Solid: "solid" },
}));

vi.mock("../api/client", () => ({
  api: { candles: vi.fn() },
}));

import { api } from "../api/client";

const candlesMock = vi.mocked(api.candles);

function mkCandle(time: number, close: number): Candle {
  return {
    open_time_ms: time * 1000,
    open_time_utc: time,
    open: "100",
    high: "110",
    low: "90",
    close: String(close),
    volume: "1",
    quote_volume: "100",
  };
}

function mkResponse(candles: Candle[]): CandlesResponse {
  return {
    symbol: "BTCUSDT",
    interval: "1m",
    count: candles.length,
    fetched_at_ms: 1_700_000_000_000,
    last_is_closed: true,
    candles,
  };
}

describe("PriceChart live refresh", () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.clearAllMocks();
    candlesMock.mockResolvedValue(mkResponse([mkCandle(1_000, 100)]));
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it("refetches every 3 s and updates the series without resetting the chart", async () => {
    render(<PriceChart symbol="BTCUSDT" interval="1m" onIntervalChange={() => {}} />);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0); // flush initial load
    });

    // Initial load: full setData + fitContent, overlay gone.
    expect(candlesMock).toHaveBeenCalledTimes(1);
    expect(seriesMock.setData).toHaveBeenCalledTimes(1);
    expect(screen.queryByText("Завантаження…")).toBeNull();
    expect(screen.getByText(/Остання свічка/)).toBeInTheDocument();

    // Background tick after 3 s: refetch happens…
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000);
    });
    expect(candlesMock).toHaveBeenCalledTimes(2);

    // …and it must NOT reload the whole series (zoom preserved)…
    expect(seriesMock.setData).toHaveBeenCalledTimes(1);
    expect(seriesMock.update).toHaveBeenCalledTimes(1);
    expect(seriesMock.update).toHaveBeenCalledWith(
      expect.objectContaining({ time: 1_000 }),
    );

    // …and must not flash the loading overlay.
    expect(screen.queryByText("Завантаження…")).toBeNull();
    expect(screen.getByText(/Остання свічка/)).toBeInTheDocument();
  });

  it("keeps the last good chart when a background refresh fails", async () => {
    render(<PriceChart symbol="BTCUSDT" interval="1m" onIntervalChange={() => {}} />);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(seriesMock.setData).toHaveBeenCalledTimes(1);

    candlesMock.mockRejectedValueOnce(new Error("network down"));
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000);
    });

    // No error overlay from a background failure, no reload, no crash.
    expect(screen.queryByText(/Помилка/)).toBeNull();
    expect(seriesMock.setData).toHaveBeenCalledTimes(1);
    expect(screen.getByText(/Остання свічка/)).toBeInTheDocument();
    // One failure is not yet "stale" — no warning note after a single miss.
    expect(screen.queryByText(/дані застарілі/)).toBeNull();
  });

  it("warns that data is stale after 3 consecutive failed refreshes (AUD-10)", async () => {
    render(<PriceChart symbol="BTCUSDT" interval="1m" onIntervalChange={() => {}} />);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(seriesMock.setData).toHaveBeenCalledTimes(1);

    candlesMock.mockRejectedValueOnce(new Error("down 1"));
    candlesMock.mockRejectedValueOnce(new Error("down 2"));
    candlesMock.mockRejectedValueOnce(new Error("down 3"));

    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000); // failure #1
    });
    expect(screen.queryByText(/дані застарілі/)).toBeNull();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000); // failure #2
    });
    expect(screen.queryByText(/дані застарілі/)).toBeNull();
    await act(async () => {
      await vi.advanceTimersByTimeAsync(3000); // failure #3
    });

    // The note appears, but the last good chart stays rendered — never blanked.
    expect(screen.getByText(/дані застарілі/)).toBeInTheDocument();
    expect(screen.getByText(/Остання свічка/)).toBeInTheDocument();
    expect(screen.queryByText(/Помилка/)).toBeNull();
    expect(seriesMock.setData).toHaveBeenCalledTimes(1);
  });

  it("restarts the poll when the interval changes", async () => {
    const { rerender } = render(
      <PriceChart symbol="BTCUSDT" interval="1m" onIntervalChange={() => {}} />,
    );
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    expect(candlesMock).toHaveBeenCalledTimes(1);

    rerender(<PriceChart symbol="BTCUSDT" interval="3m" onIntervalChange={() => {}} />);
    await act(async () => {
      await vi.advanceTimersByTimeAsync(0);
    });
    // New interval = fresh initial load (setData again, params changed).
    expect(candlesMock).toHaveBeenCalledTimes(2);
    expect(candlesMock).toHaveBeenLastCalledWith("BTCUSDT", "3m", 150);
    expect(seriesMock.setData).toHaveBeenCalledTimes(2);
  });
});
