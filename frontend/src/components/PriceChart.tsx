import { useEffect, useRef, useState } from "react";
import {
  ColorType,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type UTCTimestamp,
} from "lightweight-charts";
import { api } from "../api/client";
import type { Candle } from "../types";

const INTERVALS = ["1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "1d"] as const;

interface Props {
  symbol: string;
  interval: string;
  onIntervalChange: (interval: string) => void;
}

function toSeriesData(candles: Candle[]) {
  return candles.map((c) => ({
    time: Math.floor(c.open_time_utc) as UTCTimestamp,
    open: Number(c.open),
    high: Number(c.high),
    low: Number(c.low),
    close: Number(c.close),
    volume: Number(c.volume),
  }));
}

export function PriceChart({ symbol, interval, onIntervalChange }: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const seriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [lastCandle, setLastCandle] = useState<Candle | null>(null);
  // Newest candle time currently drawn — lets background refreshes use
  // series.update() instead of setData() (which would reset the zoom).
  const lastCandleTimeRef = useRef<number | null>(null);
  // Consecutive background refresh failures — after 3 the chart must TELL
  // the user its data is frozen instead of staying silently stale
  // (round-4 audit AUD-10).
  const failStreakRef = useRef(0);
  const [staleNote, setStaleNote] = useState(false);

  useEffect(() => {
    if (!containerRef.current) return;
    const chart = createChart(containerRef.current, {
      layout: {
        background: { type: ColorType.Solid, color: "#0c121d" },
        textColor: "#93a3bb",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "rgba(255, 255, 255, 0.04)" },
        horzLines: { color: "rgba(255, 255, 255, 0.04)" },
      },
      crosshair: { mode: 0 },
      timeScale: { timeVisible: true, secondsVisible: false, borderColor: "#1c2739" },
      rightPriceScale: { borderColor: "#1c2739" },
      autoSize: true,
    });
    const series = chart.addCandlestickSeries({
      upColor: "#10d9a0",
      downColor: "#ff5470",
      borderUpColor: "#10d9a0",
      borderDownColor: "#ff5470",
      wickUpColor: "#10d9a0",
      wickDownColor: "#ff5470",
    });
    chartRef.current = chart;
    seriesRef.current = series;
    return () => {
      chart.remove();
      chartRef.current = null;
      seriesRef.current = null;
    };
  }, []);

  // Live refresh (user report 2026-12-21: the chart stayed frozen until a
  // manual timeframe switch): refetch every 3 s — the same cadence as the
  // price table — SILENTLY. Background failures keep the last good chart;
  // updates go through series.update() so the visible zoom/scroll is never
  // reset (fitContent only on the initial load per symbol/interval).
  useEffect(() => {
    let cancelled = false;
    lastCandleTimeRef.current = null;

    const load = (initial: boolean) => {
      if (initial) {
        setLoading(true);
        setError(null);
      }
      api
        .candles(symbol, interval, 150)
        .then((res) => {
          if (cancelled) return;
          failStreakRef.current = 0;
          setStaleNote(false);
          if (!seriesRef.current) return;
          // Background tick with no data: keep the last good chart as-is.
          if (!initial && res.candles.length === 0) return;
          const data = toSeriesData(res.candles);
          const lastTime = lastCandleTimeRef.current;
          if (initial || lastTime == null) {
            seriesRef.current.setData(data);
            chartRef.current?.timeScale().fitContent();
            const initialPoint = data.length > 0 ? data[data.length - 1] : undefined;
            lastCandleTimeRef.current = initialPoint ? (initialPoint.time as number) : null;
          } else {
            for (const point of data) {
              if ((point.time as number) >= lastTime) {
                seriesRef.current.update(point);
              }
            }
            const newestPoint = data.length > 0 ? data[data.length - 1] : undefined;
            const newest = newestPoint ? (newestPoint.time as number) : null;
            if (newest != null && newest > lastTime) lastCandleTimeRef.current = newest;
          }
          setLastCandle(res.candles[res.candles.length - 1] ?? null);
          if (initial) setLoading(false);
        })
        .catch((err: unknown) => {
          if (cancelled) return;
          if (initial) {
            setError(err instanceof Error ? err.message : "Помилка завантаження свічок");
            setLoading(false);
          } else {
            // Background refresh failures stay silent for the chart itself —
            // never blank it — but after 3 in a row the stale note tells the
            // user the data stopped updating (AUD-10).
            failStreakRef.current += 1;
            if (failStreakRef.current >= 3) setStaleNote(true);
          }
        });
    };

    load(true);
    const timer = window.setInterval(() => load(false), 3000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [symbol, interval]);

  return (
    <div className="card chart-wrap">
      <div className="chart-header">
        <h2>
          Графік · {symbol} · {interval}
        </h2>
        <div className="tf-buttons" role="group" aria-label="Таймфрейм">
          {INTERVALS.map((tf) => (
            <button
              key={tf}
              type="button"
              className={`tf-btn ${tf === interval ? "active" : ""}`}
              onClick={() => onIntervalChange(tf)}
            >
              {tf}
            </button>
          ))}
        </div>
      </div>
      <div className="chart-container" ref={containerRef} data-testid="chart-container">
        {error && <div className="chart-empty">Помилка: {error}</div>}
        {!error && loading && <div className="chart-empty">Завантаження…</div>}
      </div>
      <div className="chart-note">
        {lastCandle
          ? `Остання свічка: O ${lastCandle.open} · H ${lastCandle.high} · L ${lastCandle.low} · C ${lastCandle.close} (час UTC)`
          : "Свічки відсутні — немає даних"}
        {staleNote && (
          <span style={{ color: "var(--warning)" }}>
            {" "}
            · оновлення не вдалося — дані застарілі
          </span>
        )}
      </div>
    </div>
  );
}
