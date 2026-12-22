import { useEffect, useState } from "react";
import { StatusBar } from "./components/StatusBar";
import { VirtualBanner } from "./components/VirtualBanner";
import { SymbolTable } from "./components/SymbolTable";
import { PriceChart } from "./components/PriceChart";
import { PriceDetail } from "./components/PriceDetail";
import { SystemPanel } from "./components/SystemPanel";
import { overallStatus, useAppStore } from "./store";

function useClock(): string {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const id = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(id);
  }, []);
  return now.toLocaleTimeString("uk-UA", {
    timeZone: "Europe/Kyiv",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
  });
}

export default function App() {
  const {
    symbols,
    prices,
    system,
    selectedSymbol,
    interval,
    backendReachable,
    pricesFresh,
    settingsSaveError,
    error,
    refreshSymbols,
    refreshPrices,
    refreshSystem,
    loadSettings,
    selectSymbol,
    setInterval: setIntervalValue,
  } = useAppStore();
  const clock = useClock();

  // Initial load
  useEffect(() => {
    void loadSettings();
    void refreshSymbols();
    void refreshSystem();
  }, [loadSettings, refreshSymbols, refreshSystem]);

  // Polling: prices every 3s, system every 5s (UI throttling, spec section 58)
  useEffect(() => {
    const priceTimer = window.setInterval(() => void refreshPrices(), 3000);
    const sysTimer = window.setInterval(() => void refreshSystem(), 5000);
    void refreshPrices();
    return () => {
      window.clearInterval(priceTimer);
      window.clearInterval(sysTimer);
    };
  }, [refreshPrices, refreshSystem]);

  const selectedPrice = prices[selectedSymbol];
  const streamStatus = overallStatus(system);

  const handleIntervalChange = (tf: string) => {
    // The store persists default_interval and surfaces PUT failures in
    // settingsSaveError (round-4 audit AUD-16).
    setIntervalValue(tf);
  };

  return (
    <div className="app-shell">
      <StatusBar
        backendReachable={backendReachable}
        streamStatus={streamStatus}
        clock={clock}
        appVersion={system?.app_version ?? null}
        settingsError={settingsSaveError}
      />
      <VirtualBanner />
      <main className="main-content">
        <SymbolTable
          symbols={symbols}
          prices={prices}
          selected={selectedSymbol}
          onSelect={selectSymbol}
          fresh={pricesFresh}
        />
        <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
          <PriceDetail symbol={selectedSymbol} price={selectedPrice} fresh={pricesFresh} />
          <SystemPanel system={system} />
        </div>
        <PriceChart
          symbol={selectedSymbol}
          interval={interval}
          onIntervalChange={handleIntervalChange}
        />
        {error && (
          <div className="placeholder-note" style={{ color: "var(--sell)" }}>
            Помилка: {error}
          </div>
        )}
        <div className="placeholder-note">
          Етапи 03+ (гаманець, паперова торгівля, ризик-менеджмент, ШІ) — У РОЗРОБЦІ. Статистична
          перевага не досліджена.
        </div>
        <div className="footer-meta">
          <span>Дані: Binance Spot (публічні) · UTC · UI: Europe/Kyiv</span>
          <span>Оновлення цін: 3 с · Система: 5 с</span>
          <span>Живі дані Binance у поточному середовищі: UNVERIFIED (див. KNOWN_ISSUES KI-01)</span>
        </div>
      </main>
    </div>
  );
}
