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
  useMap,
} from "react-map-gl/maplibre";
import { type AlertCollection, SEVERITIES, SEVERITY_COLORS } from "./alerts";
import type { ColorScheme } from "./colorScheme";
import { type Corner, SelectionBox } from "./SelectionBox";

setWorkerUrl(workerUrl);

const BASEMAP_STYLES: Record<ColorScheme, string> = {
  light: "https://tiles.openfreemap.org/styles/positron",
  dark: "https://tiles.openfreemap.org/styles/dark",
};
const SELECTED_COLORS: Record<ColorScheme, string> = { light: "#14213d", dark: "#ffffff" };
const DARK_LABEL_PAINT = [["text-color", "#e6edf5"], ["text-halo-color", "#0c0c0c"]] as const;
const CONUS_BOUNDS: [number, number, number, number] = [-125, 24, -66.5, 49.5];
const CLOSE_UP_ZOOM = 10;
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

// The dark basemap draws borders above its street names, which would leave the names under the alerts.
export function raiseStreetNames(map: BasemapMap) {
  const style = map.getStyle();
  const labelLayer = findLabelLayer(style);
  for (const layer of style?.layers ?? []) {
    if (layer.id === labelLayer) return;
    if (layer.type === "symbol" && layer["source-layer"] === "transportation_name") {
      map.moveLayer(layer.id, labelLayer);
    }
  }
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

function AreaSelection({ onSelect }: { onSelect: (ids: string[]) => void }) {
  const { current: map } = useMap();

  const selectAlertsIn = (from: Corner, to: Corner) => {
    if (!map?.getLayer(FILL_LAYER)) return;
    const features = map.queryRenderedFeatures([from, to], { layers: [FILL_LAYER] });
    onSelect([...new Set(features.map((feature) => String(feature.properties.id)))]);
  };

  const pan = (dx: number, dy: number) => map?.panBy([-dx, -dy], { duration: 0 });
  const zoom = useCallback(
    (event: WheelEvent) => map?.getCanvasContainer().dispatchEvent(new WheelEvent(event.type, event)),
    [map],
  );

  return <SelectionBox onSelect={selectAlertsIn} onPan={pan} onWheel={zoom} />;
}

interface AlertMapProps {
  ref?: Ref<MapRef>;
  alerts: AlertCollection;
  selectedIds: string[];
  scheme: ColorScheme;
  selecting: boolean;
  onSelect: (ids: string[], source: "point" | "area") => void;
  onCloseUpChange: (closeUp: boolean) => void;
}

export function AlertMap({
  ref,
  alerts,
  selectedIds,
  scheme,
  selecting,
  onSelect,
  onCloseUpChange,
}: AlertMapProps) {
  const [labelLayer, setLabelLayer] = useState<string>();
  const [cursor, setCursor] = useState("grab");

  const layers = useMemo(() => alertLayers(scheme), [scheme]);
  const drawable = useMemo(
    () => ({ ...alerts, features: alerts.features.filter((feature) => feature.geometry) }),
    [alerts],
  );

  const selectAlertsAt = useCallback(
    (event: MapLayerMouseEvent) => {
      if (selecting) return;
      const ids = event.features?.map((feature) => String(feature.properties.id)) ?? [];
      onSelect([...new Set(ids)], "point");
    },
    [onSelect, selecting],
  );

  const prepareBasemap = ({ target }: { target: BasemapMap }) => {
    if (scheme === "dark") {
      brightenLabels(target);
      raiseStreetNames(target);
    }
    setLabelLayer(findLabelLayer(target.getStyle()));
  };

  return (
    <Map
      ref={ref}
      initialViewState={{ bounds: CONUS_BOUNDS, fitBoundsOptions: { padding: 20 } }}
      mapStyle={BASEMAP_STYLES[scheme]}
      minZoom={2}
      maxZoom={19}
      dragRotate={false}
      attributionControl={false}
      interactiveLayerIds={[FILL_LAYER]}
      cursor={cursor}
      onMouseEnter={() => setCursor("pointer")}
      onMouseLeave={() => setCursor("grab")}
      onClick={selectAlertsAt}
      onZoom={({ viewState }) => onCloseUpChange(viewState.zoom >= CLOSE_UP_ZOOM)}
      onStyleData={prepareBasemap}
    >
      <AttributionControl compact customAttribution="Alerts: National Weather Service" />
      {selecting && <AreaSelection onSelect={(ids) => onSelect(ids, "area")} />}
      {/* Any simplification drops the smallest alerts when zoomed out, and selections would miss them. */}
      <Source id="alerts" type="geojson" tolerance={0} data={drawable as GeoJSON.FeatureCollection}>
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
