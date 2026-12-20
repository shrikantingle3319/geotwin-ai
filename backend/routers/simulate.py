from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.data.navi_mumbai_demo import NAVI_MUMBAI_DEMO_NODES

router = APIRouter(prefix="/api/simulate", tags=["simulation"])

NODE_PRIORS: Dict[str, Dict[str, float]] = {
    "nm-vashi": {"base_exposure": 0.56, "coastal_factor": 0.72, "veg_baseline": 0.24},
    "nm-sanpada": {"base_exposure": 0.52, "coastal_factor": 0.60, "veg_baseline": 0.28},
    "nm-nerul": {"base_exposure": 0.48, "coastal_factor": 0.65, "veg_baseline": 0.34},
    "nm-belapur": {"base_exposure": 0.50, "coastal_factor": 0.70, "veg_baseline": 0.32},
    "nm-kharghar": {"base_exposure": 0.38, "coastal_factor": 0.25, "veg_baseline": 0.48},
    "nm-airoli": {"base_exposure": 0.58, "coastal_factor": 0.76, "veg_baseline": 0.22},
}


class WhatIfRequest(BaseModel):
    rainfall_delta_pct: float = Field(default=20.0, ge=-30.0, le=100.0)
    vegetation_delta_pct: float = Field(default=-15.0, ge=-50.0, le=30.0)
    urbanization_delta_pct: float = Field(default=10.0, ge=-20.0, le=40.0)
    aoi_id: Optional[str] = Field(default=None, max_length=64)


def _clamp_01(val: float) -> float:
    return round(max(0.0, min(1.0, val)), 3)


def _risk_band(score: float) -> str:
    if score >= 0.7:
        return "High"
    if score >= 0.45:
        return "Moderate"
    return "Low"


@router.post("/what-if")
def run_what_if(payload: WhatIfRequest) -> Dict[str, Any]:
    results: List[Dict[str, Any]] = []
    rain_factor = payload.rainfall_delta_pct / 100.0
    veg_loss_factor = -payload.vegetation_delta_pct / 100.0
    urban_factor = payload.urbanization_delta_pct / 100.0

    for feature in NAVI_MUMBAI_DEMO_NODES["features"]:
        fid = str(feature["id"])
        if payload.aoi_id and fid != payload.aoi_id:
            continue
        name = feature["properties"]["name"]
        prior = NODE_PRIORS.get(fid, {"base_exposure": 0.45, "coastal_factor": 0.5, "veg_baseline": 0.3})
        baseline = _clamp_01(prior["base_exposure"])

        delta = (
            rain_factor * 0.28 * (0.6 + 0.4 * prior["coastal_factor"])
            + veg_loss_factor * 0.20 * (0.5 + 0.5 * prior["veg_baseline"])
            + urban_factor * 0.18
        )
        simulated = _clamp_01(baseline + delta)
        results.append(
            {
                "aoi_id": fid,
                "name": name,
                "baseline_index": baseline,
                "simulated_index": simulated,
                "delta": round(simulated - baseline, 3),
                "baseline_band": _risk_band(baseline),
                "simulated_band": _risk_band(simulated),
            }
        )

    return {
        "status": "ok",
        "model_type": "transparent_parametric_heuristic",
        "data_mode": "demo_simulation",
        "inputs": payload.model_dump(),
        "results": sorted(results, key=lambda r: r["simulated_index"], reverse=True),
        "methodology": (
            "Linear sensitivity heuristic: simulated = clamp(baseline + 0.28*rain*(0.6+0.4*coastal) "
            "+ 0.20*(-veg)*(0.5+0.5*veg_base) + 0.18*urban, 0, 1)."
        ),
        "uncertainty_note": (
            "Illustrative counterfactual stress test using reference node priors — NOT a calibrated "
            "hydrological flood model or official emergency warning."
        ),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }
