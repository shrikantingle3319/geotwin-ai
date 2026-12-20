import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.data.navi_mumbai_demo import NAVI_MUMBAI_CENTER, NAVI_MUMBAI_DEMO_NODES
from backend.routers.layers import (
    SOURCES,
    get_open_meteo,
    get_open_meteo_aq,
    get_open_meteo_elevation,
    get_sentinel2_catalog,
)

router = APIRouter(prefix="/api/rag", tags=["ai"])


class RagQueryRequest(BaseModel):
    query: str = Field(..., min_length=2, max_length=600)
    selected_aoi_id: Optional[str] = Field(default=None, max_length=100)
    selected_aoi_name: Optional[str] = Field(default=None, max_length=120)
    lat: Optional[float] = Field(default=None, ge=-90, le=90)
    lon: Optional[float] = Field(default=None, ge=-180, le=180)


def _match_sources(query_lower: str) -> List[Dict[str, Any]]:
    hits = []
    for source_id, meta in SOURCES.items():
        haystack = f"{source_id} {meta['name']} {meta['category']} {meta['license']}".lower()
        if any(token in haystack for token in query_lower.split() if len(token) >= 3):
            hits.append({"id": source_id, **meta})
    return hits[:4]


@router.post("/query")
async def query_rag(payload: RagQueryRequest) -> Dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    q = payload.query.strip()
    q_lower = q.lower()
    llm_configured = bool((os.getenv("LLM_API_KEY") or "").strip())
    lat = payload.lat if payload.lat is not None else NAVI_MUMBAI_CENTER["lat"]
    lon = payload.lon if payload.lon is not None else NAVI_MUMBAI_CENTER["lon"]

    citations: List[Dict[str, Any]] = []
    facts: List[str] = []
    matched_aoi_ids: List[str] = []

    if payload.selected_aoi_id:
        matched_aoi_ids.append(str(payload.selected_aoi_id))

    for feature in NAVI_MUMBAI_DEMO_NODES["features"]:
        props = feature["properties"]
        if props["name"].lower() in q_lower or (
            payload.selected_aoi_id and str(feature["id"]) == str(payload.selected_aoi_id)
        ):
            if str(feature["id"]) not in matched_aoi_ids:
                matched_aoi_ids.append(str(feature["id"]))
            facts.append(
                f"{props['name']} is in the Navi Mumbai reference demo layer "
                f"(type: {props['node_type']}, CRS: EPSG:4326, approximate geometry)."
            )
            citations.append(
                {
                    "label": f"GeoTwin Reference Demo ({props['name']})",
                    "license": props["license"],
                    "data_mode": "demo",
                    "timestamp": now_iso,
                }
            )

    if any(k in q_lower for k in ("weather", "temp", "temperature", "rain", "humid", "wind", "climate")):
        weather_env = await get_open_meteo(lat=lat, lon=lon)
        if weather_env.get("status") == "ok" and weather_env.get("data"):
            curr = weather_env["data"].get("current") or {}
            facts.append(
                f"Open-Meteo weather near ({lat:.3f}, {lon:.3f}) at {curr.get('time', 'unknown')}: "
                f"{curr.get('temperature_2m')}°C, humidity {curr.get('relative_humidity_2m')}%, "
                f"precipitation {curr.get('precipitation')} mm, wind {curr.get('wind_speed_10m')} km/h."
            )
            citations.append(
                {
                    "label": weather_env.get("attribution", "Open-Meteo"),
                    "license": weather_env.get("license", "CC-BY-4.0"),
                    "data_mode": weather_env.get("freshness_mode", "live"),
                    "timestamp": weather_env.get("observation_time") or weather_env.get("retrieval_time"),
                }
            )

    if any(k in q_lower for k in ("aqi", "air", "pm2", "pm10", "pollution", "no2", "ozone", "smog")):
        aq_env = await get_open_meteo_aq(lat=lat, lon=lon, hours=24)
        if aq_env.get("status") == "ok" and aq_env.get("data"):
            curr = aq_env["data"].get("current") or {}
            facts.append(
                f"Open-Meteo/CAMS model air quality near ({lat:.3f}, {lon:.3f}) at {curr.get('time', 'unknown')}: "
                f"PM2.5 {curr.get('pm2_5')} µg/m³, PM10 {curr.get('pm10')} µg/m³, "
                f"European AQI {curr.get('european_aqi')} (model estimate, not CPCB sensor telemetry)."
            )
            citations.append(
                {
                    "label": aq_env.get("attribution", "Open-Meteo Air Quality"),
                    "license": aq_env.get("license", "CC-BY-4.0"),
                    "data_mode": aq_env.get("freshness_mode", "live"),
                    "timestamp": aq_env.get("observation_time") or aq_env.get("retrieval_time"),
                }
            )

    if any(k in q_lower for k in ("elevation", "altitude", "height", "dem", "terrain")):
        elev_env = await get_open_meteo_elevation(lat=lat, lon=lon)
        if elev_env.get("status") == "ok" and elev_env.get("data"):
            elev = elev_env["data"].get("elevation_m")
            facts.append(f"Elevation at ({lat:.3f}, {lon:.3f}) is {elev} m (Copernicus DEM GLO-90).")
            citations.append(
                {
                    "label": elev_env.get("attribution", "Open-Meteo Elevation"),
                    "license": elev_env.get("license", "CC-BY-4.0"),
                    "data_mode": elev_env.get("freshness_mode", "live"),
                    "timestamp": elev_env.get("retrieval_time"),
                }
            )

    if any(k in q_lower for k in ("sentinel", "satellite", "copernicus", "imagery", "scene")):
        sat_env = await get_sentinel2_catalog(lat=lat, lon=lon, limit=2)
        items = sat_env.get("data") or []
        if sat_env.get("status") == "ok" and items:
            latest = items[0]
            facts.append(
                f"Latest public Sentinel-2 scene over ({lat:.3f}, {lon:.3f}): {latest.get('name')} "
                f"acquired {latest.get('acquired_start')} (delayed catalog metadata, not real-time imagery)."
            )
            citations.append(
                {
                    "label": sat_env.get("attribution", "Copernicus Data Space"),
                    "license": sat_env.get("license", "Copernicus Open Access"),
                    "data_mode": sat_env.get("freshness_mode", "delayed"),
                    "timestamp": latest.get("acquired_start") or sat_env.get("retrieval_time"),
                }
            )

    for src in _match_sources(q_lower):
        env_key = src.get("env_key")
        configured = True if not env_key else bool((os.getenv(env_key) or "").strip())
        state = "configured (no key required)" if not env_key else ("configured" if configured else f"requires {env_key}")
        facts.append(f"{src['name']} ({src['category']}, {src['license']}): {state}.")
        citations.append(
            {
                "label": f"{src['name']} registry metadata",
                "license": src["license"],
                "data_mode": "metadata",
                "timestamp": now_iso,
            }
        )

    if not facts:
        facts.append(
            "No matching verified data source or observation was triggered for this query. "
            "Try asking about Navi Mumbai weather, AQI/PM2.5, elevation, Sentinel-2 satellite scenes, "
            "or a node (Vashi, Sanpada, Nerul, CBD Belapur, Kharghar, Airoli)."
        )
        citations.append(
            {
                "label": "GeoTwin AI Layer Registry",
                "license": "project-internal",
                "data_mode": "metadata",
                "timestamp": now_iso,
            }
        )

    return {
        "answer": " ".join(facts),
        "mode": "grounded_retrieval_only",
        "llm_configured": llm_configured,
        "matched_aoi_ids": matched_aoi_ids,
        "citations": citations,
        "evidence_graph": [
            {
                "claim": facts[0][:180] if facts else "No claim generated",
                "source": c["label"],
                "data_mode": c["data_mode"],
                "timestamp": c["timestamp"],
                "counterclaim": "Verify against in-situ municipal sensors or official surveys before safety-critical action.",
            }
            for c in citations
        ],
        "note": (
            "LLM_API_KEY is not configured; returning deterministic grounded retrieval over live keyless APIs and registry metadata."
            if not llm_configured
            else "LLM_API_KEY detected; external LLM synthesis adapter is not invoked in MVP safe mode."
        ),
        "generated_at": now_iso,
    }
