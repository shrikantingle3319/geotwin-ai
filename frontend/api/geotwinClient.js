const API_BASE = import.meta.env?.VITE_API_BASE_URL || "";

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

export function normalizeDistrictFeature(feature, index = 0) {
  const props = feature.properties || {};
  const id = props.dtcode11 ?? props.district_lgd ?? feature.id ?? `district-${index}`;
  const geometry = normalizeGeometry(feature.geometry);
  const bbox = geometry ? computeBboxFromCoords(geometry.coordinates) : null;

  return {
    type: "Feature",
    id: String(id),
    geometry,
    bbox: bbox && Number.isFinite(bbox[0]) ? bbox : null,
    properties: {
      id: String(id),
      name: props.name || props.dtname || props.New_Name || "Unknown District",
      localName: props.d_pan_name || "",
      stateCode: String(props.stcode11 || props.state_lgd || "27"),
      source: props.source || "LGD / NIC Bharatmaps",
      license: props.license || "CC-BY-4.0"
    }
  };
}

async function requestJson(path, { signal, method = "GET", body } = {}) {
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    signal,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: body ? JSON.stringify(body) : undefined
  });

  if (!res.ok) {
    const text = await res.text().catch(() => "");
    throw new Error(`HTTP ${res.status}: ${text || res.statusText}`);
  }
  return res.json();
}

export const geotwinClient = {
  fetchHealth(signal) {
    return requestJson("/health", { signal });
  },

  async fetchDistricts({ stateCode = "27", simplify = 0.005, signal } = {}) {
    const params = new URLSearchParams({
      state_code: String(stateCode),
      simplify: String(simplify)
    });
    const raw = await requestJson(`/api/aoi/districts?${params.toString()}`, { signal });
    const features = Array.isArray(raw?.features)
      ? raw.features
          .map(normalizeDistrictFeature)
          .sort((a, b) => a.properties.name.localeCompare(b.properties.name))
      : [];

    return {
      type: "FeatureCollection",
      features
    };
  },

  queryRagStub({ query, selectedDistrictId }, signal) {
    if (signal?.aborted) {
      return Promise.reject(new DOMException("Aborted", "AbortError"));
    }
    return Promise.resolve({
      answer: selectedDistrictId
        ? `Stubbed spatial-RAG response for district ${selectedDistrictId}: "${query}". Connect POST /api/rag/query to return pgvector matches.`
        : `Stubbed spatial-RAG response for "${query}". Select a district on the map to scope retrieval.`,
      matchedAoiIds: selectedDistrictId ? [selectedDistrictId] : [],
      citations: [
        { label: "Bharatmaps / LGD Districts (2026)", license: "CC-BY-4.0" }
      ]
    });
  }
};