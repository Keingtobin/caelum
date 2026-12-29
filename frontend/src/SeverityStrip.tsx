import { SEVERITIES, SEVERITY_COLORS, type Severity } from "./alerts";
import type { ColorScheme } from "./colorScheme";

interface SeverityStripProps {
  counts: Record<Severity, number> | null;
  hidden: ReadonlySet<Severity>;
  scheme: ColorScheme;
  onToggle: (severity: Severity) => void;
}

export function SeverityStrip({ counts, hidden, scheme, onToggle }: SeverityStripProps) {
  const sum = (severities: readonly Severity[]) =>
    counts ? severities.reduce((total, severity) => total + counts[severity], 0) : "–";
  const total = sum(SEVERITIES);
  const shown = sum(SEVERITIES.filter((severity) => !hidden.has(severity)));

  return (
    <div className="strip" role="group" aria-label="Severities shown on the map">
      <p className="total">
        <strong>{shown}</strong> {hidden.size > 0 ? `of ${total} alerts shown` : "active alerts"}
      </p>
      {SEVERITIES.map((severity) => {
        const isShown = !hidden.has(severity);
        return (
          <button
            key={severity}
            type="button"
            aria-pressed={isShown}
            style={isShown ? { borderTopColor: SEVERITY_COLORS[scheme][severity] } : undefined}
            onClick={() => onToggle(severity)}
          >
            <strong>{counts ? counts[severity] : "–"}</strong>
            <span className="name">{severity}</span>
            <span className="state">{isShown ? "Shown" : "Hidden"}</span>
          </button>
        );
      })}
    </div>
  );
}
