import { useEffect, useMemo, useState } from "react";
import { geotwinClient } from "../api/geotwinClient";
import { FeatureInspector } from "../components/FeatureInspector";
import { LayerManager } from "../components/LayerManager";
import { MapCanvas } from "../components/MapCanvas";
import { useGeoStore } from "../store/useGeoStore";

export function ExplorerPage() {
  const [districtsGeoJson, setDistrictsGeoJson] = useState({
    type: "FeatureCollection",
    features: []
  });
  const [status, setStatus] = useState("loading");
  const [errorMsg, setErrorMsg] = useState("");
  const [hoverProps, setHoverProps] = useState(null);
  const [ragQuery, setRagQuery] = useState("");
  const [ragResult, setRagResult] = useState(null);
  const [ragLoading, setRagLoading] = useState(false);

  const health = useGeoStore((s) => s.health);
  const setHealth = useGeoStore((s) => s.setHealth);
  const stateCode = useGeoStore((s) => s.region.stateCode);
  const simplify = useGeoStore((s) => s.filters.simplify);
  const selectedId = useGeoStore((s) => s.aoi.selectedId);
  const selectDistrict = useGeoStore((s) => s.selectDistrict);
  const drawer = useGeoStore((s) => s.drawer);
  const openDrawer = useGeoStore((s) => s.openDrawer);
  const closeDrawer = useGeoStore((s) => s.closeDrawer);

  useEffect(() => {
    const controller = new AbortController();
    geotwinClient
      .fetchHealth(controller.signal)
      .then((data) => setHealth(data))
      .catch((err) => {
        if (err.name !== "AbortError") {
          setHealth({ status: "unreachable", extensions: {} });
        }
      });
    return () => controller.abort();
  }, [setHealth]);

  useEffect(() => {
    const controller = new AbortController();
    setStatus("loading");
    setErrorMsg("");

    geotwinClient
      .fetchDistricts({ stateCode, simplify, signal: controller.signal })
      .then((fc) => {
        setDistrictsGeoJson(fc);
        setStatus(fc.features.length ? "ready" : "empty");
      })
      .catch((err) => {
        if (err.name === "AbortError") return;
        setErrorMsg(err.message || "Failed to load districts");
        setStatus("error");
      });

    return () => controller.abort();
  }, [stateCode, simplify]);

  const selectedFeature = useMemo(
    () =>
      districtsGeoJson.features.find((f) => String(f.id) === String(selectedId)) || null,
    [districtsGeoJson, selectedId]
  );

  const handleDistrictChange = (e) => {
    const id = e.target.value || null;
    if (!id) {
      selectDistrict(null, null);
      return;
    }
    const feature = districtsGeoJson.features.find((f) => String(f.id) === String(id));
    selectDistrict(id, feature?.bbox || null);
  };

  const handleRagSubmit = async (e) => {
    e.preventDefault();
    if (!ragQuery.trim()) return;
    const controller = new AbortController();
    setRagLoading(true);
    try {
      const res = await geotwinClient.queryRagStub(
        { query: ragQuery.trim(), selectedDistrictId: selectedId },
        controller.signal
      );
      setRagResult(res);
    } finally {
      setRagLoading(false);
    }
  };

  return (
    <div className="flex h-screen w-screen flex-col bg-slate-950 text-slate-100 overflow-hidden">
      <header className="flex h-12 shrink-0 items-center justify-between border-b border-slate-800 bg-slate-900 px-4">
        <div className="flex items-center gap-3">
          <span className="font-semibold tracking-tight text-sky-400">GeoTwin AI</span>
          <span className="rounded bg-slate-800 px-2 py-0.5 text-[11px] font-mono text-slate-300">
            DB: {health.status}
            {health.extensions?.postgis ? ` · postgis ${health.extensions.postgis}` : ""}
            {health.extensions?.vector ? ` · vector ${health.extensions.vector}` : ""}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={selectedId || ""}
            onChange={handleDistrictChange}
            className="rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs"
          >
            <option value="">All Districts ({districtsGeoJson.features.length})</option>
            {districtsGeoJson.features.map((f) => (
              <option key={f.id} value={f.id}>
                {f.properties.name}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => openDrawer("layers")}
            className="rounded border border-slate-700 px-2.5 py-1 text-xs hover:bg-slate-800"
          >
            Layers
          </button>
          <button
            type="button"
            onClick={() => openDrawer("inspector")}
            className="rounded border border-slate-700 px-2.5 py-1 text-xs hover:bg-slate-800"
          >
            Inspector
          </button>
          <button
            type="button"
            onClick={() => openDrawer("ai")}
            className="rounded bg-sky-500 px-2.5 py-1 text-xs font-medium text-slate-950 hover:bg-sky-400"
          >
            AI Assistant
          </button>
        </div>
      </header>

      <div className="relative flex flex-1 min-h-0">
        <main className="relative flex-1">
          <MapCanvas districtsGeoJson={districtsGeoJson} onHoverFeature={setHoverProps} />

          {status === "loading" && (
            <div className="pointer-events-none absolute top-3 left-3 rounded bg-slate-900/90 px-3 py-1.5 text-xs text-slate-200 border border-slate-700">
              Loading AOI districts…
            </div>
          )}

          {status === "error" && (
            <div className="absolute top-3 left-3 rounded bg-rose-950/95 px-3 py-2 text-xs text-rose-200 border border-rose-700">
              {errorMsg}
            </div>
          )}

          {status === "empty" && (
            <div className="absolute top-3 left-3 rounded bg-slate-900/95 px-3 py-2 text-xs text-slate-300 border border-slate-700">
              No districts returned for state {stateCode}.
            </div>
          )}

          {hoverProps && (
            <div className="pointer-events-none absolute bottom-3 right-3 rounded bg-slate-900/90 px-3 py-1.5 text-xs text-slate-200 border border-slate-700">
              {hoverProps.name} <span className="text-slate-400">({hoverProps.id})</span>
            </div>
          )}
        </main>

        {drawer.open && (
          <aside className="w-80 shrink-0 border-l border-slate-800 bg-slate-900 p-4 overflow-y-auto space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-2">
              <div className="flex gap-2 text-xs">
                {["inspector", "layers", "ai"].map((tab) => (
                  <button
                    key={tab}
                    type="button"
                    onClick={() => openDrawer(tab)}
                    className={`rounded px-2 py-1 capitalize ${
                      drawer.tab === tab
                        ? "bg-sky-500/20 text-sky-300 border border-sky-500/40"
                        : "text-slate-400 hover:text-slate-200"
                    }`}
                  >
                    {tab}
                  </button>
                ))}
              </div>
              <button
                type="button"
                onClick={closeDrawer}
                className="text-xs text-slate-400 hover:text-white"
              >
                ✕
              </button>
            </div>

            {drawer.tab === "layers" && <LayerManager />}
            {drawer.tab === "inspector" && <FeatureInspector selectedFeature={selectedFeature} />}
            {drawer.tab === "ai" && (
              <div className="space-y-3 text-sm">
                <form onSubmit={handleRagSubmit} className="space-y-2">
                  <textarea
                    rows={3}
                    value={ragQuery}
                    onChange={(e) => setRagQuery(e.target.value)}
                    placeholder="Ask about selected district boundaries, risks, or datasets…"
                    className="w-full rounded border border-slate-700 bg-slate-950 p-2 text-xs text-slate-100"
                  />
                  <button
                    type="submit"
                    disabled={ragLoading}
                    className="w-full rounded bg-sky-500 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-50"
                  >
                    {ragLoading ? "Querying…" : "Run Spatial Query"}
                  </button>
                </form>

                {ragResult && (
                  <div className="space-y-2 rounded border border-slate-800 bg-slate-950 p-3 text-xs">
                    <p className="text-slate-200">{ragResult.answer}</p>
                    {ragResult.matchedAoiIds?.length > 0 && (
                      <div className="flex flex-wrap gap-1">
                        {ragResult.matchedAoiIds.map((id) => (
                          <button
                            key={id}
                            type="button"
                            onClick={() => selectDistrict(String(id))}
                            className="rounded bg-sky-500/20 px-2 py-0.5 text-sky-300 hover:bg-sky-500/30"
                          >
                            Fly to AOI {id}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </aside>
        )}
      </div>
    </div>
  );
}