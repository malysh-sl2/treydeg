import type { PriceResponse } from "../types";
import {
  STATUS_LABEL_UA,
  formatAge,
  formatBps,
  formatPercent,
  formatPrice,
  formatTimeKyiv,
  formatVolume,
} from "../utils/format";

interface Props {
  symbol: string;
  price: PriceResponse | undefined;
  /** False when quotes are frozen (backend did not answer the last refresh)
   * — the status must not present stale data as connected (audit AUD-10). */
  fresh?: boolean;
}

export function PriceDetail({ symbol, price, fresh = true }: Props) {
  const data = price?.data;
  const status = fresh ? (price?.status ?? "no_data") : "no_data";
  return (
    <div className="card">
      <h2>Деталі · {symbol}</h2>
      <div className="detail-list">
        <div className="detail-row">
          <span className="label">Статус даних</span>
          <span className={`badge ${status}`}>
            {fresh ? (STATUS_LABEL_UA[status] ?? status) : "Зв'язку немає"}
          </span>
        </div>
        <div className="detail-row">
          <span className="label">Остання ціна</span>
          <span className="value">{formatPrice(data?.last, symbol)}</span>
        </div>
        <div className="detail-row">
          <span className="label">Bid</span>
          <span className="value">{formatPrice(data?.bid, symbol)}</span>
        </div>
        <div className="detail-row">
          <span className="label">Ask</span>
          <span className="value">{formatPrice(data?.ask, symbol)}</span>
        </div>
        <div className="detail-row">
          <span className="label">Спред</span>
          <span className="value">
            {formatPrice(data?.spread_absolute, symbol)} · {formatPercent(data?.spread_percent)}
          </span>
        </div>
        <div className="detail-row">
          <span className="label">Спред (bps)</span>
          <span className="value">{formatBps(data?.spread_bps)}</span>
        </div>
        <div className="detail-row">
          <span className="label">Зміна 24h</span>
          <span className="value">{formatPercent(data?.price_change_percent_24h, 2)}</span>
        </div>
        <div className="detail-row">
          <span className="label">Обсяг 24h</span>
          <span className="value">{formatVolume(data?.quote_volume_24h)}</span>
        </div>
        <div className="detail-row">
          <span className="label">Вік даних</span>
          <span className="value">
            {fresh ? formatAge(price?.freshness.age_seconds ?? null) : "—"}
          </span>
        </div>
        <div className="detail-row">
          <span className="label">Отримано (Kyiv)</span>
          <span className="value">{formatTimeKyiv(data?.received_at_utc ?? null)}</span>
        </div>
        {data?.inconsistent_quote && (
          <div className="detail-row" style={{ color: "var(--warning)" }}>
            <span className="label">Якість даних</span>
            <span className="value">Неконсистентний котирування (bid&gt;ask) — відхилено</span>
          </div>
        )}
        {!data && (
          <div className="detail-row" style={{ color: "var(--text-secondary)" }}>
            <span className="label">Дані</span>
            <span className="value">Немає даних</span>
          </div>
        )}
      </div>
    </div>
  );
}
