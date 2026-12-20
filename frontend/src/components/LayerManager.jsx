import { useGeoStore } from "../store/useGeoStore";

export function LayerManager() {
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
      <div className="flex items-center justify-between">
        <span className="font-medium">Basemap</span>
        <select
          value={basemap}
          onChange={(e) => setBasemap(e.target.value)}
          className="rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs"
        >
          <option value="dark">Dark (CARTO)</option>
          <option value="light">Light (CARTO)</option>
        </select>
      </div>

      <div className="rounded border border-slate-800 bg-slate-900/60 p-3 space-y-2">
        <label className="flex items-center justify-between cursor-pointer">
          <span className="font-medium">District Boundaries</span>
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

      <div className="space-y-1">
        <div className="flex justify-between text-xs text-slate-400">
          <span>Geometry Simplify</span>
          <span>{simplify}</span>
        </div>
        <select
          value={simplify}
          onChange={(e) => setSimplify(Number(e.target.value))}
          className="w-full rounded border border-slate-700 bg-slate-900 px-2 py-1 text-xs"
        >
          <option value={0}>Exact (0)</option>
          <option value={0.005}>Balanced (0.005)</option>
          <option value={0.02}>Fast Overview (0.02)</option>
        </select>
      </div>
    </div>
  );
}