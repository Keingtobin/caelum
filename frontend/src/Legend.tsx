import { SEVERITIES, SEVERITY_COLORS, type Severity } from "./alerts";

interface LegendProps {
  counts: Record<Severity, number>;
  hidden: ReadonlySet<Severity>;
  onToggle: (severity: Severity) => void;
}

export function Legend({ counts, hidden, onToggle }: LegendProps) {
  return (
    <fieldset className="legend">
      <legend>Severity</legend>
      {SEVERITIES.map((severity) => (
        <label key={severity}>
          <input
            type="checkbox"
            checked={!hidden.has(severity)}
            onChange={() => onToggle(severity)}
          />
          <span className="swatch" style={{ background: SEVERITY_COLORS[severity] }} />
          <span>{severity}</span>
          <span className="count">{counts[severity]}</span>
        </label>
      ))}
    </fieldset>
  );
}
