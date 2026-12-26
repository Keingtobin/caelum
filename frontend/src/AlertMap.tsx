import "maplibre-gl/dist/maplibre-gl.css";
import { setWorkerUrl } from "maplibre-gl";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?url";
import { useCallback, useMemo, useState } from "react";
import Map, {
  AttributionControl,
  Layer,
  type LayerProps,
  type MapLayerMouseEvent,
  NavigationControl,
  Source,
} from "react-map-gl/maplibre";
import { type AlertCollection, SEVERITIES, SEVERITY_COLORS } from "./alerts";

setWorkerUrl(workerUrl);

const BASEMAP_STYLE = "https://tiles.openfreemap.org/styles/positron";
const CONUS_BOUNDS: [number, number, number, number] = [-125, 24, -66.5, 49.5];
const FILL_LAYER = "alert-fill";
const WIDE_SCREEN = "(min-width: 900px)";

type FillLayer = Extract<LayerProps, { type: "fill" }>;
type LineLayer = Extract<LayerProps, { type: "line" }>;

const severityColor = [
  "match",
  ["get", "severity"],
  ...SEVERITIES.flatMap((severity) => [severity, SEVERITY_COLORS[severity]]),
  SEVERITY_COLORS.Unknown,
];
const severeOnTop = [
  "match",
  ["get", "severity"],
  ...SEVERITIES.flatMap((severity, index) => [severity, SEVERITIES.length - index]),
  0,
];

const fillLayer = {
  id: FILL_LAYER,
  type: "fill",
  layout: { "fill-sort-key": severeOnTop },
  paint: { "fill-color": severityColor, "fill-opacity": 0.45 },
} as FillLayer;

const lineLayer = {
  id: "alert-line",
  type: "line",
  layout: { "line-sort-key": severeOnTop },
  paint: { "line-color": severityColor, "line-width": 1.2 },
} as LineLayer;

const selectedLayer = {
  id: "alert-selected",
  type: "line",
  paint: { "line-color": "#14213d", "line-width": 3 },
} as LineLayer;

function sidebarWidth(): number {
  return window.matchMedia(WIDE_SCREEN).matches ? 280 : 20;
}

interface AlertMapProps {
  alerts: AlertCollection;
  selectedIds: string[];
  onSelect: (ids: string[]) => void;
}

export function AlertMap({ alerts, selectedIds, onSelect }: AlertMapProps) {
  const [firstLabelLayer, setFirstLabelLayer] = useState<string>();
  const [cursor, setCursor] = useState("grab");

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

  return (
    <Map
      initialViewState={{ bounds: CONUS_BOUNDS, fitBoundsOptions: { padding: { top: 20, right: 20, bottom: 40, left: sidebarWidth() } } }}
      mapStyle={BASEMAP_STYLE}
      minZoom={2}
      maxZoom={12}
      dragRotate={false}
      attributionControl={false}
      interactiveLayerIds={[FILL_LAYER]}
      cursor={cursor}
      onMouseEnter={() => setCursor("pointer")}
      onMouseLeave={() => setCursor("grab")}
      onClick={selectAlertsAt}
      onLoad={({ target }) =>
        setFirstLabelLayer(target.getStyle().layers.find(({ type }) => type === "symbol")?.id)
      }
    >
      <NavigationControl position="bottom-right" showCompass={false} />
      <AttributionControl compact customAttribution="Alerts: National Weather Service" />
      <Source id="alerts" type="geojson" data={drawable as GeoJSON.FeatureCollection}>
        <Layer {...fillLayer} beforeId={firstLabelLayer} />
        <Layer {...lineLayer} beforeId={firstLabelLayer} />
        <Layer
          {...selectedLayer}
          beforeId={firstLabelLayer}
          filter={["in", ["get", "id"], ["literal", selectedIds]]}
        />
      </Source>
    </Map>
  );
}
