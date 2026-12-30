import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ComponentProps } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { AlertMap } from "./AlertMap";
import { App } from "./App";

vi.mock("./AlertMap", () => ({
  AlertMap: ({ alerts, onSelect, onCloseUpChange, selecting }: ComponentProps<typeof AlertMap>) => (
    <>
      <button type="button" onClick={() => onSelect(alerts.features.map(({ properties }) => properties.id), "point")}>
        map with {alerts.features.length} alerts
      </button>
      <button type="button" onClick={() => onSelect(alerts.features.map(({ properties }) => properties.id), "area")}>
        box with {alerts.features.length} alerts
      </button>
      <button type="button" onClick={() => onSelect([], "area")}>empty box</button>
      <span>{selecting ? "selecting" : "moving"}</span>
      <button type="button" onClick={() => onCloseUpChange(true)}>move close</button>
      <button type="button" onClick={() => onCloseUpChange(false)}>move away</button>
    </>
  ),
}));

function alert(id: string, severity: string, description = "Details") {
  return {
    type: "Feature" as const,
    geometry: { type: "Point" as const, coordinates: [-90, 31] } as { type: "Point"; coordinates: number[] } | null,
    properties: {
      id, severity, description,
      event: `${severity} event`, headline: null, instruction: null, area_desc: "Somewhere",
      sender_name: "NWS Test", urgency: "Expected", certainty: "Likely",
      sent: "2026-12-26T10:00:00Z", onset: null, expires: "2026-12-27T10:00:00Z", ends: null,
    },
  };
}

function shapeless(id: string, severity: string) {
  return { ...alert(id, severity), geometry: null };
}

function serve(lastSyncedAt: string | null, ...features: ReturnType<typeof alert>[]) {
  const body = { type: "FeatureCollection", last_synced_at: lastSyncedAt, features };
  vi.mocked(fetch).mockImplementation(async () => new Response(JSON.stringify(body)));
}

beforeEach(() => vi.stubGlobal("fetch", vi.fn()));
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("App", () => {
  it("shows how many alerts are active", async () => {
    serve(new Date().toISOString(), alert("a", "Severe"), alert("b", "Minor"));
    render(<App />);
    expect(await screen.findByText("updated just now")).toBeInTheDocument();
    expect(screen.getByText("active alerts")).toHaveTextContent("2 active alerts");
    expect(screen.getByRole("button", { name: /Severe/ })).toHaveTextContent("1");
  });

  it("warns when the data is old", async () => {
    serve(new Date(Date.now() - 20 * 60_000).toISOString(), alert("a", "Severe"));
    render(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Last updated 20 min ago");
  });

  it("says so when alerts cannot be loaded", async () => {
    vi.mocked(fetch).mockResolvedValue(new Response("", { status: 502 }));
    render(<App />);
    expect(await screen.findByRole("alert")).toHaveTextContent("could not be loaded");
  });

  it("keeps showing alerts, with a warning, when a refresh fails", async () => {
    vi.useFakeTimers();
    serve(new Date().toISOString(), alert("a", "Severe"));
    render(<App />);
    await act(() => vi.advanceTimersByTimeAsync(0));

    vi.mocked(fetch).mockRejectedValue(new TypeError("offline"));
    await act(() => vi.advanceTimersByTimeAsync(60_000));

    expect(screen.getByText("map with 1 alerts")).toBeInTheDocument();
    expect(screen.getByRole("alert")).toHaveTextContent("may be out of date");
  });

  it("hides a severity when it is switched off", async () => {
    serve(new Date().toISOString(), alert("a", "Severe"), alert("b", "Minor"));
    render(<App />);
    await screen.findByText("map with 2 alerts");
    const minor = screen.getByRole("button", { name: /Minor/ });
    expect(minor).toHaveAttribute("aria-pressed", "true");

    await userEvent.click(minor);

    expect(minor).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText("map with 1 alerts")).toBeInTheDocument();
    expect(screen.getByText("of 2 alerts shown")).toHaveTextContent("1 of 2 alerts shown");
  });

  it("lists selected alerts, most severe first, and clears them with Escape", async () => {
    serve(new Date().toISOString(), alert("a", "Minor"), alert("b", "Extreme"));
    render(<App />);
    await userEvent.click(await screen.findByText("map with 2 alerts"));

    expect(screen.getByRole("heading", { name: "2 alerts here" })).toHaveFocus();
    expect(screen.getAllByText(/ event$/).map((node) => node.textContent)).toEqual(["Extreme event", "Minor event"]);

    await userEvent.keyboard("{Escape}");
    expect(screen.queryByText("2 alerts here")).not.toBeInTheDocument();
  });

  it("says how many selected alerts the filter hides, without moving focus", async () => {
    serve(new Date().toISOString(), alert("a", "Minor"), alert("b", "Extreme"));
    render(<App />);
    await userEvent.click(await screen.findByText("map with 2 alerts"));
    const extreme = screen.getByRole("button", { name: /Extreme/ });

    await userEvent.click(extreme);

    expect(screen.getByRole("heading", { name: "2 alerts here" })).toBeInTheDocument();
    expect(screen.queryByText("Extreme event")).not.toBeInTheDocument();
    expect(screen.getByText("1 alert hidden by the severity filter.")).toBeInTheDocument();
    expect(extreme).toHaveFocus();
  });

  it("does not claim there are zero alerts before they load", () => {
    vi.mocked(fetch).mockReturnValue(new Promise(() => {}));
    render(<App />);

    expect(screen.getByRole("status")).toHaveTextContent("Loading alerts");
    expect(screen.getByRole("button", { name: /Severe/ })).toHaveTextContent("–");
    expect(screen.queryByText("0")).not.toBeInTheDocument();
  });

  it("says nothing about the map when every alert has a shape", async () => {
    serve(new Date().toISOString(), alert("a", "Severe"));
    render(<App />);
    await screen.findByText("map with 1 alerts");

    expect(screen.queryByText(/shown on the map/)).not.toBeInTheDocument();
  });

  it("lists the alerts that have no shape", async () => {
    serve(new Date().toISOString(), alert("a", "Severe"), shapeless("b", "Minor"), shapeless("c", "Extreme"));
    render(<App />);
    expect(await screen.findByText(/2 alerts can’t be shown on the map/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Read them" }));

    expect(screen.getByRole("heading", { name: "2 alerts not on the map" })).toHaveFocus();
    expect(screen.getAllByText(/ event$/).map((node) => node.textContent)).toEqual(["Extreme event", "Minor event"]);

    await userEvent.keyboard("{Escape}");
    expect(screen.queryByRole("heading", { name: /not on the map/ })).not.toBeInTheDocument();
  });

  it("counts alerts with no shape even when their severity is switched off", async () => {
    serve(new Date().toISOString(), shapeless("a", "Minor"));
    render(<App />);
    await userEvent.click(await screen.findByRole("button", { name: /Minor/ }));

    expect(screen.getByText(/1 alert can’t be shown on the map/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Read it" }));
    expect(screen.getByRole("heading", { name: "1 alert not on the map" })).toBeInTheDocument();
  });

  it("says borders are approximate only while the map is close up", async () => {
    serve(new Date().toISOString(), alert("a", "Severe"));
    render(<App />);
    expect(screen.queryByText(/borders are approximate/)).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "move close" }));
    expect(screen.getByText(/borders are approximate/)).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "move away" }));
    expect(screen.queryByText(/borders are approximate/)).not.toBeInTheDocument();
  });

  it("shows alert text as text, never as HTML", async () => {
    serve(new Date().toISOString(), alert("a", "Severe", "<img src=x onerror=alert(1)>"));
    const { container } = render(<App />);
    await userEvent.click(await screen.findByText("map with 1 alerts"));

    expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
    expect(container.querySelector("img")).toBeNull();
  });

  it("switches between moving the map and selecting an area", async () => {
    serve(new Date().toISOString(), alert("a", "Severe"));
    render(<App />);
    const move = screen.getByRole("button", { name: "Move map" });
    const select = screen.getByRole("button", { name: "Select area" });
    expect(move).toHaveAttribute("aria-pressed", "true");
    expect(select).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText("moving")).toBeInTheDocument();

    await userEvent.click(select);
    expect(select).toHaveAttribute("aria-pressed", "true");
    expect(move).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText("selecting")).toBeInTheDocument();

    await userEvent.click(move);
    expect(move).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("moving")).toBeInTheDocument();
  });

  it("asks for a box while selecting, until something is selected", async () => {
    serve(new Date().toISOString(), alert("a", "Severe"));
    render(<App />);
    expect(screen.getByText("Click the map to see the alerts at that spot.")).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Select area" }));

    expect(screen.getByText("Drag a box on the map to see the alerts in that area.")).toBeInTheDocument();
  });

  it("lists the alerts in a dragged area, most severe first", async () => {
    serve(new Date().toISOString(), alert("a", "Minor"), alert("b", "Extreme"));
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: "Select area" }));
    await userEvent.click(await screen.findByText("box with 2 alerts"));

    expect(screen.getByRole("heading", { name: "2 alerts in this area" })).toHaveFocus();
    expect(screen.getAllByText(/ event$/).map((node) => node.textContent)).toEqual(["Extreme event", "Minor event"]);
  });

  it("says so when a dragged area touches no alerts, and keeps Clear", async () => {
    serve(new Date().toISOString(), alert("a", "Severe"));
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: "Select area" }));
    await userEvent.click(screen.getByRole("button", { name: "empty box" }));

    expect(screen.getByRole("heading", { name: "0 alerts in this area" })).toHaveFocus();
    expect(screen.getByRole("button", { name: "Clear" })).toBeInTheDocument();
    expect(screen.queryByText(/Click the map/)).not.toBeInTheDocument();
  });

  it("counts the alerts in an area that the severity filter hides", async () => {
    serve(new Date().toISOString(), alert("a", "Minor"), alert("b", "Extreme"));
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: "Select area" }));
    await userEvent.click(await screen.findByText("box with 2 alerts"));

    await userEvent.click(screen.getByRole("button", { name: /Extreme/ }));

    expect(screen.getByRole("heading", { name: "2 alerts in this area" })).toBeInTheDocument();
    expect(screen.queryByText("Extreme event")).not.toBeInTheDocument();
    expect(screen.getByText("1 alert hidden by the severity filter.")).toBeInTheDocument();
  });

  it("says when an area was drawn with a severity switched off, even after it is back on", async () => {
    serve(new Date().toISOString(), alert("a", "Severe"));
    render(<App />);
    await screen.findByText("map with 1 alerts");
    await userEvent.click(screen.getByRole("button", { name: "empty box" }));
    expect(screen.queryByText(/were left out of this area/)).not.toBeInTheDocument();

    const severe = screen.getByRole("button", { name: /Severe/ });
    await userEvent.click(severe);
    await userEvent.click(screen.getByRole("button", { name: "empty box" }));
    expect(screen.getByText(/were left out of this area/)).toBeInTheDocument();

    await userEvent.click(severe);
    expect(screen.getByText(/were left out of this area/)).toBeInTheDocument();
  });

  it("clears an area selection back to nothing selected, keeping the mode", async () => {
    serve(new Date().toISOString(), alert("a", "Severe"));
    render(<App />);
    await userEvent.click(screen.getByRole("button", { name: "Select area" }));
    await userEvent.click(await screen.findByText("box with 1 alerts"));
    expect(screen.getByRole("heading", { name: "1 alert in this area" })).toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: "Clear" }));

    expect(screen.queryByRole("heading", { name: /in this area/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Clear" })).not.toBeInTheDocument();
    expect(screen.getByText("Drag a box on the map to see the alerts in that area.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Select area" })).toHaveAttribute("aria-pressed", "true");
  });
});
