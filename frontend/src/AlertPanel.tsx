import { useEffect, useRef } from "react";
import {
  type AlertProperties,
  SEVERITY_COLORS,
  type Selection,
  bySeverity,
  countAlerts,
  formatTime,
  toSeverity,
  unwrapLines,
} from "./alerts";
import type { ColorScheme } from "./colorScheme";

interface AlertPanelProps {
  selection: Selection | null;
  alerts: AlertProperties[];
  hiddenCount: number;
  scheme: ColorScheme;
  selecting: boolean;
  onClear: () => void;
}

const PLACE_LABELS: Record<Selection["source"], string> = {
  point: "here",
  area: "in this area",
  offMap: "not on the map",
};

function AlertDetails({ alert, open, scheme }: { alert: AlertProperties; open: boolean; scheme: ColorScheme }) {
  const severity = toSeverity(alert.severity);
  return (
    <details open={open}>
      <summary>
        <span className="swatch" style={{ background: SEVERITY_COLORS[scheme][severity] }} />
        <strong>{alert.event}</strong>
        <span className="muted">{severity}, until {formatTime(alert.ends ?? alert.expires)}</span>
      </summary>
      <div className="details-body">
        {alert.headline && <p className="headline">{alert.headline}</p>}
        <p className="muted">{alert.area_desc}</p>
        {alert.description && <p className="nws-text">{unwrapLines(alert.description)}</p>}
        {alert.instruction && (
          <>
            <h3>What to do</h3>
            <p className="nws-text">{unwrapLines(alert.instruction)}</p>
          </>
        )}
        <p className="muted">Issued {formatTime(alert.sent)} by {alert.sender_name}</p>
      </div>
    </details>
  );
}

export function AlertPanel({
  selection,
  alerts,
  hiddenCount,
  scheme,
  selecting,
  onClear,
}: AlertPanelProps) {
  const heading = useRef<HTMLHeadingElement>(null);
  const count = alerts.length + hiddenCount;

  useEffect(() => {
    if (selection && (selection.source === "area" || selection.ids.length > 0)) heading.current?.focus();
  }, [selection]);

  useEffect(() => {
    const clearOnEscape = (event: KeyboardEvent) => event.key === "Escape" && onClear();
    window.addEventListener("keydown", clearOnEscape);
    return () => window.removeEventListener("keydown", clearOnEscape);
  }, [onClear]);

  if (!selection || (count === 0 && selection.source !== "area")) {
    return (
      <section className="alerts" aria-labelledby="alerts-heading">
        <header className="bar">
          <h2 id="alerts-heading">Alerts</h2>
        </header>
        <p className="note">
          {selecting
            ? "Drag a box on the map to see the alerts in that area."
            : "Click the map to see the alerts at that spot."}
        </p>
      </section>
    );
  }

  return (
    <section className="alerts" aria-labelledby="alerts-heading">
      <header className="bar">
        <h2 id="alerts-heading" ref={heading} tabIndex={-1}>
          {countAlerts(count)} {PLACE_LABELS[selection.source]}
        </h2>
        <button type="button" className="link" onClick={onClear}>Clear</button>
      </header>
      <div className="alert-list">
        {selection.filtered && selection.source === "area" && (
          <p className="note">Alerts with a switched-off severity were left out of this area. Switch them on and draw the box again to include them.</p>
        )}
        {alerts.toSorted(bySeverity).map((alert) => (
          <AlertDetails key={alert.id} alert={alert} open={count === 1} scheme={scheme} />
        ))}
        {hiddenCount > 0 && (
          <p className="note">{countAlerts(hiddenCount)} hidden by the severity filter.</p>
        )}
      </div>
    </section>
  );
}
