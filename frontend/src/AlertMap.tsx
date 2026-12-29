import "maplibre-gl/dist/maplibre-gl.css";
import { type Map as BasemapMap, type StyleSpecification, setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { type Ref, useCallback, useMemo, useState } from "react";
import Map, {
  AttributionControl,
  Layer,
  type LayerProps,
  type MapLayerMouseEvent,
  type MapRef,
  Source,
} from "react-map-gl/maplibre";
import { type AlertCollection, SEVERITIES, SEVERITY_COLORS } from "./alerts";
import type { ColorScheme } from "./colorScheme";

setWorkerUrl(workerUrl);

const BASEMAP_STYLES: Record<ColorScheme, string> = {
  light: "https://tiles.openfreemap.org/styles/positron",
  dark: "https://tiles.openfreemap.org/styles/dark",
};
const SELECTED_COLORS: Record<ColorScheme, string> = { light: "#14213d", dark: "#ffffff" };
const DARK_LABEL_PAINT = [["text-color", "#e6edf5"], ["text-halo-color", "#0c0c0c"]] as const;
const CONUS_BOUNDS: [number, number, number, number] = [-125, 24, -66.5, 49.5];
const FILL_LAYER = "alert-fill";

type FillLayer = Extract<LayerProps, { type: "fill" }>;
type LineLayer = Extract<LayerProps, { type: "line" }>;

const severeOnTop = [
  "match",
  ["get", "severity"],
  ...SEVERITIES.flatMap((severity, index) => [severity, SEVERITIES.length - index]),
  0,
];

function alertLayers(scheme: ColorScheme) {
  const colors = SEVERITY_COLORS[scheme];
  const severityColor = [
    "match",
    ["get", "severity"],
    ...SEVERITIES.flatMap((severity) => [severity, colors[severity]]),
    colors.Unknown,
  ];
  return {
    fill: {
      id: FILL_LAYER,
      type: "fill",
      layout: { "fill-sort-key": severeOnTop },
      paint: { "fill-color": severityColor, "fill-opacity": 0.45 },
    } as FillLayer,
    line: {
      id: "alert-line",
      type: "line",
      layout: { "line-sort-key": severeOnTop },
      paint: { "line-color": severityColor, "line-width": 1.2 },
    } as LineLayer,
    selected: {
      id: "alert-selected",
      type: "line",
      paint: { "line-color": SELECTED_COLORS[scheme], "line-width": 3 },
    } as LineLayer,
  };
}

function findLabelLayer(style: StyleSpecification | undefined): string | undefined {
  const basemap = style?.layers.filter((layer) => !("source" in layer && layer.source === "alerts")) ?? [];
  return basemap[basemap.findLastIndex(({ type }) => type !== "symbol") + 1]?.id;
}

// The dark basemap's own labels are dark gray, which is unreadable over alerts.
function brightenLabels(map: BasemapMap) {
  for (const { id, type } of map.getStyle()?.layers ?? []) {
    if (type !== "symbol") continue;
    for (const [property, color] of DARK_LABEL_PAINT) {
      if (map.getPaintProperty(id, property) !== color) map.setPaintProperty(id, property, color);
    }
  }
}

interface AlertMapProps {
  ref?: Ref<MapRef>;
  alerts: AlertCollection;
  selectedIds: string[];
  scheme: ColorScheme;
  onSelect: (ids: string[]) => void;
}

export function AlertMap({ ref, alerts, selectedIds, scheme, onSelect }: AlertMapProps) {
  const [labelLayer, setLabelLayer] = useState<string>();
  const [cursor, setCursor] = useState("grab");

  const layers = useMemo(() => alertLayers(scheme), [scheme]);
  const drawable = useMemo(
    () => ({ ...alerts, features: alerts.features.filter((feature) => feature.geometry) }),
    [alerts],
  );

  const selectAlertsAt = useCallback(
    (event: MapLayerMouseEvent) => {
      const ids = event.features?.map((feature) => String(feature.properties.id)) ?? [];
      onSelect([...new Set(ids)]);
    },
    [onSelect],
  );

  const prepareBasemap = ({ target }: { target: BasemapMap }) => {
    if (scheme === "dark") brightenLabels(target);
    setLabelLayer(findLabelLayer(target.getStyle()));
  };

  return (
    <Map
      ref={ref}
      initialViewState={{ bounds: CONUS_BOUNDS, fitBoundsOptions: { padding: 20 } }}
      mapStyle={BASEMAP_STYLES[scheme]}
      minZoom={2}
      maxZoom={12}
      dragRotate={false}
      attributionControl={false}
      interactiveLayerIds={[FILL_LAYER]}
      cursor={cursor}
      onMouseEnter={() => setCursor("pointer")}
      onMouseLeave={() => setCursor("grab")}
      onClick={selectAlertsAt}
      onStyleData={prepareBasemap}
    >
      <AttributionControl compact customAttribution="Alerts: National Weather Service" />
      <Source id="alerts" type="geojson" data={drawable as GeoJSON.FeatureCollection}>
        <Layer {...layers.fill} beforeId={labelLayer} />
        <Layer {...layers.line} beforeId={labelLayer} />
        <Layer
          {...layers.selected}
          beforeId={labelLayer}
          filter={["in", ["get", "id"], ["literal", selectedIds]]}
        />
      </Source>
    </Map>
  );
}
