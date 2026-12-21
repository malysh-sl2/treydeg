/** Formatting helpers — presentation only, no business logic (spec section 08). */

/** Format a decimal string price with symbol-appropriate precision. */
export function formatPrice(value: string | null | undefined, symbol?: string): string {
  if (value == null) return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  if (symbol?.startsWith("XRP") || symbol?.startsWith("DOGE")) {
    return n.toLocaleString("uk-UA", { minimumFractionDigits: 4, maximumFractionDigits: 6 });
  }
  if (n >= 1000) {
    return n.toLocaleString("uk-UA", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
  }
  if (n >= 1) {
    return n.toLocaleString("uk-UA", { minimumFractionDigits: 2, maximumFractionDigits: 4 });
  }
  return n.toLocaleString("uk-UA", { minimumFractionDigits: 4, maximumFractionDigits: 6 });
}

export function formatPercent(value: string | null | undefined, digits = 3): string {
  if (value == null) return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  return `${n.toLocaleString("uk-UA", { minimumFractionDigits: digits, maximumFractionDigits: digits })}%`;
}

export function formatBps(value: string | null | undefined): string {
  if (value == null) return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  return `${n.toLocaleString("uk-UA", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} bps`;
}

export function formatVolume(value: string | null | undefined): string {
  if (value == null) return "—";
  const n = Number(value);
  if (!Number.isFinite(n)) return "—";
  if (n >= 1_000_000_000) return `${(n / 1_000_000_000).toLocaleString("uk-UA", { maximumFractionDigits: 2 })} млрд`;
  if (n >= 1_000_000) return `${(n / 1_000_000).toLocaleString("uk-UA", { maximumFractionDigits: 2 })} млн`;
  if (n >= 1_000) return `${(n / 1_000).toLocaleString("uk-UA", { maximumFractionDigits: 1 })} тис.`;
  return n.toLocaleString("uk-UA", { maximumFractionDigits: 2 });
}

/** Age of data in a human-readable Ukrainian form. */
export function formatAge(seconds: number | null): string {
  if (seconds == null) return "немає даних";
  if (seconds < 1) return "щойно";
  if (seconds < 60) return `${Math.round(seconds)} с тому`;
  if (seconds < 3600) return `${Math.round(seconds / 60)} хв тому`;
  return `${Math.round(seconds / 3600)} год тому`;
}

export function formatTimeKyiv(epochSeconds: number | null): string {
  if (epochSeconds == null) return "—";
  return new Date(epochSeconds * 1000).toLocaleTimeString("uk-UA", {
    timeZone: "Europe/Kyiv",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export const STATUS_LABEL_UA: Record<string, string> = {
  connected: "Підключено",
  stale: "Дані застаріли",
  disconnected: "Відключено",
  no_data: "Немає даних",
  degraded: "Частково",
};
