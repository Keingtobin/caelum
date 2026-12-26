import { describe, expect, it } from "vitest";
import { type AlertProperties, bySeverity, describeAge, isStale, toSeverity, unwrapLines } from "./alerts";

const NOW = new Date("2026-12-26T12:00:00Z");
const minutesAgo = (minutes: number) => new Date(NOW.getTime() - minutes * 60_000).toISOString();

describe("isStale", () => {
  it("accepts recent data", () => expect(isStale(minutesAgo(4), NOW)).toBe(false));
  it("flags data that is five minutes old", () => expect(isStale(minutesAgo(5), NOW)).toBe(true));
  it("flags data that was never synced", () => expect(isStale(null, NOW)).toBe(true));
});

describe("describeAge", () => {
  it.each([
    [0, "just now"],
    [-3, "just now"],
    [3, "3 min ago"],
    [60, "1 hr ago"],
    [60 * 72, "3 days ago"],
  ])("describes %i minutes", (minutes, text) => {
    expect(describeAge(minutesAgo(minutes), NOW)).toBe(text);
  });
});

describe("severity", () => {
  it("treats unexpected values as Unknown", () => expect(toSeverity("Catastrophic")).toBe("Unknown"));

  it("sorts the most severe first", () => {
    const alerts = ["Minor", "odd", "Extreme"].map((severity) => ({ severity }) as AlertProperties);
    expect(alerts.toSorted(bySeverity).map(({ severity }) => severity)).toEqual(["Extreme", "Minor", "odd"]);
  });
});

describe("unwrapLines", () => {
  it("joins lines NWS broke at a fixed width, but keeps paragraphs and bullets", () => {
    const text = "* WHAT...Heavy snow of 7 or more\ninches possible.\n\n* WHERE...Vermont.\n- Roads\n- Bridges";
    expect(unwrapLines(text)).toBe(
      "* WHAT...Heavy snow of 7 or more inches possible.\n\n* WHERE...Vermont.\n- Roads\n- Bridges",
    );
  });
});
