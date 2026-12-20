from datetime import datetime, timezone
from statistics import mean
from typing import Any, Dict, List

from fastapi import APIRouter, Query

from backend.data.navi_mumbai_demo import NAVI_MUMBAI_CENTER
from backend.routers.layers import get_open_meteo_aq, get_open_meteo_forecast

router = APIRouter(prefix="/api/analytics", tags=["analytics"])


def _safe_stats(values: List[float]) -> Dict[str, Any]:
    clean = [float(v) for v in values if v is not None]
    if not clean:
        return {"min": None, "max": None, "mean": None, "count": 0}
    return {
        "min": round(min(clean), 2),
        "max": round(max(clean), 2),
        "mean": round(mean(clean), 2),
        "count": len(clean),
    }


@router.get("/navi-mumbai/weather-summary")
async def get_weather_summary(
    lat: float = Query(NAVI_MUMBAI_CENTER["lat"], ge=-90, le=90),
    lon: float = Query(NAVI_MUMBAI_CENTER["lon"], ge=-180, le=180),
    hours: int = Query(24, ge=6, le=72),
) -> Dict[str, Any]:
    forecast_env = await get_open_meteo_forecast(lat=lat, lon=lon, hours=hours)
    if forecast_env.get("status") != "ok" or not forecast_env.get("data"):
        return {
            "status": "unavailable",
            "freshness_mode": forecast_env.get("freshness_mode", "unavailable"),
            "location": {"name": "Navi Mumbai AOI", "lat": lat, "lon": lon},
            "error": forecast_env.get("error"),
            "note": forecast_env.get("note") or "Weather analytics unavailable while upstream API is unreachable.",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "metrics": None,
            "series": [],
        }

    data = forecast_env["data"]
    hourly = data.get("hourly") or {}
    units = data.get("hourly_units") or {}
    times = hourly.get("time") or []
    temps = hourly.get("temperature_2m") or []
    humidity = hourly.get("relative_humidity_2m") or []
    precip = hourly.get("precipitation") or []
    wind = hourly.get("wind_speed_10m") or []

    temp_stats = _safe_stats(temps)
    hum_stats = _safe_stats(humidity)
    wind_stats = _safe_stats(wind)
    total_precip = round(sum(float(v) for v in precip if v is not None), 2) if precip else 0.0
    diurnal_range = (
        round(temp_stats["max"] - temp_stats["min"], 2)
        if temp_stats["max"] is not None and temp_stats["min"] is not None
        else None
    )
    heat_hours = sum(1 for v in temps if v is not None and float(v) >= 32.0)

    series = [
        {
            "time": times[i],
            "temperature_2m": temps[i] if i < len(temps) else None,
            "relative_humidity_2m": humidity[i] if i < len(humidity) else None,
            "precipitation": precip[i] if i < len(precip) else None,
            "wind_speed_10m": wind[i] if i < len(wind) else None,
        }
        for i in range(len(times))
    ]

    return {
        "status": "ok",
        "freshness_mode": forecast_env.get("freshness_mode", "live"),
        "location": {
            "name": "Navi Mumbai AOI",
            "lat": data.get("latitude", lat),
            "lon": data.get("longitude", lon),
            "timezone": data.get("timezone", "Asia/Kolkata"),
        },
        "time_range": {
            "start": times[0] if times else None,
            "end": times[-1] if times else None,
            "hours": len(times),
        },
        "units": {
            "temperature_2m": units.get("temperature_2m", "°C"),
            "relative_humidity_2m": units.get("relative_humidity_2m", "%"),
            "precipitation": units.get("precipitation", "mm"),
            "wind_speed_10m": units.get("wind_speed_10m", "km/h"),
        },
        "metrics": {
            "temperature": temp_stats,
            "diurnal_range_c": diurnal_range,
            "heat_threshold_hours_gte_32c": heat_hours,
            "humidity": hum_stats,
            "wind_speed": wind_stats,
            "total_precipitation_mm": total_precip,
        },
        "series": series,
        "methodology": (
            "Descriptive aggregation (min, max, arithmetic mean, diurnal range, cumulative precipitation, "
            "and count of hours >= 32.0 °C) over Open-Meteo hourly model forecast values."
        ),
        "limitations": (
            "Derived from gridded numerical weather model output, not in-situ municipal sensors. "
            "Not intended for safety-critical warnings or emergency dispatch."
        ),
        "attribution": forecast_env.get("attribution"),
        "license": forecast_env.get("license"),
        "retrieval_time": forecast_env.get("retrieval_time"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/navi-mumbai/air-quality-summary")
async def get_air_quality_summary(
    lat: float = Query(NAVI_MUMBAI_CENTER["lat"], ge=-90, le=90),
    lon: float = Query(NAVI_MUMBAI_CENTER["lon"], ge=-180, le=180),
    hours: int = Query(24, ge=6, le=72),
) -> Dict[str, Any]:
    aq_env = await get_open_meteo_aq(lat=lat, lon=lon, hours=hours)
    if aq_env.get("status") != "ok" or not aq_env.get("data"):
        return {
            "status": "unavailable",
            "freshness_mode": aq_env.get("freshness_mode", "unavailable"),
            "location": {"name": "Navi Mumbai AOI", "lat": lat, "lon": lon},
            "error": aq_env.get("error"),
            "note": aq_env.get("note") or "Air quality analytics unavailable.",
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "metrics": None,
            "current": None,
            "series": [],
        }

    data = aq_env["data"]
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    pm25 = hourly.get("pm2_5") or []
    pm10 = hourly.get("pm10") or []
    eaqi = hourly.get("european_aqi") or []

    pm25_stats = _safe_stats(pm25)
    pm10_stats = _safe_stats(pm10)
    eaqi_stats = _safe_stats(eaqi)
    who_exceedance_hours = sum(1 for v in pm25 if v is not None and float(v) > 15.0)

    series = [
        {
            "time": times[i],
            "pm2_5": pm25[i] if i < len(pm25) else None,
            "pm10": pm10[i] if i < len(pm10) else None,
            "european_aqi": eaqi[i] if i < len(eaqi) else None,
        }
        for i in range(len(times))
    ]

    return {
        "status": "ok",
        "freshness_mode": aq_env.get("freshness_mode", "live"),
        "location": {
            "name": "Navi Mumbai AOI",
            "lat": data.get("latitude", lat),
            "lon": data.get("longitude", lon),
            "timezone": data.get("timezone", "Asia/Kolkata"),
        },
        "time_range": {
            "start": times[0] if times else None,
            "end": times[-1] if times else None,
            "hours": len(times),
        },
        "current": data.get("current") or {},
        "units": data.get("hourly_units") or {"pm2_5": "µg/m³", "pm10": "µg/m³", "european_aqi": "EAQI"},
        "metrics": {
            "pm2_5": pm25_stats,
            "pm10": pm10_stats,
            "european_aqi": eaqi_stats,
            "hours_pm2_5_gt_15": who_exceedance_hours,
        },
        "series": series,
        "methodology": (
            "Descriptive statistics over Open-Meteo/CAMS hourly atmospheric model output, plus count of hours "
            "exceeding 15 µg/m³ PM2.5 (WHO 2021 24-hour reference threshold shown for context only)."
        ),
        "limitations": (
            "Model-derived atmospheric estimate, not CPCB/MPCB reference-grade ground monitor data. "
            "Connect OPENAQ_API_KEY or DATA_GOV_IN_API_KEY for station observations."
        ),
        "attribution": aq_env.get("attribution"),
        "license": aq_env.get("license"),
        "retrieval_time": aq_env.get("retrieval_time"),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


@router.get("/ml-readiness")
def get_ml_readiness() -> Dict[str, Any]:
    return {
        "ml_baseline": {
            "status": "not_trained",
            "reason": (
                "No historical labeled target dataset (e.g., multi-year CPCB/OpenAQ station PM2.5/AQI "
                "series joined to meteorological covariates) is committed or loaded in PostGIS yet."
            ),
            "recommended_baseline": "scikit-learn Ridge / HistGradientBoostingRegressor on time-split station records",
            "required_inputs": [
                "Timestamped ground-station PM2.5/NO2 observations (OpenAQ v3 or CPCB)",
                "Aligned hourly meteorological features (Open-Meteo archive)",
                "Time-based train/validation/test split (no random leakage)",
            ],
            "metrics": None,
        },
        "dl_satellite": {
            "status": "catalog_live_tiles_pending",
            "reason": (
                "Public Copernicus Data Space Sentinel-2 acquisition metadata is live (no key required). "
                "Raster tile downloads and DL segmentation still require CDSE credentials and labeled patches."
            ),
            "required_env": ["COPERNICUS_CLIENT_ID", "COPERNICUS_CLIENT_SECRET", "COPERNICUS_BASE_URL"],
            "recommended_stack": "STAC/OData search -> COG windowed reads (Rasterio) -> PyTorch segmentation baseline",
            "metrics": None,
        },
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }
