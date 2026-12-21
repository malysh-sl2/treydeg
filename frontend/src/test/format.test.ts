import { describe, expect, it } from "vitest";
import {
  STATUS_LABEL_UA,
  formatAge,
  formatBps,
  formatPercent,
  formatPrice,
  formatVolume,
} from "../utils/format";

describe("formatPrice", () => {
  it("returns dash for null/undefined/invalid", () => {
    expect(formatPrice(null)).toBe("—");
    expect(formatPrice(undefined)).toBe("—");
    expect(formatPrice("abc")).toBe("—");
  });

  it("formats BTC-like prices with 2 decimals", () => {
    const out = formatPrice("42000.10", "BTCUSDT");
    expect(out).toContain("42");
    expect(out).toContain("000");
  });

  it("formats XRP-like small prices with more precision", () => {
    const out = formatPrice("0.5200", "XRPUSDT");
    expect(out).toContain("0,52"); // uk-UA uses comma decimal separator
  });
});

describe("formatPercent", () => {
  it("formats with requested digits", () => {
    expect(formatPercent("1.25", 2)).toBe("1,25%");
    expect(formatPercent(null)).toBe("—");
  });
});

describe("formatBps", () => {
  it("appends bps unit", () => {
    expect(formatBps("2.35")).toBe("2,35 bps");
    expect(formatBps(null)).toBe("—");
  });
});

describe("formatVolume", () => {
  it("scales large numbers", () => {
    expect(formatVolume("1234567.89")).toContain("1,23 млн");
    expect(formatVolume("2000000000")).toContain("2 млрд");
    expect(formatVolume("1500")).toContain("1,5 тис.");
    expect(formatVolume(null)).toBe("—");
  });
});

describe("formatAge", () => {
  it("describes freshness in Ukrainian", () => {
    expect(formatAge(null)).toBe("немає даних");
    expect(formatAge(0.4)).toBe("щойно");
    expect(formatAge(12)).toBe("12 с тому");
    expect(formatAge(120)).toBe("2 хв тому");
    expect(formatAge(7200)).toBe("2 год тому");
  });
});

describe("status labels", () => {
  it("covers all connection statuses including degraded (AUD-STREAM-002)", () => {
    for (const key of ["connected", "stale", "disconnected", "no_data", "degraded"]) {
      expect(STATUS_LABEL_UA[key]).toBeTruthy();
    }
    expect(STATUS_LABEL_UA["degraded"]).toBe("Частково");
  });
});
