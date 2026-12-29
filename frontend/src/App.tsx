import { useCallback, useMemo, useState } from "react";
import { type AlertCollection, type Severity, countAlerts, countBySeverity, toSeverity } from "./alerts";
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
  const [selection, setSelection] = useState({ ids: [] as string[], offMap: false });

  const visible = useMemo(
    () => ({
      ...alerts,
      features: alerts.features.filter(
        ({ properties }) => !hidden.has(toSeverity(properties.severity)),
      ),
    }),
    [alerts, hidden],
  );
  const unmapped = alerts.features.filter(({ geometry }) => !geometry);
  const selected = (selection.offMap ? unmapped : visible.features)
    .map(({ properties }) => properties)
    .filter(({ id }) => selection.ids.includes(id));

  const toggle = useCallback((severity: Severity) => {
    setHidden((previous) => {
      const next = new Set(previous);
      if (!next.delete(severity)) next.add(severity);
      return next;
    });
  }, []);
  const selectOnMap = useCallback((ids: string[]) => setSelection({ ids, offMap: false }), []);
  const clearSelection = useCallback(() => selectOnMap([]), [selectOnMap]);
  const showUnmapped = () =>
    setSelection({ ids: unmapped.map(({ properties }) => properties.id), offMap: true });

  return (
    <>
      <main>
        <AlertMap alerts={visible} selectedIds={selection.ids} onSelect={selectOnMap} />
      </main>
      <div className="overlay">
        <header className="title">
          <h1>Caelum</h1>
          <StatusBar {...state} />
          {unmapped.length > 0 && (
            <p className="unmapped">
              {countAlerts(unmapped.length)} can’t be shown on the map.{" "}
              <button type="button" onClick={showUnmapped}>
                Read {unmapped.length === 1 ? "it" : "them"}
              </button>
            </p>
          )}
        </header>
        <Legend counts={countBySeverity(alerts)} hidden={hidden} onToggle={toggle} />
      </div>
      {selected.length > 0 && (
        <AlertPanel
          title={`${countAlerts(selected.length)} ${selection.offMap ? "not on the map" : "here"}`}
          alerts={selected}
          onClose={clearSelection}
        />
      )}
      <p className="disclaimer">
        Not an official source. For safety decisions, use{" "}
        <a href="https://www.weather.gov">weather.gov</a>.
      </p>
    </>
  );
}
