import { useEffect, useRef } from "react";
import * as maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useGeoStore } from "../store/useGeoStore";

const BASEMAP_STYLES = {
  dark: {
    version: 8,
    sources: {
      basemap: {
        type: "raster",
        tiles: [
          "https://a.tile.openstreetmap.org/{z}/{x}/{y}.png",
          "https://b.tile.openstreetmap.org/{z}/{x}/{y}.png",
          "https://c.tile.openstreetmap.org/{z}/{x}/{y}.png"
        ],
        tileSize: 256,
        attribution: "&copy; OpenStreetMap contributors"
      }
    },
    layers: [
      {
        id: "basemap-layer",
        type: "raster",
        source: "basemap",
        paint: {
          "raster-saturation": -0.85,
          "raster-brightness-min": 0.05,
          "raster-brightness-max": 0.45,
          "raster-contrast": 0.25
        }
      }
    ]
  },
  light: {
    version: 8,
    sources: {
      basemap: {
        type: "raster",
        tiles: [
          "https://a.tile.openstreetmap.org/{z}/{x}/{y}.png",
          "https://b.tile.openstreetmap.org/{z}/{x}/{y}.png",
          "https://c.tile.openstreetmap.org/{z}/{x}/{y}.png"
        ],
        tileSize: 256,
        attribution: "&copy; OpenStreetMap contributors"
      }
    },
    layers: [{ id: "basemap-layer", type: "raster", source: "basemap" }]
  },
  satellite: {
    version: 8,
    sources: {
      basemap: {
        type: "raster",
        tiles: [
          "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"
        ],
        tileSize: 256,
        attribution: "Tiles &copy; Esri"
      }
    },
    layers: [{ id: "basemap-layer", type: "raster", source: "basemap" }]
  }
};

const EMPTY_FC = { type: "FeatureCollection", features: [] };

export function MapCanvas({
  districtsGeoJson,
  biodiversityGeoJson,
  osmGeoJson,
  dataMode = "live",
  onHoverFeature
}) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const loadedRef = useRef(false);
  const latestDataRef = useRef(districtsGeoJson);
  const latestBioRef = useRef(biodiversityGeoJson);
  const latestOsmRef = useRef(osmGeoJson);
  const hoverCallbackRef = useRef(onHoverFeature);
  const initialBasemapRef = useRef(useGeoStore.getState().layers.basemap);

  const selectedId = useGeoStore((s) => s.aoi.selectedId);
  const visible = useGeoStore((s) => s.layers.districts.visible);
  const opacity = useGeoStore((s) => s.layers.districts.opacity);
  const basemap = useGeoStore((s) => s.layers.basemap);
  const selectDistrict = useGeoStore((s) => s.selectDistrict);

  useEffect(() => {
    latestDataRef.current = districtsGeoJson;
  }, [districtsGeoJson]);

  useEffect(() => {
    latestBioRef.current = biodiversityGeoJson;
  }, [biodiversityGeoJson]);

  useEffect(() => {
    latestOsmRef.current = osmGeoJson;
  }, [osmGeoJson]);

  useEffect(() => {
    hoverCallbackRef.current = onHoverFeature;
  }, [onHoverFeature]);

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const attachLayers = (map) => {
      const data = latestDataRef.current || EMPTY_FC;
      if (!map.getSource("districts")) {
        map.addSource("districts", { type: "geojson", data, promoteId: "id" });
      } else {
        map.getSource("districts").setData(data);
      }

      if (!map.getLayer("districts-fill")) {
        map.addLayer({
          id: "districts-fill",
          type: "fill",
          source: "districts",
          paint: {
            "fill-color": [
              "case",
              ["boolean", ["feature-state", "selected"], false],
              "#38bdf8",
              ["boolean", ["feature-state", "hover"], false],
              "#22d3ee",
              "#0ea5e9"
            ],
            "fill-opacity": 0.2
          }
        });
      }

      if (!map.getLayer("districts-outline")) {
        map.addLayer({
          id: "districts-outline",
          type: "line",
          source: "districts",
          paint: {
            "line-color": "#7dd3fc",
            "line-width": ["case", ["boolean", ["feature-state", "selected"], false], 2.8, 1.4]
          }
        });
      }

      const bio = latestBioRef.current || EMPTY_FC;
      if (!map.getSource("biodiversity")) {
        map.addSource("biodiversity", { type: "geojson", data: bio });
      } else {
        map.getSource("biodiversity").setData(bio);
      }
      if (!map.getLayer("biodiversity-points")) {
        map.addLayer({
          id: "biodiversity-points",
          type: "circle",
          source: "biodiversity",
          paint: {
            "circle-radius": 5,
            "circle-color": "#34d399",
            "circle-stroke-color": "#064e3b",
            "circle-stroke-width": 1.2,
            "circle-opacity": 0.9
          }
        });
      }

      const osm = latestOsmRef.current || EMPTY_FC;
      if (!map.getSource("osm")) {
        map.addSource("osm", { type: "geojson", data: osm });
      } else {
        map.getSource("osm").setData(osm);
      }
      if (!map.getLayer("osm-points")) {
        map.addLayer({
          id: "osm-points",
          type: "circle",
          source: "osm",
          paint: {
            "circle-radius": 5.5,
            "circle-color": "#fbbf24",
            "circle-stroke-color": "#451a03",
            "circle-stroke-width": 1.2,
            "circle-opacity": 0.92
          }
        });
      }
    };

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: BASEMAP_STYLES[initialBasemapRef.current] || BASEMAP_STYLES.dark,
      center: [73.0297, 19.055],
      zoom: 11.2
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: true }), "top-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");

    let hoveredId = null;

    const handleLoad = () => {
      loadedRef.current = true;
      attachLayers(map);
    };

    const handleMouseMove = (e) => {
      const feature = e.features?.[0];
      if (!feature) return;
      map.getCanvas().style.cursor = "pointer";
      if (hoveredId !== null && hoveredId !== feature.id) {
        map.setFeatureState({ source: "districts", id: hoveredId }, { hover: false });
      }
      hoveredId = feature.id;
      map.setFeatureState({ source: "districts", id: hoveredId }, { hover: true });
      hoverCallbackRef.current?.(feature.properties || null);
    };

    const handleMouseLeave = () => {
      map.getCanvas().style.cursor = "";
      if (hoveredId !== null) {
        map.setFeatureState({ source: "districts", id: hoveredId }, { hover: false });
        hoveredId = null;
      }
      hoverCallbackRef.current?.(null);
    };

    const handlePointHover = (e) => {
      const feature = e.features?.[0];
      if (!feature) return;
      map.getCanvas().style.cursor = "pointer";
      hoverCallbackRef.current?.(feature.properties || null);
    };

    const handlePointLeave = () => {
      map.getCanvas().style.cursor = "";
      hoverCallbackRef.current?.(null);
    };

    const handleClick = (e) => {
      const feature = e.features?.[0];
      if (!feature?.id) return;
      selectDistrict(String(feature.id));
    };

    map.on("load", handleLoad);
    map.on("style.load", handleLoad);
    map.on("mousemove", "districts-fill", handleMouseMove);
    map.on("mouseleave", "districts-fill", handleMouseLeave);
    map.on("click", "districts-fill", handleClick);
    map.on("mousemove", "biodiversity-points", handlePointHover);
    map.on("mouseleave", "biodiversity-points", handlePointLeave);
    map.on("mousemove", "osm-points", handlePointHover);
    map.on("mouseleave", "osm-points", handlePointLeave);

    mapRef.current = map;

    return () => {
      loadedRef.current = false;
      map.remove();
      mapRef.current = null;
    };
  }, [selectDistrict]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    map.setStyle(BASEMAP_STYLES[basemap] || BASEMAP_STYLES.dark);
  }, [basemap]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const source = map.getSource("districts");
    if (source && districtsGeoJson) {
      source.setData(districtsGeoJson);
      if (districtsGeoJson.features?.length) {
        const bounds = new maplibregl.LngLatBounds();
        for (const f of districtsGeoJson.features) {
          if (f.bbox && f.bbox.every(Number.isFinite)) {
            bounds.extend([f.bbox[0], f.bbox[1]]);
            bounds.extend([f.bbox[2], f.bbox[3]]);
          }
        }
        if (!bounds.isEmpty() && !selectedId) {
          map.fitBounds(bounds, { padding: 56, maxZoom: 12.2, duration: 500 });
        }
      }
    }
  }, [districtsGeoJson, selectedId]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    map.getSource("biodiversity")?.setData(biodiversityGeoJson || EMPTY_FC);
  }, [biodiversityGeoJson]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    map.getSource("osm")?.setData(osmGeoJson || EMPTY_FC);
  }, [osmGeoJson]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const visibility = visible ? "visible" : "none";
    if (map.getLayer("districts-fill")) {
      map.setLayoutProperty("districts-fill", "visibility", visibility);
      map.setPaintProperty("districts-fill", "fill-opacity", [
        "case",
        ["boolean", ["feature-state", "selected"], false],
        Math.min(1, opacity + 0.15),
        ["boolean", ["feature-state", "hover"], false],
        Math.min(1, opacity * 0.7),
        opacity * 0.35
      ]);
    }
    if (map.getLayer("districts-outline")) {
      map.setLayoutProperty("districts-outline", "visibility", visibility);
    }
  }, [visible, opacity]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !districtsGeoJson?.features?.length) return;
    for (const f of districtsGeoJson.features) {
      map.setFeatureState(
        { source: "districts", id: f.id },
        { selected: String(f.id) === String(selectedId) }
      );
    }
    if (!selectedId) return;
    const match = districtsGeoJson.features.find((f) => String(f.id) === String(selectedId));
    if (match?.bbox && match.bbox.every(Number.isFinite)) {
      const [minLng, minLat, maxLng, maxLat] = match.bbox;
      map.fitBounds(
        [
          [minLng, minLat],
          [maxLng, maxLat]
        ],
        { padding: 56, duration: 600 }
      );
    }
  }, [selectedId, districtsGeoJson]);

  return (
    <div className="relative h-full w-full">
      <div ref={containerRef} className="h-full w-full" />
      <div className="pointer-events-none absolute bottom-10 left-3 rounded border border-slate-700/80 bg-slate-900/90 px-2.5 py-2 text-[11px] text-slate-200 space-y-1">
        <div className="font-semibold text-slate-300">Legend</div>
        <div className="flex items-center gap-2">
          <span className="inline-block h-2.5 w-2.5 rounded-sm bg-sky-500/50 border border-sky-300" />
          <span>{dataMode === "demo" ? "Navi Mumbai Demo AOI" : "District AOI"}</span>
        </div>
        {(biodiversityGeoJson?.features?.length || 0) > 0 && (
          <div className="flex items-center gap-2">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-emerald-400 border border-emerald-950" />
            <span>iNaturalist ({biodiversityGeoJson.features.length})</span>
          </div>
        )}
        {(osmGeoJson?.features?.length || 0) > 0 && (
          <div className="flex items-center gap-2">
            <span className="inline-block h-2.5 w-2.5 rounded-full bg-amber-400 border border-amber-950" />
            <span>OSM Features ({osmGeoJson.features.length})</span>
          </div>
        )}
      </div>
    </div>
  );
}