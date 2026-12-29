import { describeAge, isStale } from "./alerts";
import type { AlertsState } from "./useAlerts";

function lastUpdated({ alerts, now }: AlertsState): string {
  return alerts?.last_synced_at ? describeAge(alerts.last_synced_at, now) : "never";
}

export function UpdateStatus(state: AlertsState) {
  if (!state.alerts && state.failed) return null;
  return (
    <p className="status" role="status">
      {state.alerts ? `updated ${lastUpdated(state)}` : "Loading alerts…"}
    </p>
  );
}

export function DataWarning(state: AlertsState) {
  const { alerts, failed, now } = state;
  if (!alerts) {
    return failed ? (
      <p className="warning" role="alert">Alerts could not be loaded. Trying again shortly.</p>
    ) : null;
  }
  if (!failed && !isStale(alerts.last_synced_at, now)) return null;
  return (
    <p className="warning" role="alert">
      This map may be out of date. Last updated {lastUpdated(state)}. Check{" "}
      <a href="https://www.weather.gov">weather.gov</a>.
    </p>
  );
}
