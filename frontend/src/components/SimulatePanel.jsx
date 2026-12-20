import { useState } from "react";
import { geotwinClient } from "../api/geotwinClient";

export function SimulatePanel() {
  const [rainfall, setRainfall] = useState(20);
  const [vegetation, setVegetation] = useState(-15);
  const [urbanization, setUrbanization] = useState(10);
  const [simResult, setSimResult] = useState(null);
  const [loading, setLoading] = useState(false);
  const [feedbackMsg, setFeedbackMsg] = useState("");
  const [feedbackStatus, setFeedbackStatus] = useState("");

  const runSimulation = async () => {
    setLoading(true);
    try {
      const res = await geotwinClient.runWhatIf({
        rainfall_delta_pct: rainfall,
        vegetation_delta_pct: vegetation,
        urbanization_delta_pct: urbanization
      });
      setSimResult(res);
    } finally {
      setLoading(false);
    }
  };

  const handleFeedback = async (e) => {
    e.preventDefault();
    if (feedbackMsg.trim().length < 5) return;
    try {
      const res = await geotwinClient.submitFeedback({
        category: "data",
        message: feedbackMsg.trim()
      });
      setFeedbackStatus(`Logged (${res.id})`);
      setFeedbackMsg("");
    } catch {
      setFeedbackStatus("Failed to log feedback");
    }
  };

  return (
    <div className="space-y-4 text-xs text-slate-200">
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h4 className="font-semibold text-white">What-If Scenario Simulator</h4>
          <span className="rounded border border-amber-500/40 bg-amber-500/15 px-1.5 py-0.5 text-[10px] uppercase text-amber-300">
            Heuristic
          </span>
        </div>

        <label className="block space-y-1">
          <div className="flex justify-between text-slate-300">
            <span>Rainfall Change</span>
            <span className="font-mono">{rainfall > 0 ? `+${rainfall}` : rainfall}%</span>
          </div>
          <input
            type="range"
            min="-30"
            max="100"
            step="5"
            value={rainfall}
            onChange={(e) => setRainfall(Number(e.target.value))}
            className="w-full"
          />
        </label>

        <label className="block space-y-1">
          <div className="flex justify-between text-slate-300">
            <span>Vegetation Change</span>
            <span className="font-mono">{vegetation > 0 ? `+${vegetation}` : vegetation}%</span>
          </div>
          <input
            type="range"
            min="-50"
            max="30"
            step="5"
            value={vegetation}
            onChange={(e) => setVegetation(Number(e.target.value))}
            className="w-full"
          />
        </label>

        <label className="block space-y-1">
          <div className="flex justify-between text-slate-300">
            <span>Urbanization Change</span>
            <span className="font-mono">
              {urbanization > 0 ? `+${urbanization}` : urbanization}%
            </span>
          </div>
          <input
            type="range"
            min="-20"
            max="40"
            step="5"
            value={urbanization}
            onChange={(e) => setUrbanization(Number(e.target.value))}
            className="w-full"
          />
        </label>

        <button
          type="button"
          onClick={runSimulation}
          disabled={loading}
          className="w-full rounded bg-sky-500 py-1.5 text-xs font-medium text-slate-950 hover:bg-sky-400 disabled:opacity-50"
        >
          {loading ? "Simulating…" : "Run Counterfactual"}
        </button>

        {simResult && (
          <div className="space-y-2 rounded border border-slate-800 bg-slate-950 p-2.5">
            {simResult.results.map((row) => (
              <div key={row.aoi_id} className="space-y-1">
                <div className="flex justify-between text-[11px]">
                  <span className="font-medium text-slate-100">{row.name}</span>
                  <span className="font-mono text-sky-300">
                    {row.baseline_index} → {row.simulated_index} ({row.simulated_band})
                  </span>
                </div>
                <div className="relative h-2 w-full rounded bg-slate-800 overflow-hidden">
                  <div
                    className="h-full bg-slate-500/70"
                    style={{ width: `${Math.round(row.baseline_index * 100)}%` }}
                  />
                  <div
                    className={`absolute top-0 left-0 h-full ${
                      row.simulated_band === "High"
                        ? "bg-rose-400/80"
                        : row.simulated_band === "Moderate"
                          ? "bg-amber-400/80"
                          : "bg-emerald-400/80"
                    }`}
                    style={{ width: `${Math.round(row.simulated_index * 100)}%` }}
                  />
                </div>
              </div>
            ))}
            <p className="pt-1 text-[10px] text-slate-500">{simResult.uncertainty_note}</p>
          </div>
        )}
      </section>

      <section className="space-y-2 border-t border-slate-800 pt-3">
        <h4 className="font-semibold text-white">Executive Report (FR-13)</h4>
        <a
          href="/api/reports/navi-mumbai"
          target="_blank"
          rel="noreferrer"
          className="block w-full rounded border border-sky-500/50 bg-sky-500/15 py-1.5 text-center text-xs font-medium text-sky-200 hover:bg-sky-500/25"
        >
          Open Printable Navi Mumbai Report
        </a>
      </section>

      <section className="space-y-2 border-t border-slate-800 pt-3">
        <h4 className="font-semibold text-white">Flag Issue / Feedback</h4>
        <form onSubmit={handleFeedback} className="space-y-1.5">
          <textarea
            rows={2}
            value={feedbackMsg}
            onChange={(e) => setFeedbackMsg(e.target.value)}
            placeholder="Flag a classification, data gap, or AI issue…"
            className="w-full rounded border border-slate-700 bg-slate-950 p-2 text-[11px] text-slate-100"
          />
          <button
            type="submit"
            className="w-full rounded border border-slate-700 py-1 text-[11px] hover:bg-slate-800"
          >
            Submit Feedback
          </button>
          {feedbackStatus && <div className="text-[10px] text-emerald-400">{feedbackStatus}</div>}
        </form>
      </section>
    </div>
  );
}
