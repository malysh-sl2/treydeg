import { STATUS_LABEL_UA } from "../utils/format";
import type { ConnectionStatus } from "../types";

interface Props {
  backendReachable: boolean;
  streamStatus: ConnectionStatus;
  clock: string;
  appVersion: string | null;
}

export function StatusBar({ backendReachable, streamStatus, clock, appVersion }: Props) {
  const backendOk = backendReachable;
  return (
    <header className="status-bar" role="banner">
      <span className="brand">CRYPTO AI SCALPER PRO</span>
      <span className="status-item">
        <span className={`status-dot ${backendOk ? "connected" : "disconnected"}`} />
        Backend: {backendOk ? "активний" : "недоступний"}
      </span>
      <span className="status-item">
        <span className={`status-dot ${streamStatus}`} />
        Binance: {STATUS_LABEL_UA[streamStatus] ?? streamStatus}
      </span>
      <span className="status-item num">Час (Kyiv): {clock}</span>
      <span className="status-item num">
        Версія: {appVersion ?? "—"}
      </span>
      <span className="status-item" style={{ marginLeft: "auto", color: "var(--warning)" }}>
        Paper Trading
      </span>
    </header>
  );
}
