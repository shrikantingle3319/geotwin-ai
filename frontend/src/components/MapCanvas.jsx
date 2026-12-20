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
    layers: [
      {
        id: "basemap-layer",
        type: "raster",
        source: "basemap"
      }
    ]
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
    layers: [
      {
        id: "basemap-layer",
        type: "raster",
        source: "basemap"
      }
    ]
  }
};

function configureWorkerOnce() {
  if (typeof window === "undefined") return;
  if (window.__geotwinMapLibreWorkerConfigured) return;
  window.__geotwinMapLibreWorkerConfigured = true;

  try {
    const candidates = [
      "/node_modules/maplibre-gl/dist/maplibre-gl-csp-worker.js",
      "/node_modules/maplibre-gl/dist/maplibre-gl-worker.js"
    ];
    const workerUrl =
      maplibregl.workerUrl || new URL(candidates[0], window.location.origin).href;

    if (typeof maplibregl.setWorkerUrl === "function") {
      maplibregl.setWorkerUrl(workerUrl);
    } else {
      maplibregl.workerUrl = workerUrl;
    }
  } catch {
    // Fallback to MapLibre default worker resolution
  }
}

export function MapCanvas({ districtsGeoJson, onHoverFeature }) {
  const containerRef = useRef(null);
  const mapRef = useRef(null);
  const loadedRef = useRef(false);
  const latestDataRef = useRef(districtsGeoJson);
  latestDataRef.current = districtsGeoJson;

  const selectedId = useGeoStore((s) => s.aoi.selectedId);
  const visible = useGeoStore((s) => s.layers.districts.visible);
  const opacity = useGeoStore((s) => s.layers.districts.opacity);
  const basemap = useGeoStore((s) => s.layers.basemap);
  const selectDistrict = useGeoStore((s) => s.selectDistrict);

  const attachDistrictLayers = (map) => {
    const data = latestDataRef.current || { type: "FeatureCollection", features: [] };

    if (!map.getSource("districts")) {
      map.addSource("districts", {
        type: "geojson",
        data,
        promoteId: "id"
      });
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
          "fill-opacity": 0.18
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
          "line-width": [
            "case",
            ["boolean", ["feature-state", "selected"], false],
            2.8,
            1.2
          ]
        }
      });
    }
  };

  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    configureWorkerOnce();

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: BASEMAP_STYLES[basemap] || BASEMAP_STYLES.dark,
      center: [75.7139, 19.7515],
      zoom: 6.2
    });

    map.addControl(new maplibregl.NavigationControl({ showCompass: true }), "top-right");
    map.addControl(new maplibregl.ScaleControl({ unit: "metric" }), "bottom-left");

    let hoveredId = null;

    const handleLoad = () => {
      loadedRef.current = true;
      attachDistrictLayers(map);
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
      onHoverFeature?.(feature.properties || null);
    };

    const handleMouseLeave = () => {
      map.getCanvas().style.cursor = "";
      if (hoveredId !== null) {
        map.setFeatureState({ source: "districts", id: hoveredId }, { hover: false });
        hoveredId = null;
      }
      onHoverFeature?.(null);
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

    mapRef.current = map;

    return () => {
      loadedRef.current = false;
      map.off("load", handleLoad);
      map.off("style.load", handleLoad);
      map.off("mousemove", "districts-fill", handleMouseMove);
      map.off("mouseleave", "districts-fill", handleMouseLeave);
      map.off("click", "districts-fill", handleClick);
      map.remove();
      mapRef.current = null;
    };
  }, []);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const nextStyle = BASEMAP_STYLES[basemap] || BASEMAP_STYLES.dark;
    map.setStyle(nextStyle);
  }, [basemap]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    const source = map.getSource("districts");
    if (source && districtsGeoJson) {
      source.setData(districtsGeoJson);
    }
  }, [districtsGeoJson]);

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
        { padding: 48, duration: 600 }
      );
    }
  }, [selectedId, districtsGeoJson]);

  return <div ref={containerRef} className="h-full w-full" />;
}