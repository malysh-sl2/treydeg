import { Activity } from "lucide-react";
import { STATUS_LABEL_UA } from "../utils/format";
import type { ConnectionStatus } from "../types";

interface Props {
  backendReachable: boolean;
  streamStatus: ConnectionStatus;
  clock: string;
  appVersion: string | null;
  /** Failure of settings persistence (default symbol/interval), if any. */
  settingsError?: string | null;
}

export function StatusBar({
  backendReachable,
  streamStatus,
  clock,
  appVersion,
  settingsError,
}: Props) {
  const backendOk = backendReachable;
  return (
    <header className="status-bar" role="banner">
      <span className="brand-mark" aria-hidden="true">
        <Activity size={15} strokeWidth={2.4} />
      </span>
      <span className="brand">CRYPTO AI SCALPER PRO</span>
      <span className="status-item">
        <span className={`status-dot ${backendOk ? "connected" : "disconnected"}`} />
        Backend: {backendOk ? "активний" : "недоступний"}
      </span>
      <span className="status-item">
        {/* When the backend is unreachable the last stream status is stale
            ("frozen") — never present it as current truth (AUD3-011). */}
        <span className={`status-dot ${backendOk ? streamStatus : "no_data"}`} />
        Binance: {backendOk ? (STATUS_LABEL_UA[streamStatus] ?? streamStatus) : "—"}
      </span>
      <span className="status-item num">Час (Kyiv): {clock}</span>
      <span className="status-item num">
        Версія: {appVersion ?? "—"}
      </span>
      {settingsError && (
        <span className="status-item" style={{ color: "var(--sell)" }} role="alert">
          ⚠ {settingsError}
        </span>
      )}
      <span
        className="status-item paper-chip"
        style={{ marginLeft: "auto" }}
      >
        Paper Trading
      </span>
    </header>
  );
}
