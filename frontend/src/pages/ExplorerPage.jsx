import { useCallback, useEffect, useMemo, useState } from "react";
import { geotwinClient } from "../api/geotwinClient";
import { AnalyticsPanel } from "../components/AnalyticsPanel";
import { FeatureInspector } from "../components/FeatureInspector";
import { LayerManager } from "../components/LayerManager";
import { MapCanvas } from "../components/MapCanvas";
import { SimulatePanel } from "../components/SimulatePanel";
import { useGeoStore } from "../store/useGeoStore";

export function ExplorerPage() {
  const [districtsGeoJson, setDistrictsGeoJson] = useState({
    type: "FeatureCollection",
    features: []
  });
  const [biodiversityGeoJson, setBiodiversityGeoJson] = useState({
    type: "FeatureCollection",
    features: []
  });
  const [bioEnabled, setBioEnabled] = useState(true);
  const [osmFeature, setOsmFeature] = useState("");
  const [osmGeoJson, setOsmGeoJson] = useState({
    type: "FeatureCollection",
    features: []
  });
  const [dataMode, setDataMode] = useState("live");
  const [status, setStatus] = useState("loading");
  const [errorMsg, setErrorMsg] = useState("");
  const [hoverProps, setHoverProps] = useState(null);
  const [registrySources, setRegistrySources] = useState([]);
  const [weatherSummary, setWeatherSummary] = useState(null);
  const [aqSummary, setAqSummary] = useState(null);
  const [sentinelCatalog, setSentinelCatalog] = useState(null);
  const [mlReadiness, setMlReadiness] = useState(null);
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

  const handleHoverFeature = useCallback((props) => {
    setHoverProps(props);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    geotwinClient
      .fetchHealth(controller.signal)
      .then((data) => setHealth(data))
      .catch((err) => {
        if (err.name !== "AbortError") {
          setHealth({ status: "unreachable", db_status: "unreachable", extensions: {} });
        }
      });

    geotwinClient
      .fetchLayerRegistry(controller.signal)
      .then((res) => setRegistrySources(res?.sources || []))
      .catch(() => {});

    geotwinClient
      .fetchWeatherSummary({ hours: 24, signal: controller.signal })
      .then((res) => setWeatherSummary(res))
      .catch(() => setWeatherSummary({ status: "unavailable", freshness_mode: "unavailable" }));

    geotwinClient
      .fetchAirQualitySummary({ hours: 24, signal: controller.signal })
      .then((res) => setAqSummary(res))
      .catch(() => setAqSummary({ status: "unavailable", freshness_mode: "unavailable" }));

    geotwinClient
      .fetchSentinel2Catalog({ limit: 5, signal: controller.signal })
      .then((res) => setSentinelCatalog(res))
      .catch(() => {});

    geotwinClient
      .fetchMlReadiness(controller.signal)
      .then((res) => setMlReadiness(res))
      .catch(() => {});

    return () => controller.abort();
  }, [setHealth]);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    async function loadBio() {
      if (!bioEnabled) {
        setBiodiversityGeoJson({ type: "FeatureCollection", features: [] });
        return;
      }
      try {
        const res = await geotwinClient.fetchInaturalistGeoJson({
          perPage: 40,
          signal: controller.signal
        });
        if (!cancelled && res?.data) {
          setBiodiversityGeoJson(res.data);
        }
      } catch {
        // Keep map responsive if upstream times out
      }
    }

    loadBio();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [bioEnabled]);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    async function loadOsm() {
      if (!osmFeature) {
        setOsmGeoJson({ type: "FeatureCollection", features: [] });
        return;
      }
      try {
        const res = await geotwinClient.fetchOsmGeoJson({
          feature: osmFeature,
          signal: controller.signal
        });
        if (!cancelled && res?.data) {
          setOsmGeoJson(res.data);
        }
      } catch {
        // Keep map responsive if upstream times out
      }
    }

    loadOsm();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [osmFeature]);

  useEffect(() => {
    const controller = new AbortController();
    let cancelled = false;

    async function loadAoi() {
      try {
        const fc = await geotwinClient.fetchDistricts({
          stateCode,
          simplify,
          signal: controller.signal
        });
        if (cancelled) return;
        setDistrictsGeoJson(fc);
        setDataMode("live");
        setErrorMsg("");
        setStatus(fc.features.length ? "ready" : "empty");
      } catch (err) {
        if (err.name === "AbortError" || cancelled) return;
        try {
          const demo = await geotwinClient.fetchDemoNaviMumbai(controller.signal);
          if (cancelled) return;
          setDistrictsGeoJson(demo);
          setDataMode("demo");
          setErrorMsg(
            "PostGIS unavailable — displaying clearly labelled Navi Mumbai reference demo nodes."
          );
          setStatus("ready");
        } catch (demoErr) {
          if (demoErr.name === "AbortError" || cancelled) return;
          setErrorMsg(err.message || "Failed to load AOI layers");
          setStatus("error");
        }
      }
    }

    loadAoi();
    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [stateCode, simplify]);

  const selectedFeature = useMemo(
    () => districtsGeoJson.features.find((f) => String(f.id) === String(selectedId)) || null,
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
    setRagLoading(true);
    try {
      const res = await geotwinClient.queryRag({
        query: ragQuery.trim(),
        selectedAoiId: selectedId,
        selectedAoiName: selectedFeature?.properties?.name
      });
      setRagResult(res);
    } catch (err) {
      setRagResult({
        answer: `AI query failed: ${err.message}`,
        mode: "error",
        citations: []
      });
    } finally {
      setRagLoading(false);
    }
  };

  const currentTemp = weatherSummary?.series?.[0]?.temperature_2m;
  const currentPm25 = aqSummary?.current?.pm2_5;
  const latestSceneDate = sentinelCatalog?.data?.[0]?.acquired_start?.slice(0, 10);

  return (
    <div className="flex h-screen w-screen flex-col bg-slate-950 text-slate-100 overflow-hidden">
      <header className="flex h-12 shrink-0 items-center justify-between gap-2 border-b border-slate-800 bg-slate-900 px-3 sm:px-4">
        <div className="flex items-center gap-2 sm:gap-3 min-w-0">
          <span className="font-semibold tracking-tight text-sky-400 whitespace-nowrap">
            GeoTwin AI
          </span>
          <span className="hidden md:inline-block rounded bg-slate-800 px-2 py-0.5 text-[11px] font-mono text-slate-300">
            DB: {health.db_status || health.status}
            {health.extensions?.postgis ? ` · postgis ${health.extensions.postgis}` : ""}
            {health.extensions?.vector ? ` · vector ${health.extensions.vector}` : ""}
          </span>
          <span
            className={`rounded border px-1.5 py-0.5 text-[10px] uppercase font-medium ${
              dataMode === "demo"
                ? "border-amber-500/40 bg-amber-500/15 text-amber-300"
                : "border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
            }`}
          >
            {dataMode === "demo" ? "DEMO AOI" : "POSTGIS"}
          </span>
        </div>

        <div className="flex items-center gap-1.5 sm:gap-2">
          <select
            value={selectedId || ""}
            onChange={handleDistrictChange}
            className="max-w-36 sm:max-w-none rounded border border-slate-700 bg-slate-950 px-2 py-1 text-xs"
          >
            <option value="">All AOIs ({districtsGeoJson.features.length})</option>
            {districtsGeoJson.features.map((f) => (
              <option key={f.id} value={f.id}>
                {f.properties.name}
              </option>
            ))}
          </select>

          <button
            type="button"
            onClick={() => openDrawer("layers")}
            className="rounded border border-slate-700 px-2 py-1 text-xs hover:bg-slate-800"
          >
            Layers
          </button>
          <button
            type="button"
            onClick={() => openDrawer("analytics")}
            className="rounded border border-slate-700 px-2 py-1 text-xs hover:bg-slate-800"
          >
            Analytics
          </button>
          <button
            type="button"
            onClick={() => openDrawer("simulate")}
            className="rounded border border-slate-700 px-2 py-1 text-xs hover:bg-slate-800"
          >
            What-If
          </button>
          <button
            type="button"
            onClick={() => openDrawer("ai")}
            className="rounded bg-sky-500 px-2 py-1 text-xs font-medium text-slate-950 hover:bg-sky-400"
          >
            AI
          </button>
        </div>
      </header>

      <div className="flex shrink-0 items-center gap-4 overflow-x-auto border-b border-slate-800/80 bg-slate-900/60 px-4 py-1.5 text-[11px]">
        <div className="flex items-center gap-1.5 whitespace-nowrap">
          <span className="text-slate-400">AOI:</span>
          <span className="font-medium text-slate-100">Navi Mumbai</span>
        </div>
        <div className="flex items-center gap-1.5 whitespace-nowrap">
          <span className="text-slate-400">Temp:</span>
          <span className="font-mono text-sky-300">
            {typeof currentTemp === "number" ? `${currentTemp} °C` : "—"}
          </span>
        </div>
        <div className="flex items-center gap-1.5 whitespace-nowrap">
          <span className="text-slate-400">PM2.5:</span>
          <span className="font-mono text-emerald-300">
            {typeof currentPm25 === "number" ? `${currentPm25} µg/m³` : "—"}
          </span>
        </div>
        <div className="flex items-center gap-1.5 whitespace-nowrap">
          <span className="text-slate-400">Sentinel-2:</span>
          <span className="font-mono text-indigo-300">{latestSceneDate || "—"}</span>
        </div>
        <div className="flex items-center gap-1.5 whitespace-nowrap">
          <span className="text-slate-400">Sources:</span>
          <span className="font-mono text-slate-200">{registrySources.length || "—"}</span>
        </div>
      </div>

      <div className="relative flex flex-1 min-h-0">
        <main className="relative flex-1 min-w-0">
          <MapCanvas
            districtsGeoJson={districtsGeoJson}
            biodiversityGeoJson={biodiversityGeoJson}
            osmGeoJson={osmGeoJson}
            dataMode={dataMode}
            onHoverFeature={handleHoverFeature}
          />

          {status === "loading" && (
            <div className="pointer-events-none absolute top-3 left-3 rounded bg-slate-900/90 px-3 py-1.5 text-xs text-slate-200 border border-slate-700">
              Loading AOI boundaries…
            </div>
          )}

          {errorMsg && status !== "error" && (
            <div className="absolute top-3 left-3 max-w-md rounded bg-amber-950/90 px-3 py-1.5 text-[11px] text-amber-200 border border-amber-700/70">
              {errorMsg}
            </div>
          )}

          {status === "error" && (
            <div className="absolute top-3 left-3 rounded bg-rose-950/95 px-3 py-2 text-xs text-rose-200 border border-rose-700">
              {errorMsg}
            </div>
          )}

          {hoverProps && (
            <div className="pointer-events-none absolute bottom-3 right-3 rounded bg-slate-900/90 px-3 py-1.5 text-xs text-slate-200 border border-slate-700">
              {hoverProps.name}{" "}
              <span className="text-slate-400">
                ({hoverProps.scientific_name || hoverProps.feature_kind || hoverProps.id})
              </span>
            </div>
          )}
        </main>

        {drawer.open && (
          <aside className="w-80 shrink-0 border-l border-slate-800 bg-slate-900 p-4 overflow-y-auto space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-2">
              <div className="flex gap-1.5 text-xs">
                {["inspector", "layers", "analytics", "simulate", "ai"].map((tab) => (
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

            {drawer.tab === "layers" && (
              <LayerManager
                registrySources={registrySources}
                bioEnabled={bioEnabled}
                bioCount={biodiversityGeoJson.features.length}
                onToggleBio={() => setBioEnabled((v) => !v)}
                osmFeature={osmFeature}
                osmCount={osmGeoJson.features.length}
                onSelectOsmFeature={setOsmFeature}
              />
            )}
            {drawer.tab === "inspector" && <FeatureInspector selectedFeature={selectedFeature} />}
            {drawer.tab === "analytics" && (
              <AnalyticsPanel
                weatherSummary={weatherSummary}
                aqSummary={aqSummary}
                sentinelCatalog={sentinelCatalog}
                mlReadiness={mlReadiness}
              />
            )}
            {drawer.tab === "simulate" && <SimulatePanel />}
            {drawer.tab === "ai" && (
              <div className="space-y-3 text-sm">
                <form onSubmit={handleRagSubmit} className="space-y-2">
                  <div className="flex flex-wrap gap-1">
                    {["Navi Mumbai weather", "Current PM2.5 AQI", "Latest Sentinel-2 scene", "Elevation & Sanpada"].map((sample) => (
                      <button
                        key={sample}
                        type="button"
                        onClick={() => setRagQuery(sample)}
                        className="rounded border border-slate-700 bg-slate-950 px-1.5 py-0.5 text-[10px] text-slate-300 hover:border-sky-500"
                      >
                        {sample}
                      </button>
                    ))}
                  </div>
                  <textarea
                    rows={3}
                    value={ragQuery}
                    onChange={(e) => setRagQuery(e.target.value)}
                    placeholder="Ask about Navi Mumbai AQI, weather, elevation, Sentinel-2, or Sanpada…"
                    className="w-full rounded border border-slate-700 bg-slate-950 p-2 text-xs text-slate-100"
                  />
                  <button
                    type="submit"
                    disabled={ragLoading}
                    className="w-full rounded bg-sky-500 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-50"
                  >
                    {ragLoading ? "Querying…" : "Run Grounded Query"}
                  </button>
                </form>

                {ragResult && (
                  <div className="space-y-2 rounded border border-slate-800 bg-slate-950 p-3 text-xs">
                    <div className="flex justify-between text-[10px] uppercase text-slate-400">
                      <span>Mode</span>
                      <span className="text-sky-300">{ragResult.mode}</span>
                    </div>
                    <p className="text-slate-200 leading-relaxed">{ragResult.answer}</p>
                    {ragResult.note && (
                      <p className="text-[11px] text-slate-500">{ragResult.note}</p>
                    )}
                    {ragResult.citations?.length > 0 && (
                      <div className="space-y-1 border-t border-slate-800 pt-2">
                        <div className="text-[10px] uppercase text-slate-400">Citations</div>
                        {ragResult.citations.map((c, idx) => (
                          <div key={idx} className="text-[11px] text-slate-400">
                            • {c.label} ({c.license}, {c.data_mode})
                          </div>
                        ))}
                      </div>
                    )}
                    {ragResult.matched_aoi_ids?.length > 0 && (
                      <div className="flex flex-wrap gap-1 pt-1">
                        {ragResult.matched_aoi_ids.map((id) => (
                          <button
                            key={id}
                            type="button"
                            onClick={() => selectDistrict(String(id))}
                            className="rounded bg-sky-500/20 px-2 py-0.5 text-sky-300 hover:bg-sky-500/30"
                          >
                            Fly to {id}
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