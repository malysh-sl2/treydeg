import type { SystemStatus } from "../types";
import { STATUS_LABEL_UA } from "../utils/format";

function formatBytes(bytes: number): string {
  const gb = bytes / 1024 ** 3;
  if (gb >= 1) return `${gb.toFixed(1)} ГБ`;
  return `${(bytes / 1024 ** 2).toFixed(0)} МБ`;
}

function Meter({ percent }: { percent: number | null }) {
  if (percent == null) return null;
  const cls = percent >= 90 ? "crit" : percent >= 75 ? "warn" : "";
  return (
    <div className={`meter ${cls}`}>
      <div style={{ width: `${Math.min(100, percent)}%` }} />
    </div>
  );
}

interface Props {
  system: SystemStatus | null;
}

export function SystemPanel({ system }: Props) {
  const stream = system?.market_stream;
  return (
    <div className="card">
      <h2>Система</h2>
      <div className="sys-grid">
        <div className="sys-item">
          <div className="sys-label">CPU</div>
          <div className="sys-value">{system ? `${system.cpu.percent ?? "—"}%` : "—"}</div>
          <Meter percent={system?.cpu.percent ?? null} />
        </div>
        <div className="sys-item">
          <div className="sys-label">RAM</div>
          <div className="sys-value">{system ? `${system.ram.percent}%` : "—"}</div>
          <Meter percent={system?.ram.percent ?? null} />
        </div>
        <div className="sys-item">
          <div className="sys-label">Диск (вільно)</div>
          <div className="sys-value">{system ? formatBytes(system.disk.free_bytes) : "—"}</div>
          <Meter percent={system?.disk.percent ?? null} />
        </div>
        <div className="sys-item">
          <div className="sys-label">GPU / VRAM</div>
          <div className="sys-value" style={{ fontSize: 12 }}>
            {system ? (system.gpu.available ? "доступний" : "не вимірюється") : "—"}
          </div>
        </div>
        <div className="sys-item">
          <div className="sys-label">Binance-потік</div>
          <div className="sys-value" style={{ fontSize: 13 }}>
            {stream ? (STATUS_LABEL_UA[stream.status] ?? stream.status) : "—"}
          </div>
        </div>
        <div className="sys-item">
          <div className="sys-label">Цикли (успішні/усього)</div>
          <div className="sys-value" style={{ fontSize: 13 }}>
            {stream ? `${stream.successful_cycles}/${stream.cycles}` : "—"}
          </div>
        </div>
        <div className="sys-item">
          <div className="sys-label">Затримка API</div>
          <div className="sys-value" style={{ fontSize: 13 }}>
            {/* Label the endpoint the latency belongs to (audit AUD-15). */}
            {stream?.api_latency_ms != null
              ? `${stream.api_latency_ms} мс${stream.api_latency_endpoint ? ` (${stream.api_latency_endpoint})` : ""}`
              : "—"}
          </div>
        </div>
        <div className="sys-item">
          <div className="sys-label">Перепідключення</div>
          <div className="sys-value" style={{ fontSize: 13 }}>
            {stream ? stream.reconnects : "—"}
          </div>
        </div>
        <div className="sys-item">
          <div className="sys-label">Відхилені котирування</div>
          <div className="sys-value" style={{ fontSize: 13 }}>
            {stream ? stream.rejected_quotes : "—"}
          </div>
        </div>
      </div>
      {stream?.last_error && (
        <div className="mono-muted" style={{ marginTop: 8 }}>
          Остання помилка: {stream.last_error}
        </div>
      )}
    </div>
  );
}
