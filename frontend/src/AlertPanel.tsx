import { useEffect, useRef } from "react";
import { type AlertProperties, SEVERITY_COLORS, bySeverity, formatTime, toSeverity, unwrapLines } from "./alerts";

interface AlertPanelProps {
  alerts: AlertProperties[];
  onClose: () => void;
}

function AlertDetails({ alert, open }: { alert: AlertProperties; open: boolean }) {
  const severity = toSeverity(alert.severity);
  return (
    <details open={open} style={{ borderLeftColor: SEVERITY_COLORS[severity] }}>
      <summary>
        <strong>{alert.event}</strong>
        <span>{severity} · until {formatTime(alert.ends ?? alert.expires)}</span>
      </summary>
      {alert.headline && <p className="headline">{alert.headline}</p>}
      <p className="area">{alert.area_desc}</p>
      {alert.description && <p className="nws-text">{unwrapLines(alert.description)}</p>}
      {alert.instruction && (
        <>
          <h3>What to do</h3>
          <p className="nws-text">{unwrapLines(alert.instruction)}</p>
        </>
      )}
      <p className="source">Issued {formatTime(alert.sent)} by {alert.sender_name}</p>
    </details>
  );
}

export function AlertPanel({ alerts, onClose }: AlertPanelProps) {
  const heading = useRef<HTMLHeadingElement>(null);
  const sorted = alerts.toSorted(bySeverity);
  const key = sorted.map((alert) => alert.id).join();

  useEffect(() => heading.current?.focus(), [key]);

  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => event.key === "Escape" && onClose();
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, [onClose]);

  return (
    <aside className="panel" aria-labelledby="panel-heading">
      <header>
        <h2 id="panel-heading" ref={heading} tabIndex={-1}>
          {alerts.length === 1 ? "1 alert here" : `${alerts.length} alerts here`}
        </h2>
        <button type="button" onClick={onClose} aria-label="Close alert details">×</button>
      </header>
      <div className="panel-body">
        {sorted.map((alert) => (
          <AlertDetails key={alert.id} alert={alert} open={alerts.length === 1} />
        ))}
      </div>
    </aside>
  );
}
