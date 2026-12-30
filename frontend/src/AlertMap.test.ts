import type { LayerSpecification, Map as BasemapMap } from "maplibre-gl";
import { expect, it, vi } from "vitest";
import { raiseStreetNames } from "./AlertMap";

vi.mock("maplibre-gl", () => ({ setWorkerUrl: vi.fn() }));
vi.mock("react-map-gl/maplibre", () => ({}));

function layer(id: string, type: string, sourceLayer: string, source = "basemap") {
  return { id, type, source, "source-layer": sourceLayer } as LayerSpecification;
}

function fakeMap(layers: LayerSpecification[]) {
  const moveLayer = vi.fn((id: string, beforeId?: string) => {
    const moved = layers.splice(layers.findIndex((each) => each.id === id), 1);
    const target = layers.findIndex((each) => each.id === beforeId);
    layers.splice(target === -1 ? layers.length : target, 0, ...moved);
  });
  const map = { getStyle: () => ({ layers: [...layers] }), moveLayer };
  return { map: map as unknown as BasemapMap, moveLayer, order: () => layers.map(({ id }) => id) };
}

it("moves street names above the borders, keeping their order and place names on top", () => {
  const { map, order } = fakeMap([
    layer("road", "line", "transportation"),
    layer("minor-street", "symbol", "transportation_name"),
    layer("major-street", "symbol", "transportation_name"),
    layer("border", "line", "boundary"),
    layer("alert-fill", "fill", "", "alerts"),
    layer("city", "symbol", "place"),
  ]);

  raiseStreetNames(map);

  expect(order()).toEqual(["road", "border", "alert-fill", "minor-street", "major-street", "city"]);
});

it("moves nothing when street names are already above the borders", () => {
  const { map, moveLayer } = fakeMap([
    layer("border", "line", "boundary"),
    layer("street", "symbol", "transportation_name"),
    layer("city", "symbol", "place"),
  ]);

  raiseStreetNames(map);

  expect(moveLayer).not.toHaveBeenCalled();
});
