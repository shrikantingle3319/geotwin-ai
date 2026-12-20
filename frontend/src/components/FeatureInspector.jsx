import { useGeoStore } from "../store/useGeoStore";

export function FeatureInspector({ selectedFeature }) {
  const resetSelection = useGeoStore((s) => s.resetSelection);

  if (!selectedFeature) {
    return (
      <p className="text-xs text-slate-400">
        Click any area on the map or choose one from the selector to inspect its geometry, CRS, and provenance.
      </p>
    );
  }

  const { properties, bbox } = selectedFeature;

  const downloadGeoJson = () => {
    const blob = new Blob([JSON.stringify(selectedFeature, null, 2)], {
      type: "application/geo+json"
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `${properties.name.toLowerCase().replace(/\s+/g, "-")}-aoi.geojson`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-3 text-sm text-slate-200">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="font-semibold text-white">{properties.name}</h3>
          {properties.localName && (
            <p className="text-xs text-slate-400">{properties.localName}</p>
          )}
        </div>
        <button
          type="button"
          onClick={resetSelection}
          className="rounded border border-slate-700 px-2 py-0.5 text-xs text-slate-300 hover:bg-slate-800"
        >
          Clear
        </button>
      </div>

      <dl className="grid grid-cols-2 gap-2 rounded border border-slate-800 bg-slate-950/60 p-3 text-xs">
        <dt className="text-slate-400">AOI ID</dt>
        <dd className="text-right font-mono">{properties.id}</dd>
        <dt className="text-slate-400">Mode</dt>
        <dd className="text-right uppercase text-amber-300">{properties.data_mode || "live"}</dd>
        <dt className="text-slate-400">State Code</dt>
        <dd className="text-right font-mono">{properties.stateCode}</dd>
        <dt className="text-slate-400">Source</dt>
        <dd className="text-right">{properties.source}</dd>
        <dt className="text-slate-400">License</dt>
        <dd className="text-right">{properties.license}</dd>
      </dl>

      {bbox && (
        <div className="text-xs text-slate-400">
          Bounds (EPSG:4326):{" "}
          <span className="font-mono">{bbox.map((n) => n.toFixed(3)).join(", ")}</span>
        </div>
      )}

      <button
        type="button"
        onClick={downloadGeoJson}
        className="w-full rounded bg-sky-500 px-3 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400"
      >
        Export AOI GeoJSON
      </button>
    </div>
  );
}