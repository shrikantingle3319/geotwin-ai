import { useGeoStore } from "../store/useGeoStore";

const MODE_BADGE = {
  live: "bg-emerald-500/20 text-emerald-300 border-emerald-500/40",
  etl: "bg-amber-500/20 text-amber-300 border-amber-500/40",
  tiles: "bg-indigo-500/20 text-indigo-300 border-indigo-500/40"
};

export function LayerManager({
  registrySources = [],
  bioEnabled = false,
  bioCount = 0,
  onToggleBio,
  osmFeature = "",
  osmCount = 0,
  onSelectOsmFeature
}) {
  const visible = useGeoStore((s) => s.layers.districts.visible);
  const opacity = useGeoStore((s) => s.layers.districts.opacity);
  const basemap = useGeoStore((s) => s.layers.basemap);
  const simplify = useGeoStore((s) => s.filters.simplify);

  const toggleDistrictLayer = useGeoStore((s) => s.toggleDistrictLayer);
  const setDistrictOpacity = useGeoStore((s) => s.setDistrictOpacity);
  const setBasemap = useGeoStore((s) => s.setBasemap);
  const setSimplify = useGeoStore((s) => s.setSimplify);

  return (
    <div className="space-y-4 text-sm text-slate-200">
      <div className="flex items-center justify-between gap-2">
        <span className="font-medium">Basemap</span>
        <select
          value={basemap}
          onChange={(e) => setBasemap(e.target.value)}
          className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs"
        >
          <option value="dark">Dark (OpenStreetMap)</option>
          <option value="light">Light (OpenStreetMap)</option>
          <option value="satellite">Satellite (Esri World Imagery)</option>
        </select>
      </div>

      <div className="rounded border border-slate-800 bg-slate-950/60 p-3 space-y-2">
        <label className="flex items-center justify-between cursor-pointer">
          <span className="font-medium">AOI Boundaries</span>
          <input type="checkbox" checked={visible} onChange={toggleDistrictLayer} />
        </label>

        <div className="space-y-1">
          <div className="flex justify-between text-xs text-slate-400">
            <span>Opacity</span>
            <span>{Math.round(opacity * 100)}%</span>
          </div>
          <input
            type="range"
            min="0.1"
            max="1"
            step="0.05"
            value={opacity}
            onChange={(e) => setDistrictOpacity(Number(e.target.value))}
            className="w-full"
          />
        </div>
      </div>

      <div className="rounded border border-slate-800 bg-slate-950/60 p-3 space-y-2.5">
        <div className="text-xs font-semibold uppercase tracking-wide text-slate-400">
          Live Keyless Overlays
        </div>
        <label className="flex items-center justify-between cursor-pointer text-xs">
          <span className="flex items-center gap-2">
            <span className="inline-block h-2 w-2 rounded-full bg-emerald-400" />
            iNaturalist Species ({bioCount})
          </span>
          <input type="checkbox" checked={bioEnabled} onChange={onToggleBio} />
        </label>

        <div className="space-y-1 text-xs">
          <div className="flex justify-between text-slate-400">
            <span className="flex items-center gap-1.5">
              <span className="inline-block h-2 w-2 rounded-full bg-amber-400" />
              OSM Overpass Overlay
            </span>
            <span>{osmCount > 0 ? `${osmCount} pts` : ""}</span>
          </div>
          <select
            value={osmFeature}
            onChange={(e) => onSelectOsmFeature?.(e.target.value)}
            className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs"
          >
            <option value="">Off</option>
            <option value="hospital">Hospitals</option>
            <option value="water">Water Bodies</option>
            <option value="forest">Forests / Green Areas</option>
            <option value="road">Primary Roads</option>
          </select>
        </div>
      </div>

      <div className="space-y-1">
        <div className="flex justify-between text-xs text-slate-400">
          <span>Geometry Simplify</span>
          <span>{simplify}</span>
        </div>
        <select
          value={simplify}
          onChange={(e) => setSimplify(Number(e.target.value))}
          className="w-full rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs"
        >
          <option value={0}>Exact (0)</option>
          <option value={0.005}>Balanced (0.005)</option>
          <option value={0.02}>Fast Overview (0.02)</option>
        </select>
      </div>

      <div className="space-y-2 pt-2 border-t border-slate-800">
        <div className="flex items-center justify-between">
          <h4 className="text-xs font-semibold uppercase tracking-wide text-slate-400">
            Data Source Registry
          </h4>
          <span className="text-[10px] text-slate-500">{registrySources.length} sources</span>
        </div>
        {registrySources.length === 0 ? (
          <p className="text-xs text-slate-500">Registry unavailable (backend offline).</p>
        ) : (
          <ul className="space-y-1.5">
            {registrySources.map((src) => (
              <li
                key={src.id}
                className="rounded border border-slate-800 bg-slate-950/70 p-2 text-xs space-y-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium text-slate-200 truncate">{src.name}</span>
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[10px] uppercase ${
                      MODE_BADGE[src.mode] || "bg-slate-800 text-slate-300 border-slate-700"
                    }`}
                  >
                    {src.mode}
                  </span>
                </div>
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>{src.license}</span>
                  <span className={src.configured ? "text-emerald-400" : "text-amber-400"}>
                    {src.configured ? "ready" : `needs ${src.env_key}`}
                  </span>
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}