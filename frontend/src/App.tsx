import { useCallback, useMemo, useState } from "react";
import { type AlertCollection, type Severity, countBySeverity, toSeverity } from "./alerts";
import { AlertMap } from "./AlertMap";
import { AlertPanel } from "./AlertPanel";
import { Legend } from "./Legend";
import { StatusBar } from "./StatusBar";
import { useAlerts } from "./useAlerts";

const NO_ALERTS: AlertCollection = {
  type: "FeatureCollection",
  last_synced_at: null,
  features: [],
};

export function App() {
  const state = useAlerts();
  const alerts = state.alerts ?? NO_ALERTS;
  const [hidden, setHidden] = useState<ReadonlySet<Severity>>(new Set());
  const [selectedIds, setSelectedIds] = useState<string[]>([]);

  const visible = useMemo(
    () => ({
      ...alerts,
      features: alerts.features.filter(
        ({ properties }) => !hidden.has(toSeverity(properties.severity)),
      ),
    }),
    [alerts, hidden],
  );
  const selected = visible.features
    .map(({ properties }) => properties)
    .filter(({ id }) => selectedIds.includes(id));

  const toggle = useCallback((severity: Severity) => {
    setHidden((previous) => {
      const next = new Set(previous);
      if (!next.delete(severity)) next.add(severity);
      return next;
    });
  }, []);
  const clearSelection = useCallback(() => setSelectedIds([]), []);

  return (
    <>
      <main>
        <AlertMap alerts={visible} selectedIds={selectedIds} onSelect={setSelectedIds} />
      </main>
      <div className="overlay">
        <header className="title">
          <h1>Caelum</h1>
          <StatusBar {...state} />
        </header>
        <Legend counts={countBySeverity(alerts)} hidden={hidden} onToggle={toggle} />
      </div>
      {selected.length > 0 && <AlertPanel alerts={selected} onClose={clearSelection} />}
      <p className="disclaimer">
        Not an official source. For safety decisions, use{" "}
        <a href="https://www.weather.gov">weather.gov</a>.
      </p>
    </>
  );
}
