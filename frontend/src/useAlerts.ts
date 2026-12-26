import { useEffect, useState } from "react";
import { type AlertCollection, fetchAlerts } from "./alerts";

const REFRESH_MILLISECONDS = 60_000;

export interface AlertsState {
  alerts: AlertCollection | null;
  failed: boolean;
  now: Date;
}

export function useAlerts(): AlertsState {
  const [state, setState] = useState<AlertsState>({ alerts: null, failed: false, now: new Date() });

  useEffect(() => {
    const abort = new AbortController();

    async function refresh() {
      try {
        const alerts = await fetchAlerts(abort.signal);
        setState({ alerts, failed: false, now: new Date() });
      } catch {
        if (abort.signal.aborted) return;
        setState((previous) => ({ ...previous, failed: true, now: new Date() }));
      }
    }

    void refresh();
    const timer = setInterval(() => void refresh(), REFRESH_MILLISECONDS);
    return () => {
      abort.abort();
      clearInterval(timer);
    };
  }, []);

  return state;
}
