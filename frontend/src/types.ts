/** Shared API types for the local backend (contract version 1). */

export type ConnectionStatus =
  | "connected"
  | "stale"
  | "disconnected"
  | "no_data"
  /** Partial coverage: some symbols have fresh data, others have none yet. */
  | "degraded";

export interface SymbolInfo {
  symbol: string;
  base_asset: string;
  quote_asset: string;
  display_name: string;
  market: "spot";
  age_seconds: number | null;
  status: ConnectionStatus;
  stale_after_seconds: number;
  inconsistent_quote: boolean;
  freshness_basis: string;
}

export interface PriceData {
  last: string | null;
  bid: string | null;
  ask: string | null;
  bid_qty: string | null;
  ask_qty: string | null;
  spread_absolute: string | null;
  spread_percent: string | null;
  spread_bps: string | null;
  quote_volume_24h: string | null;
  price_change_percent_24h: string | null;
  /** Exchange event time when the source provides one (None for Spot bookTicker). */
  event_time_ms: number | null;
  /** Local receive time (epoch seconds) — NOT confirmed market-event freshness. */
  received_at_utc: number | null;
  inconsistent_quote: boolean;
}

export interface PriceResponse {
  symbol: string;
  status: ConnectionStatus;
  data: PriceData | null;
  freshness: {
    age_seconds: number | null;
    status: ConnectionStatus;
    stale_after_seconds: number;
    inconsistent_quote: boolean;
    /** "local_receive_time" — age is local fetch time, not exchange event time. */
    freshness_basis: string;
  };
}

export interface Candle {
  open_time_ms: number;
  open_time_utc: number;
  open: string;
  high: string;
  low: string;
  close: string;
  volume: string;
  quote_volume: string;
  /** Binance close time (ms) — lets the UI tell a forming candle from a final one. */
  close_time_ms?: number;
}

export interface CandlesResponse {
  symbol: string;
  interval: string;
  count: number;
  /** Local server clock at fetch time (ms) — age the candle data against it. */
  fetched_at_ms: number;
  /** Null only when the candle list is empty; false = the last candle is still forming. */
  last_is_closed: boolean | null;
  candles: Candle[];
}

export interface SystemStatus {
  app_version: string;
  python_version: string;
  platform: string;
  uptime_seconds: number;
  cpu: { percent: number | null; logical_cores: number; physical_cores: number | null };
  ram: { total_bytes: number; available_bytes: number; percent: number };
  disk: { total_bytes: number; free_bytes: number; percent: number | null };
  gpu: { available: boolean; note: string };
  data_dir: string;
  market_stream: {
    status: ConnectionStatus;
    cycles: number;
    successful_cycles: number;
    failed_cycles: number;
    rejected_quotes: number;
    consecutive_failures: number;
    reconnects: number;
    last_error: string | null;
    last_success_at: number | null;
    next_retry_delay_seconds: number;
    poll_interval_seconds: number;
    stale_after_seconds: number;
    freshness_basis: string;
    quotes_fetched: number;
    quotes_accepted: number;
    /** Measured round-trip latency of the last Binance request, ms (null before the first request). */
    api_latency_ms: number | null;
    /** Path of the endpoint the latency belongs to (null before the first request). */
    api_latency_endpoint: string | null;
  };
}

export interface AppSettings {
  default_symbol: string;
  default_interval: string;
  poll_interval_seconds: number;
  stale_after_seconds: number;
}
