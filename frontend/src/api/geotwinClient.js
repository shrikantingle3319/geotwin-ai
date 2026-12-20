const API_BASE = (import.meta.env?.VITE_API_BASE_URL || "").replace(/\/+$/, "");

class ApiError extends Error {
  constructor(message, { status, path, details } = {}) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.path = path;
    this.details = details;
  }
}

function computeBboxFromCoords(coords, acc = [Infinity, Infinity, -Infinity, -Infinity]) {
  if (!Array.isArray(coords)) return acc;
  if (typeof coords[0] === "number" && typeof coords[1] === "number") {
    const [lng, lat] = coords;
    if (lng < acc[0]) acc[0] = lng;
    if (lat < acc[1]) acc[1] = lat;
    if (lng > acc[2]) acc[2] = lng;
    if (lat > acc[3]) acc[3] = lat;
    return acc;
  }
  for (const item of coords) computeBboxFromCoords(item, acc);
  return acc;
}

function normalizeGeometry(geometry) {
  if (!geometry) return null;
  if (geometry.type === "Polygon") {
    return { type: "MultiPolygon", coordinates: [geometry.coordinates] };
  }
  return geometry;
}

export function normalizeFeature(feature, index = 0, fallbackStateCode = "27") {
  const props = feature?.properties || {};
  const id =
    props.dtcode11 ??
    props.district_lgd ??
    props.subdistrict_lgd ??
    props.ward_code ??
    props.village_lgd ??
    props.lgd_code ??
    feature?.id ??
    `aoi-${index}`;

  const geometry = normalizeGeometry(feature?.geometry);
  const bbox = geometry ? computeBboxFromCoords(geometry.coordinates) : null;

  return {
    type: "Feature",
    id: String(id),
    geometry,
    bbox: bbox && bbox.every(Number.isFinite) ? bbox : null,
    properties: {
      ...props,
      id: String(id),
      name:
        props.name ||
        props.dtname ||
        props.subdtname ||
        props.ward_name ||
        props.village_name ||
        props.New_Name ||
        "Unknown AOI",
      localName: props.d_pan_name || "",
      stateCode: String(props.stcode11 || props.state_lgd || fallbackStateCode),
      source: props.source || props.source_name || "LGD / NIC Bharatmaps",
      license: props.license || "CC-BY-4.0",
      data_mode: props.data_mode || "live"
    }
  };
}

function toFeatureCollection(raw, fallbackStateCode) {
  const list = Array.isArray(raw)
    ? raw
    : Array.isArray(raw?.features)
      ? raw.features
      : Array.isArray(raw?.data?.features)
        ? raw.data.features
        : [];

  const features = list
    .map((f, idx) => normalizeFeature(f, idx, fallbackStateCode))
    .sort((a, b) => a.properties.name.localeCompare(b.properties.name));

  return {
    type: "FeatureCollection",
    features,
    meta: raw?.metadata || raw?.meta || raw?.pagination || null
  };
}

function buildQuery(params = {}) {
  const sp = new URLSearchParams();
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null || value === "") continue;
    sp.set(key, String(value));
  }
  const qs = sp.toString();
  return qs ? `?${qs}` : "";
}

async function requestJson(path, { signal, method = "GET", body } = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    signal,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined
  });

  const contentType = res.headers.get("content-type") || "";
  const payload = contentType.includes("application/json")
    ? await res.json().catch(() => null)
    : await res.text().catch(() => "");

  if (!res.ok) {
    const detail =
      typeof payload === "object" && payload?.detail
        ? JSON.stringify(payload.detail)
        : String(payload || res.statusText);
    throw new ApiError(`HTTP ${res.status} on ${path}: ${detail}`, {
      status: res.status,
      path,
      details: payload
    });
  }
  return payload;
}

export const geotwinClient = {
  fetchHealth(signal) {
    return requestJson("/health", { signal });
  },

  fetchStatus(signal) {
    return requestJson("/api/status", { signal });
  },

  async fetchDistricts({ stateCode = "27", simplify = 0.005, signal } = {}) {
    const qs = buildQuery({ state_code: stateCode, simplify });
    const raw = await requestJson(`/api/aoi/districts${qs}`, { signal });
    return toFeatureCollection(raw, stateCode);
  },

  async fetchDemoNaviMumbai(signal) {
    const raw = await requestJson("/api/aoi/demo-navi-mumbai", { signal });
    return toFeatureCollection(raw, "27");
  },

  async fetchSubdistricts({ stateCode = "27", districtId, simplify = 0.005, signal } = {}) {
    const qs = buildQuery({ state_code: stateCode, district_id: districtId, simplify });
    const raw = await requestJson(`/api/aoi/subdistricts${qs}`, { signal });
    return toFeatureCollection(raw, stateCode);
  },

  fetchLatestWeather({ districtId, lat, lon, signal } = {}) {
    const qs = buildQuery({ district_id: districtId, lat, lon });
    return requestJson(`/api/weather/latest${qs}`, { signal });
  },

  fetchLayerRegistry(signal) {
    return requestJson("/api/layers/registry", { signal });
  },

  fetchLayer(sourceId, params = {}, signal) {
    const qs = buildQuery(params);
    return requestJson(`/api/layers/${sourceId}${qs}`, { signal });
  },

  fetchWeatherSummary({ lat = 19.033, lon = 73.0297, hours = 24, signal } = {}) {
    const qs = buildQuery({ lat, lon, hours });
    return requestJson(`/api/analytics/navi-mumbai/weather-summary${qs}`, { signal });
  },

  fetchAirQualitySummary({ lat = 19.033, lon = 73.0297, hours = 24, signal } = {}) {
    const qs = buildQuery({ lat, lon, hours });
    return requestJson(`/api/analytics/navi-mumbai/air-quality-summary${qs}`, { signal });
  },

  fetchSentinel2Catalog({ lat = 19.033, lon = 73.0297, limit = 5, signal } = {}) {
    const qs = buildQuery({ lat, lon, limit });
    return requestJson(`/api/layers/satellite/sentinel2${qs}`, { signal });
  },

  fetchInaturalistGeoJson({ perPage = 40, signal } = {}) {
    const qs = buildQuery({ per_page: perPage });
    return requestJson(`/api/layers/inaturalist/geojson${qs}`, { signal });
  },

  fetchOsmGeoJson({ feature = "hospital", signal } = {}) {
    const qs = buildQuery({ feature });
    return requestJson(`/api/layers/osm_overpass/geojson${qs}`, { signal });
  },

  fetchSentinel1Catalog({ lat = 19.033, lon = 73.0297, limit = 5, signal } = {}) {
    const qs = buildQuery({ lat, lon, limit });
    return requestJson(`/api/layers/satellite/sentinel1${qs}`, { signal });
  },

  fetchGbifGeoJson({ limit = 40, signal } = {}) {
    const qs = buildQuery({ limit });
    return requestJson(`/api/layers/gbif/geojson${qs}`, { signal });
  },

  runWhatIf(body, signal) {
    return requestJson("/api/simulate/what-if", { method: "POST", body, signal });
  },

  submitFeedback(body, signal) {
    return requestJson("/api/feedback", { method: "POST", body, signal });
  },

  fetchMlReadiness(signal) {
    return requestJson("/api/analytics/ml-readiness", { signal });
  },

  queryRag({ query, selectedAoiId, selectedAoiName, lat, lon }, signal) {
    return requestJson("/api/rag/query", {
      method: "POST",
      signal,
      body: {
        query,
        selected_aoi_id: selectedAoiId ? String(selectedAoiId) : null,
        selected_aoi_name: selectedAoiName || null,
        lat: lat ?? null,
        lon: lon ?? null
      }
    });
  }
};