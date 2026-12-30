import { useCallback, useMemo, useRef, useState } from "react";
import type { MapRef } from "react-map-gl/maplibre";
import {
  type AlertCollection,
  type Selection,
  type Severity,
  countAlerts,
  countBySeverity,
  toSeverity,
} from "./alerts";
import { AlertMap } from "./AlertMap";
import { AlertPanel } from "./AlertPanel";
import { useColorScheme } from "./colorScheme";
import { SeverityStrip } from "./SeverityStrip";
import { DataWarning, UpdateStatus } from "./StatusBar";
import { useAlerts } from "./useAlerts";

const NO_ALERTS: AlertCollection = {
  type: "FeatureCollection",
  last_synced_at: null,
  features: [],
};

export function App() {
  const state = useAlerts();
  const scheme = useColorScheme();
  const map = useRef<MapRef>(null);
  const alerts = state.alerts ?? NO_ALERTS;
  const [hidden, setHidden] = useState<ReadonlySet<Severity>>(new Set());
  const [closeUp, setCloseUp] = useState(false);
  const [selecting, setSelecting] = useState(false);
  const [selection, setSelection] = useState<Selection | null>(null);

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
  const selectedIds = selection?.ids ?? [];
  const selected = alerts.features
    .map(({ properties }) => properties)
    .filter(({ id }) => selectedIds.includes(id));
  const listed = selection?.source === "offMap"
    ? selected
    : selected.filter(({ severity }) => !hidden.has(toSeverity(severity)));

  const toggle = useCallback((severity: Severity) => {
    setHidden((previous) => {
      const next = new Set(previous);
      if (!next.delete(severity)) next.add(severity);
      return next;
    });
  }, []);
  const selectOnMap = useCallback(
    (ids: string[], source: "point" | "area") => setSelection({ ids, source, filtered: hidden.size > 0 }),
    [hidden],
  );
  const clearSelection = useCallback(() => setSelection(null), []);
  const showUnmapped = () =>
    setSelection({
      ids: unmapped.map(({ properties }) => properties.id),
      source: "offMap",
      filtered: false,
    });

  return (
    <div className="dashboard">
      <header className="site-header">
        <h1>caelum</h1>
        <UpdateStatus {...state} />
        <p className="disclaimer">
          Not an official source. For safety decisions, use{" "}
          <a href="https://www.weather.gov">weather.gov</a>.
        </p>
      </header>
      <DataWarning {...state} />
      <SeverityStrip
        counts={state.alerts && countBySeverity(state.alerts)}
        hidden={hidden}
        scheme={scheme}
        onToggle={toggle}
      />
      <div className="workspace">
        <main>
          <AlertMap
            ref={map}
            alerts={visible}
            selectedIds={selectedIds}
            scheme={scheme}
            selecting={selecting}
            onSelect={selectOnMap}
            onCloseUpChange={setCloseUp}
          />
        </main>
        <aside aria-label="Map tools and alerts">
          <div className="map-tools" role="group" aria-label="Map tools">
            <div className="mode-switch" role="group" aria-label="Map mode">
              <button type="button" aria-pressed={!selecting} onClick={() => setSelecting(false)}>Move map</button>
              <button type="button" aria-pressed={selecting} onClick={() => setSelecting(true)}>Select area</button>
            </div>
            <span>Zoom</span>
            <button type="button" aria-label="Zoom out" onClick={() => map.current?.zoomOut()}>−</button>
            <button type="button" aria-label="Zoom in" onClick={() => map.current?.zoomIn()}>+</button>
          </div>
          {closeUp && (
            <p className="panel-note">
              Alert borders are approximate and can be off by about 1 km (0.6 mi). If you are near one,
              check <a href="https://www.weather.gov">weather.gov</a>.
            </p>
          )}
          {unmapped.length > 0 && (
            <p className="panel-note">
              {countAlerts(unmapped.length)} can’t be shown on the map.{" "}
              <button type="button" className="link" onClick={showUnmapped}>
                Read {unmapped.length === 1 ? "it" : "them"}
              </button>
            </p>
          )}
          <AlertPanel
            selection={selection}
            alerts={listed}
            hiddenCount={selected.length - listed.length}
            scheme={scheme}
            selecting={selecting}
            onClear={clearSelection}
          />
        </aside>
      </div>
    </div>
  );
}
