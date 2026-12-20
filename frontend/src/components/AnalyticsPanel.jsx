function Sparkline({ series, field, label, unit, color }) {
  const valid = (series || []).filter((p) => typeof p[field] === "number");
  if (valid.length < 2) return null;

  const vals = valid.map((p) => p[field]);
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const span = Math.max(1, max - min);
  const w = 260;
  const h = 68;
  const pad = 8;

  const points = valid
    .map((p, idx) => {
      const x = pad + (idx / (valid.length - 1)) * (w - pad * 2);
      const y = h - pad - ((p[field] - min) / span) * (h - pad * 2);
      return `${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");

  return (
    <div className="rounded border border-slate-800 bg-slate-950 p-2">
      <div className="mb-1 flex justify-between text-[10px] text-slate-400">
        <span>{label}</span>
        <span>
          {min.toFixed(1)}–{max.toFixed(1)} {unit}
        </span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="w-full h-18" role="img" aria-label={label}>
        <polyline
          fill="none"
          stroke={color}
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          points={points}
        />
      </svg>
    </div>
  );
}

export function AnalyticsPanel({ weatherSummary, aqSummary, sentinelCatalog, mlReadiness }) {
  const scenes = sentinelCatalog?.data || [];

  return (
    <div className="space-y-4 text-xs text-slate-200">
      <section className="space-y-2">
        <div className="flex items-center justify-between">
          <h4 className="font-semibold text-white">Weather Analytics (24h)</h4>
          <span className="rounded border border-slate-700 bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase">
            {weatherSummary?.freshness_mode || "loading"}
          </span>
        </div>

        {weatherSummary?.status === "ok" && weatherSummary.metrics ? (
          <div className="space-y-2">
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded border border-slate-800 bg-slate-950 p-2">
                <div className="text-[10px] text-slate-400">Temp Mean</div>
                <div className="text-sm font-semibold text-sky-300">
                  {weatherSummary.metrics.temperature.mean} °C
                </div>
              </div>
              <div className="rounded border border-slate-800 bg-slate-950 p-2">
                <div className="text-[10px] text-slate-400">Hours ≥ 32°C</div>
                <div className="text-sm font-semibold text-amber-300">
                  {weatherSummary.metrics.heat_threshold_hours_gte_32c} h
                </div>
              </div>
            </div>
            <Sparkline
              series={weatherSummary.series}
              field="temperature_2m"
              label="24h Temp Trend"
              unit="°C"
              color="#38bdf8"
            />
            <p className="text-[10px] text-slate-500">{weatherSummary.limitations}</p>
          </div>
        ) : (
          <p className="text-slate-400">{weatherSummary?.note || "Loading weather…"}</p>
        )}
      </section>

      <section className="space-y-2 border-t border-slate-800 pt-3">
        <div className="flex items-center justify-between">
          <h4 className="font-semibold text-white">Air Quality (24h Model)</h4>
          <span className="rounded border border-slate-700 bg-slate-800 px-1.5 py-0.5 text-[10px] uppercase">
            {aqSummary?.freshness_mode || "loading"}
          </span>
        </div>

        {aqSummary?.status === "ok" && aqSummary.metrics ? (
          <div className="space-y-2">
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded border border-slate-800 bg-slate-950 p-2">
                <div className="text-[10px] text-slate-400">PM2.5 Mean</div>
                <div className="text-sm font-semibold text-emerald-300">
                  {aqSummary.metrics.pm2_5.mean} µg/m³
                </div>
              </div>
              <div className="rounded border border-slate-800 bg-slate-950 p-2">
                <div className="text-[10px] text-slate-400">PM2.5 &gt; 15 µg/m³</div>
                <div className="text-sm font-semibold text-amber-300">
                  {aqSummary.metrics.hours_pm2_5_gt_15} h
                </div>
              </div>
            </div>
            <Sparkline
              series={aqSummary.series}
              field="pm2_5"
              label="24h PM2.5 Trend"
              unit="µg/m³"
              color="#34d399"
            />
            <p className="text-[10px] text-slate-500">{aqSummary.limitations}</p>
          </div>
        ) : (
          <p className="text-slate-400">{aqSummary?.note || "Loading air quality…"}</p>
        )}
      </section>

      <section className="space-y-2 border-t border-slate-800 pt-3">
        <div className="flex items-center justify-between">
          <h4 className="font-semibold text-white">Sentinel-2 Acquisitions</h4>
          <span className="rounded border border-indigo-500/40 bg-indigo-500/15 px-1.5 py-0.5 text-[10px] uppercase text-indigo-300">
            {sentinelCatalog?.freshness_mode || "loading"}
          </span>
        </div>
        {scenes.length > 0 ? (
          <ul className="space-y-1.5">
            {scenes.slice(0, 3).map((s) => (
              <li
                key={s.id}
                className="rounded border border-slate-800 bg-slate-950 p-2 text-[10px] space-y-0.5"
              >
                <div className="font-mono text-slate-200 truncate">{s.name}</div>
                <div className="text-slate-400">
                  Acquired: {(s.acquired_start || "").slice(0, 16).replace("T", " ")} UTC
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-slate-400">No Sentinel-2 catalog scenes loaded.</p>
        )}
      </section>

      <section className="space-y-2 border-t border-slate-800 pt-3">
        <h4 className="font-semibold text-white">ML & DL Pipeline Status</h4>
        {mlReadiness ? (
          <div className="space-y-2">
            <div className="rounded border border-slate-800 bg-slate-950 p-2 space-y-1">
              <div className="flex justify-between">
                <span className="font-medium">ML Baseline</span>
                <span className="text-[10px] uppercase text-amber-300">
                  {mlReadiness.ml_baseline?.status}
                </span>
              </div>
              <p className="text-[10px] text-slate-400">{mlReadiness.ml_baseline?.reason}</p>
            </div>
            <div className="rounded border border-slate-800 bg-slate-950 p-2 space-y-1">
              <div className="flex justify-between">
                <span className="font-medium">Satellite DL</span>
                <span className="text-[10px] uppercase text-indigo-300">
                  {mlReadiness.dl_satellite?.status}
                </span>
              </div>
              <p className="text-[10px] text-slate-400">{mlReadiness.dl_satellite?.reason}</p>
            </div>
          </div>
        ) : (
          <p className="text-slate-500">Checking readiness…</p>
        )}
      </section>
    </div>
  );
}
