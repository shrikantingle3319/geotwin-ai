import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.data.navi_mumbai_demo import NAVI_MUMBAI_CENTER, NAVI_MUMBAI_DEMO_NODES
from backend.routers.layers import SOURCES, get_open_meteo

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
                f"{props['name']} is included in the Navi Mumbai reference demo layer "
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
        lat = payload.lat if payload.lat is not None else NAVI_MUMBAI_CENTER["lat"]
        lon = payload.lon if payload.lon is not None else NAVI_MUMBAI_CENTER["lon"]
        weather_env = await get_open_meteo(lat=lat, lon=lon)
        if weather_env.get("status") == "ok" and weather_env.get("data"):
            curr = (weather_env["data"].get("current") or {})
            facts.append(
                f"Latest Open-Meteo model reading near ({lat:.3f}, {lon:.3f}) "
                f"at {curr.get('time', 'unknown')}: temperature {curr.get('temperature_2m')}°C, "
                f"humidity {curr.get('relative_humidity_2m')}%, precipitation {curr.get('precipitation')} mm, "
                f"wind {curr.get('wind_speed_10m')} km/h."
            )
            citations.append(
                {
                    "label": weather_env.get("attribution", "Open-Meteo"),
                    "license": weather_env.get("license", "CC-BY-4.0"),
                    "data_mode": weather_env.get("freshness_mode", "live"),
                    "timestamp": weather_env.get("observation_time") or weather_env.get("retrieval_time"),
                }
            )
        else:
            facts.append("Open-Meteo weather data is currently unreachable; no weather numbers are assumed.")

    source_hits = _match_sources(q_lower)
    for src in source_hits:
        env_key = src.get("env_key")
        configured = True if not env_key else bool((os.getenv(env_key) or "").strip())
        state = "configured" if configured else f"requires {env_key}"
        facts.append(f"{src['name']} ({src['category']}, {src['mode']} mode, {src['license']}): {state}.")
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
            "No matching verified data source or live observation was triggered for this query. "
            "Try asking about Navi Mumbai weather, Open-Meteo, OpenAQ, Copernicus Sentinel, OSM Overpass, "
            "or a specific node (Vashi, Sanpada, Nerul, CBD Belapur, Kharghar, Airoli)."
        )
        citations.append(
            {
                "label": "GeoTwin AI Layer Registry",
                "license": "project-internal",
                "data_mode": "metadata",
                "timestamp": now_iso,
            }
        )

    mode = "grounded_retrieval_only"
    note = (
        "LLM_API_KEY is not configured; returning deterministic grounded retrieval without generative synthesis."
        if not llm_configured
        else "LLM_API_KEY detected; external LLM synthesis adapter is not invoked in MVP safe mode."
    )

    return {
        "answer": " ".join(facts),
        "mode": mode,
        "llm_configured": llm_configured,
        "matched_aoi_ids": matched_aoi_ids,
        "citations": citations,
        "note": note,
        "generated_at": now_iso,
    }
