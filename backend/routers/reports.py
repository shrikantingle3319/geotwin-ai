import html
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import APIRouter, Query
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from backend.data.navi_mumbai_demo import NAVI_MUMBAI_CENTER
from backend.routers.analytics import get_air_quality_summary, get_ml_readiness, get_weather_summary
from backend.routers.layers import SOURCES, get_open_meteo_elevation, get_sentinel1_catalog, get_sentinel2_catalog

router = APIRouter(prefix="/api", tags=["reports_feedback"])

_FEEDBACK_LOG: list[Dict[str, Any]] = []


class FeedbackRequest(BaseModel):
    category: str = Field(..., pattern="^(map|data|ai|bug|other)$")
    message: str = Field(..., min_length=5, max_length=1000)
    aoi_id: Optional[str] = Field(default=None, max_length=64)


@router.post("/feedback")
def submit_feedback(payload: FeedbackRequest) -> Dict[str, Any]:
    entry = {
        "id": f"fb-{len(_FEEDBACK_LOG) + 1}",
        "category": payload.category,
        "message": payload.message.strip(),
        "aoi_id": payload.aoi_id,
        "status": "logged_in_memory",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "note": "Persist to PostgreSQL or GitHub Issues webhook for production triage.",
    }
    _FEEDBACK_LOG.append(entry)
    return entry


@router.get("/reports/navi-mumbai", response_class=HTMLResponse)
async def export_navi_mumbai_report(
    lat: float = Query(NAVI_MUMBAI_CENTER["lat"], ge=-90, le=90),
    lon: float = Query(NAVI_MUMBAI_CENTER["lon"], ge=-180, le=180),
) -> HTMLResponse:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    weather = await get_weather_summary(lat=lat, lon=lon, hours=24)
    aq = await get_air_quality_summary(lat=lat, lon=lon, hours=24)
    elev = await get_open_meteo_elevation(lat=lat, lon=lon)
    s2 = await get_sentinel2_catalog(lat=lat, lon=lon, limit=3)
    s1 = await get_sentinel1_catalog(lat=lat, lon=lon, limit=3)
    readiness = get_ml_readiness()

    w_mean = (weather.get("metrics") or {}).get("temperature", {}).get("mean", "unavailable")
    w_range = (weather.get("metrics") or {}).get("diurnal_range_c", "unavailable")
    w_heat = (weather.get("metrics") or {}).get("heat_threshold_hours_gte_32c", "unavailable")
    pm_mean = (aq.get("metrics") or {}).get("pm2_5", {}).get("mean", "unavailable")
    pm_curr = (aq.get("current") or {}).get("pm2_5", "unavailable")
    elev_m = (elev.get("data") or {}).get("elevation_m", "unavailable")

    s2_rows = "".join(
        f"<tr><td>{html.escape(str(p.get('name') or ''))}</td><td>{html.escape(str(p.get('acquired_start') or ''))}</td></tr>"
        for p in (s2.get("data") or [])
    ) or "<tr><td colspan='2'>Unavailable</td></tr>"

    s1_rows = "".join(
        f"<tr><td>{html.escape(str(p.get('name') or ''))}</td><td>{html.escape(str(p.get('acquired_start') or ''))}</td></tr>"
        for p in (s1.get("data") or [])
    ) or "<tr><td colspan='2'>Unavailable</td></tr>"

    src_rows = "".join(
        f"<tr><td>{html.escape(m['name'])}</td><td>{html.escape(m['category'])}</td><td>{html.escape(m['license'])}</td><td>{'Key required' if m['requires_key'] else 'Keyless'}</td></tr>"
        for m in SOURCES.values()
    )

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>GeoTwin AI — Navi Mumbai Analytical Report</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; color: #0f172a; max-width: 900px; margin: 32px auto; padding: 0 20px; line-height: 1.5; }}
  h1, h2 {{ color: #0c4a6e; }}
  .meta {{ font-size: 13px; color: #475569; margin-bottom: 24px; }}
  .grid {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin: 16px 0; }}
  .card {{ border: 1px solid #cbd5e1; border-radius: 8px; padding: 12px; background: #f8fafc; }}
  .label {{ font-size: 11px; text-transform: uppercase; color: #64748b; }}
  .val {{ font-size: 20px; font-weight: 700; color: #0f172a; }}
  table {{ width: 100%; border-collapse: collapse; margin: 12px 0 24px; font-size: 13px; }}
  th, td {{ border: 1px solid #cbd5e1; padding: 8px; text-align: left; }}
  th {{ background: #e2e8f0; }}
  .note {{ font-size: 12px; color: #475569; background: #fffbeb; border: 1px solid #fcd34d; padding: 10px; border-radius: 6px; }}
</style>
</head>
<body>
  <h1>GeoTwin AI — Navi Mumbai Analytical Report</h1>
  <div class="meta">Coordinates: {lat:.4f}, {lon:.4f} (EPSG:4326) · Generated: {now_iso} · Software-only MVP</div>
  <div class="grid">
    <div class="card"><div class="label">24h Temp Mean</div><div class="val">{html.escape(str(w_mean))} °C</div></div>
    <div class="card"><div class="label">PM2.5 Current / 24h Mean</div><div class="val">{html.escape(str(pm_curr))} / {html.escape(str(pm_mean))} µg/m³</div></div>
    <div class="card"><div class="label">Elevation (Copernicus DEM)</div><div class="val">{html.escape(str(elev_m))} m</div></div>
  </div>
  <p class="note"><strong>Caveats:</strong> Weather and air-quality metrics are model estimates (Open-Meteo / CAMS), not CPCB reference-grade sensors. Satellite scenes are delayed periodic acquisitions (not real-time imagery). Diurnal range: {html.escape(str(w_range))} °C; hours ≥ 32°C: {html.escape(str(w_heat))}.</p>
  <h2>Latest Sentinel-2 (Optical) Acquisitions</h2>
  <table><thead><tr><th>Product</th><th>Acquired (UTC)</th></tr></thead><tbody>{s2_rows}</tbody></table>
  <h2>Latest Sentinel-1 (SAR Radar) Acquisitions</h2>
  <table><thead><tr><th>Product</th><th>Acquired (UTC)</th></tr></thead><tbody>{s1_rows}</tbody></table>
  <h2>ML & DL Readiness</h2>
  <p><strong>ML Baseline:</strong> {html.escape(readiness['ml_baseline']['status'])} — {html.escape(readiness['ml_baseline']['reason'])}</p>
  <p><strong>Satellite DL:</strong> {html.escape(readiness['dl_satellite']['status'])} — {html.escape(readiness['dl_satellite']['reason'])}</p>
  <h2>Registered Data Sources & Licences</h2>
  <table><thead><tr><th>Source</th><th>Category</th><th>Licence</th><th>Auth</th></tr></thead><tbody>{src_rows}</tbody></table>
</body>
</html>"""
    return HTMLResponse(
        content=doc,
        headers={"Content-Disposition": 'inline; filename="geotwin-navi-mumbai-report.html"'},
    )
