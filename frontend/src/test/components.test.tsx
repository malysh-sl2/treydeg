import { render, screen, fireEvent } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { StatusBar } from "../components/StatusBar";
import { SymbolTable } from "../components/SymbolTable";
import { SystemPanel } from "../components/SystemPanel";
import { VirtualBanner } from "../components/VirtualBanner";
import type { PriceResponse, SymbolInfo, SystemStatus } from "../types";

const symbols: SymbolInfo[] = [
  {
    symbol: "BTCUSDT",
    base_asset: "BTC",
    quote_asset: "USDT",
    display_name: "Bitcoin",
    market: "spot",
    age_seconds: 1,
    status: "connected",
    stale_after_seconds: 5,
    inconsistent_quote: false,
    freshness_basis: "local_receive_time",
  },
  {
    symbol: "ETHUSDT",
    base_asset: "ETH",
    quote_asset: "USDT",
    display_name: "Ethereum",
    market: "spot",
    age_seconds: 50,
    status: "stale",
    stale_after_seconds: 5,
    inconsistent_quote: false,
    freshness_basis: "local_receive_time",
  },
];

const prices: Record<string, PriceResponse> = {
  BTCUSDT: {
    symbol: "BTCUSDT",
    status: "connected",
    data: {
      last: "42000.10",
      bid: "42000.10",
      ask: "42000.20",
      bid_qty: "1",
      ask_qty: "2",
      spread_absolute: "0.10",
      spread_percent: "0.000238095",
      spread_bps: "0.0238095",
      quote_volume_24h: "1234567.89",
      price_change_percent_24h: "1.25",
      event_time_ms: null,
      received_at_utc: 1766347200,
      inconsistent_quote: false,
    },
    freshness: {
      age_seconds: 1,
      status: "connected",
      stale_after_seconds: 5,
      inconsistent_quote: false,
      freshness_basis: "local_receive_time",
    },
  },
  ETHUSDT: {
    symbol: "ETHUSDT",
    status: "stale",
    data: null,
    freshness: {
      age_seconds: 50,
      status: "stale",
      stale_after_seconds: 5,
      inconsistent_quote: false,
      freshness_basis: "local_receive_time",
    },
  },
};

describe("VirtualBanner", () => {
  it("shows the mandatory virtual-trading warning (spec 48)", () => {
    render(<VirtualBanner />);
    const banner = screen.getByTestId("virtual-banner");
    expect(banner.textContent?.toLowerCase()).toContain("віртуальна торгівля");
    expect(banner.textContent?.toLowerCase()).toContain("реальні кошти не використовуються");
  });
});

describe("SymbolTable", () => {
  it("renders five symbols with price columns", () => {
    render(
      <SymbolTable symbols={symbols} prices={prices} selected="BTCUSDT" onSelect={() => {}} fresh />,
    );
    expect(screen.getByTestId("symbol-table")).toBeInTheDocument();
    expect(screen.getByText("BTC")).toBeInTheDocument();
    expect(screen.getByText("ETH")).toBeInTheDocument();
    // Bid/Ask/spread present for BTC
    expect(screen.getAllByText(/42.?000/).length).toBeGreaterThan(0);
    // Status badges
    expect(screen.getByText("Підключено")).toBeInTheDocument();
    expect(screen.getByText("Дані застаріли")).toBeInTheDocument();
    // Missing data shown honestly (—), not faked with numbers
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
  });

  it("emits onSelect when a row is clicked", () => {
    const onSelect = vi.fn();
    render(<SymbolTable symbols={symbols} prices={prices} selected="BTCUSDT" onSelect={onSelect} fresh />);
    fireEvent.click(screen.getByText("ETH").closest("tr")!);
    expect(onSelect).toHaveBeenCalledWith("ETHUSDT");
  });

  it("shows empty-state when no symbols", () => {
    render(<SymbolTable symbols={[]} prices={{}} selected="BTCUSDT" onSelect={() => {}} fresh />);
    expect(screen.getByText(/Немає даних/)).toBeInTheDocument();
  });

  it("marks frozen quotes as unreachable instead of keeping «Підключено» (AUD-10)", () => {
    render(
      <SymbolTable symbols={symbols} prices={prices} selected="BTCUSDT" onSelect={() => {}} fresh={false} />,
    );
    // No stale «connected»/«stale» badges while the backend does not answer.
    expect(screen.queryByText("Підключено")).not.toBeInTheDocument();
    expect(screen.queryByText("Дані застаріли")).not.toBeInTheDocument();
    expect(screen.getAllByText("Зв'язку немає").length).toBe(symbols.length);
    // Frozen age is hidden, not shown as a live value.
    expect(screen.queryByText(/с тому/)).not.toBeInTheDocument();
  });
});

const systemStatus: SystemStatus = {
  app_version: "0.1.0-dev",
  python_version: "3.11.2",
  platform: "linux",
  uptime_seconds: 42,
  cpu: { percent: 5, logical_cores: 2, physical_cores: 2 },
  ram: { total_bytes: 4_000_000_000, available_bytes: 3_000_000_000, percent: 25 },
  disk: { total_bytes: 20_000_000_000, free_bytes: 10_000_000_000, percent: 50 },
  gpu: { available: false, note: "no GPU in this environment" },
  data_dir: "/tmp/data",
  market_stream: {
    status: "connected",
    cycles: 5,
    successful_cycles: 5,
    failed_cycles: 0,
    rejected_quotes: 0,
    consecutive_failures: 0,
    reconnects: 1,
    last_error: null,
    last_success_at: 1766347200,
    next_retry_delay_seconds: 0,
    poll_interval_seconds: 5,
    stale_after_seconds: 5,
    freshness_basis: "local_receive_time",
    quotes_fetched: 5,
    quotes_accepted: 5,
    api_latency_ms: 12.5,
    api_latency_endpoint: "/api/v3/ticker/24hr",
  },
};

describe("SystemPanel", () => {
  it("shows measured API latency labeled with its endpoint (SYS-015 / AUD-15)", () => {
    render(<SystemPanel system={systemStatus} />);
    expect(screen.getByText("Затримка API")).toBeInTheDocument();
    // The number must say WHICH endpoint it belongs to (AUD-15).
    expect(screen.getByText("12.5 мс (/api/v3/ticker/24hr)")).toBeInTheDocument();
  });

  it("shows an honest dash before any latency exists", () => {
    const noLatency: SystemStatus = {
      ...systemStatus,
      market_stream: { ...systemStatus.market_stream, api_latency_ms: null },
    };
    render(<SystemPanel system={noLatency} />);
    expect(screen.getByText("Затримка API")).toBeInTheDocument();
    // The panel's other values render; latency cell shows the dash.
    expect(screen.getAllByText("—").length).toBeGreaterThan(0);
  });
});

describe("StatusBar", () => {
  it("never shows a frozen Binance status when the backend is down (AUD3-011)", () => {
    render(
      <StatusBar
        backendReachable={false}
        streamStatus="connected"
        clock="12:00:00"
        appVersion={null}
      />,
    );
    // The stale "connected" value must not be presented as current truth.
    expect(screen.queryByText(/Підключено/)).toBeNull();
    expect(screen.getByText(/недоступний/)).toBeInTheDocument();
    expect(screen.getByText(/Binance: —/)).toBeInTheDocument();
  });

  it("shows the live stream status when the backend is reachable", () => {
    render(
      <StatusBar
        backendReachable={true}
        streamStatus="degraded"
        clock="12:00:00"
        appVersion="0.1.0-dev"
      />,
    );
    expect(screen.getByText(/Частково/)).toBeInTheDocument();
    expect(screen.getByText(/активний/)).toBeInTheDocument();
  });
});
