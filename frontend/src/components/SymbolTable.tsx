import type { PriceResponse, SymbolInfo } from "../types";
import {
  STATUS_LABEL_UA,
  formatAge,
  formatBps,
  formatPercent,
  formatPrice,
  formatVolume,
} from "../utils/format";

interface Props {
  symbols: SymbolInfo[];
  prices: Record<string, PriceResponse>;
  selected: string;
  onSelect: (symbol: string) => void;
}

export function SymbolTable({ symbols, prices, selected, onSelect }: Props) {
  return (
    <div className="card" style={{ gridColumn: "1 / -1" }}>
      <h2>Ринкові дані · Binance Spot</h2>
      <table className="symbol-table" data-testid="symbol-table">
        <thead>
          <tr>
            <th>Символ</th>
            <th>Ціна</th>
            <th>Bid</th>
            <th>Ask</th>
            <th>Спред</th>
            <th>Спред %</th>
            <th>bps</th>
            <th>Зміна 24h</th>
            <th>Обсяг 24h (quote)</th>
            <th>Дані</th>
            <th>Статус</th>
          </tr>
        </thead>
        <tbody>
          {symbols.map((info) => {
            const price = prices[info.symbol];
            const data = price?.data;
            const status = price?.status ?? info.status;
            const change = data?.price_change_percent_24h ?? null;
            const changeNum = change != null ? Number(change) : null;
            return (
              <tr
                key={info.symbol}
                className={selected === info.symbol ? "selected" : ""}
                onClick={() => onSelect(info.symbol)}
                aria-selected={selected === info.symbol}
              >
                <td className="symbol-name">
                  {info.base_asset}
                  <span className="quote">/{info.quote_asset}</span>
                </td>
                <td className="num">{formatPrice(data?.last, info.symbol)}</td>
                <td className="num">{formatPrice(data?.bid, info.symbol)}</td>
                <td className="num">{formatPrice(data?.ask, info.symbol)}</td>
                <td className="num">{formatPrice(data?.spread_absolute, info.symbol)}</td>
                <td className="num">{formatPercent(data?.spread_percent)}</td>
                <td className="num">{formatBps(data?.spread_bps)}</td>
                <td
                  className={`num ${
                    changeNum == null ? "" : changeNum >= 0 ? "change-pos" : "change-neg"
                  }`}
                >
                  {formatPercent(change, 2)}
                </td>
                <td className="num">{formatVolume(data?.quote_volume_24h)}</td>
                <td className="num">{formatAge(price?.freshness.age_seconds ?? info.age_seconds)}</td>
                <td>
                  <span className={`badge ${status}`}>{STATUS_LABEL_UA[status] ?? status}</span>
                </td>
              </tr>
            );
          })}
          {symbols.length === 0 && (
            <tr>
              <td colSpan={11} style={{ color: "var(--text-secondary)", textAlign: "center" }}>
                Немає даних — очікування відповіді backend
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
