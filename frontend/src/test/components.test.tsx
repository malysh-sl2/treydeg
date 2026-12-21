import { render, screen, fireEvent } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SymbolTable } from "../components/SymbolTable";
import { VirtualBanner } from "../components/VirtualBanner";
import type { PriceResponse, SymbolInfo } from "../types";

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
      <SymbolTable symbols={symbols} prices={prices} selected="BTCUSDT" onSelect={() => {}} />,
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
    render(<SymbolTable symbols={symbols} prices={prices} selected="BTCUSDT" onSelect={onSelect} />);
    fireEvent.click(screen.getByText("ETH").closest("tr")!);
    expect(onSelect).toHaveBeenCalledWith("ETHUSDT");
  });

  it("shows empty-state when no symbols", () => {
    render(<SymbolTable symbols={[]} prices={{}} selected="BTCUSDT" onSelect={() => {}} />);
    expect(screen.getByText(/Немає даних/)).toBeInTheDocument();
  });
});
