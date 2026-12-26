import { describeAge, isStale } from "./alerts";
import type { AlertsState } from "./useAlerts";

export function StatusBar({ alerts, failed, now }: AlertsState) {
  if (!alerts) {
    return failed ? (
      <p className="status warning" role="alert">Alerts could not be loaded. Trying again shortly.</p>
    ) : (
      <p className="status" role="status">Loading alerts…</p>
    );
  }

  const updated = alerts.last_synced_at ? describeAge(alerts.last_synced_at, now) : "never";
  if (failed || isStale(alerts.last_synced_at, now)) {
    return (
      <p className="status warning" role="alert">
        This map may be out of date. Last updated {updated}. Check{" "}
        <a href="https://www.weather.gov">weather.gov</a>.
      </p>
    );
  }
  return (
    <p className="status" role="status">
      {alerts.features.length} active alerts · updated {updated}
    </p>
  );
}
