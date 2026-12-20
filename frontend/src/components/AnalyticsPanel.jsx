function TempSparkline({ series }) {
  const valid = (series || []).filter((p) => typeof p.temperature_2m === "number");
  if (valid.length < 2) return null;

  const temps = valid.map((p) => p.temperature_2m);
  const min = Math.min(...temps);
  const max = Math.max(...temps);
  const span = Math.max(1, max - min);
  const w = 260;
  const h = 72;
  const pad = 8;

  const points = valid
    .map((p, idx) => {
      const x = pad + (idx / (valid.length - 1)) * (w - pad * 2);
      const y = h - pad - ((p.temperature_2m - min) / span) * (h - pad * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <div className="rounded border border-slate-800 bg-slate-950 p-2">
      <div className="mb-1 flex justify-between text-[10px] text-slate-400">
        <span>24h Temp Trend (°C)</span>
        <span>
          {min.toFixed(1)}–{max.toFixed(1)}°C
        </span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-20" role="img" aria-label="24h temperature trend">
        <polyline
          fill="none"
          stroke="#38bdf8"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          points={points}
        />
      </svg>
    </div>
  );
}

export function AnalyticsPanel({ weatherSummary, mlReadiness }) {
  return (
    <div className="space-y-4 text-xs text-slate-200">
      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h4 className="font-semibold text-white">Navi Mumbai Weather Analytics</h4>
          <span className="rounded border border-slate-700 bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase">
            {weatherSummary?.freshness_mode || "loading"}
          </span>
        </div>

        {!weatherSummary && <p className="text-slate-400">Loading forecast analytics…</p>}

        {weatherSummary?.status === "unavailable" && (
          <div className="rounded border border-amber-700/60 bg-amber-950/40 p-2.5 text-amber-200">
            {weatherSummary.note || "Upstream weather API unreachable."}
          </div>
        )}

        {weatherSummary?.status === "ok" && weatherSummary.metrics && (
          <div className="space-y-2">
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded border border-slate-800 bg-slate-950 p-2">
                <div className="text-[10px] text-slate-400">Temp Mean</div>
                <div className="text-sm font-semibold text-sky-300">
                  {weatherSummary.metrics.temperature.mean} °C
                </div>
              </div>
              <div className="rounded border border-slate-800 bg-slate-950 p-2">
                <div className="text-[10px] text-slate-400">Diurnal Range</div>
                <div className="text-sm font-semibold text-sky-300">
                  {weatherSummary.metrics.diurnal_range_c} °C
                </div>
              </div>
              <div className="rounded border border-slate-800 bg-slate-950 p-2">
                <div className="text-[10px] text-slate-400">Precipitation</div>
                <div className="text-sm font-semibold text-emerald-300">
                  {weatherSummary.metrics.total_precipitation_mm} mm
                </div>
              </div>
              <div className="rounded border border-slate-800 bg-slate-950 p-2">
                <div className="text-[10px] text-slate-400">Hours ≥ 32°C</div>
                <div className="text-sm font-semibold text-amber-300">
                  {weatherSummary.metrics.heat_threshold_hours_gte_32c} h
                </div>
              </div>
            </div>

            <TempSparkline series={weatherSummary.series} />

            <p className="text-[11px] text-slate-400 leading-relaxed">
              <strong className="text-slate-300">Methodology:</strong> {weatherSummary.methodology}
            </p>
            <p className="text-[11px] text-slate-500 leading-relaxed">
              <strong className="text-slate-400">Limitations:</strong> {weatherSummary.limitations}
            </p>
            <div className="text-[10px] text-slate-500">
              {weatherSummary.attribution} · {weatherSummary.time_range?.hours}h window
            </div>
          </div>
        )}
      </section>

      <section className="space-y-2 border-t border-slate-800 pt-3">
        <h4 className="font-semibold text-white">ML & Satellite DL Readiness</h4>
        {mlReadiness ? (
          <div className="space-y-2">
            <div className="rounded border border-slate-800 bg-slate-950 p-2.5 space-y-1">
              <div className="flex justify-between">
                <span className="font-medium text-slate-200">Classical ML Baseline</span>
                <span className="text-[10px] uppercase text-amber-300">
                  {mlReadiness.ml_baseline?.status}
                </span>
              </div>
              <p className="text-[11px] text-slate-400">{mlReadiness.ml_baseline?.reason}</p>
            </div>
            <div className="rounded border border-slate-800 bg-slate-950 p-2.5 space-y-1">
              <div className="flex justify-between">
                <span className="font-medium text-slate-200">Satellite DL Pipeline</span>
                <span className="text-[10px] uppercase text-indigo-300">
                  {mlReadiness.dl_satellite?.status}
                </span>
              </div>
              <p className="text-[11px] text-slate-400">{mlReadiness.dl_satellite?.reason}</p>
            </div>
          </div>
        ) : (
          <p className="text-slate-500">Checking pipeline readiness…</p>
        )}
      </section>
    </div>
  );
}
