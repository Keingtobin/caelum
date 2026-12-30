import type { FeatureCollection, Geometry } from "geojson";
import type { ColorScheme } from "./colorScheme";

export const SEVERITIES = ["Extreme", "Severe", "Moderate", "Minor", "Unknown"] as const;
export type Severity = (typeof SEVERITIES)[number];

export const SEVERITY_COLORS: Record<ColorScheme, Record<Severity, string>> = {
  light: {
    Extreme: "#7a0177",
    Severe: "#d7301f",
    Moderate: "#f08a24",
    Minor: "#e9c23f",
    Unknown: "#7b8794",
  },
  dark: {
    Extreme: "#e05adf",
    Severe: "#ff5b47",
    Moderate: "#ff9f3d",
    Minor: "#f0d04f",
    Unknown: "#94a1b0",
  },
};

export interface AlertProperties {
  id: string;
  event: string;
  headline: string | null;
  description: string | null;
  instruction: string | null;
  area_desc: string;
  sender_name: string;
  severity: string;
  urgency: string;
  certainty: string;
  sent: string;
  onset: string | null;
  expires: string;
  ends: string | null;
}

export interface AlertCollection extends FeatureCollection<Geometry | null, AlertProperties> {
  last_synced_at: string | null;
}

export interface Selection {
  ids: string[];
  source: "point" | "area" | "offMap";
  filtered: boolean;
}

const STALE_AFTER_MINUTES = 5;

export function toSeverity(value: string): Severity {
  return SEVERITIES.find((severity) => severity === value) ?? "Unknown";
}

export function bySeverity(a: AlertProperties, b: AlertProperties): number {
  return SEVERITIES.indexOf(toSeverity(a.severity)) - SEVERITIES.indexOf(toSeverity(b.severity));
}

export function countBySeverity(alerts: AlertCollection): Record<Severity, number> {
  const counts = { Extreme: 0, Severe: 0, Moderate: 0, Minor: 0, Unknown: 0 };
  for (const { properties } of alerts.features) counts[toSeverity(properties.severity)] += 1;
  return counts;
}

export function countAlerts(count: number): string {
  return count === 1 ? "1 alert" : `${count} alerts`;
}

export function minutesSince(time: string, now: Date): number {
  return Math.max(0, Math.floor((now.getTime() - new Date(time).getTime()) / 60_000));
}

export function isStale(lastSyncedAt: string | null, now: Date): boolean {
  return lastSyncedAt === null || minutesSince(lastSyncedAt, now) >= STALE_AFTER_MINUTES;
}

export function describeAge(time: string, now: Date): string {
  const minutes = minutesSince(time, now);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.floor(minutes / 60);
  return hours < 48 ? `${hours} hr ago` : `${Math.floor(hours / 24)} days ago`;
}

export function formatTime(time: string): string {
  return new Date(time).toLocaleString(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
    timeZoneName: "short",
  });
}

export function unwrapLines(text: string): string {
  return text.replace(/(\S)\n(?=[^\s*.-])/g, "$1 ");
}

export async function fetchAlerts(signal: AbortSignal): Promise<AlertCollection> {
  const response = await fetch("/api/alerts", { signal });
  if (!response.ok) throw new Error(`The server answered with status ${response.status}`);
  return response.json();
}
