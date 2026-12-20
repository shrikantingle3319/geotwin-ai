import asyncio
import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

import httpx
from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/layers", tags=["layers"])

TIMEOUT = httpx.Timeout(20.0, connect=8.0)
CACHE_TTL_SECONDS = 300
MAX_RETRIES = 2
_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}

SOURCES: Dict[str, Dict[str, Any]] = {
    "open_meteo": {
        "name": "Open-Meteo Weather",
        "category": "weather",
        "mode": "live",
        "requires_key": False,
        "license": "CC-BY-4.0",
        "attribution": "Weather data by Open-Meteo.com (CC BY 4.0)",
        "docs_url": "https://open-meteo.com/en/docs",
    },
    "openaq": {
        "name": "OpenAQ Air Quality",
        "category": "air_quality",
        "mode": "live",
        "requires_key": True,
        "env_key": "OPENAQ_API_KEY",
        "license": "CC-BY-4.0",
        "attribution": "OpenAQ",
        "docs_url": "https://docs.openaq.org/",
    },
    "osm_overpass": {
        "name": "OpenStreetMap Overpass",
        "category": "infrastructure",
        "mode": "live",
        "requires_key": False,
        "license": "ODbL",
        "attribution": "© OpenStreetMap contributors",
        "docs_url": "https://wiki.openstreetmap.org/wiki/Overpass_API",
    },
    "gbif": {
        "name": "GBIF Species Occurrences",
        "category": "biodiversity",
        "mode": "live",
        "requires_key": False,
        "license": "CC-BY-4.0 / CC0",
        "attribution": "GBIF.org",
        "docs_url": "https://techdocs.gbif.org/en/openapi/",
    },
    "inaturalist": {
        "name": "iNaturalist Observations",
        "category": "biodiversity",
        "mode": "live",
        "requires_key": False,
        "license": "CC-BY-NC / varies",
        "attribution": "iNaturalist",
        "docs_url": "https://api.inaturalist.org/v1/docs/",
    },
    "ebird": {
        "name": "eBird Observations",
        "category": "biodiversity",
        "mode": "live",
        "requires_key": True,
        "env_key": "EBIRD_API_TOKEN",
        "license": "eBird Terms",
        "attribution": "Cornell Lab of Ornithology (eBird)",
        "docs_url": "https://documenter.getpostman.com/view/664302/S1ENwy59",
    },
    "gfw": {
        "name": "Global Forest Watch",
        "category": "forests",
        "mode": "etl",
        "requires_key": True,
        "env_key": "GFW_API_KEY",
        "license": "CC-BY-4.0",
        "attribution": "Global Forest Watch",
        "docs_url": "https://data-api.globalforestwatch.org/",
    },
    "copernicus": {
        "name": "Copernicus Data Space (Sentinel)",
        "category": "satellite",
        "mode": "tiles",
        "requires_key": True,
        "env_key": "COPERNICUS_CLIENT_ID",
        "alt_env_keys": ["CDSE_CLIENT_ID"],
        "license": "Copernicus Open Access",
        "attribution": "ESA / Copernicus Data Space Ecosystem",
        "docs_url": "https://documentation.dataspace.copernicus.eu/",
    },
    "gee": {
        "name": "Google Earth Engine",
        "category": "satellite",
        "mode": "tiles",
        "requires_key": True,
        "env_key": "GEE_SERVICE_ACCOUNT",
        "license": "Dataset-specific",
        "attribution": "Google Earth Engine",
        "docs_url": "https://developers.google.com/earth-engine",
    },
    "india_wris": {
        "name": "India-WRIS Water Resources",
        "category": "water",
        "mode": "etl",
        "requires_key": False,
        "license": "GODL-India",
        "attribution": "India-WRIS / CWC",
        "docs_url": "https://indiawris.gov.in/",
    },
    "cpcb": {
        "name": "CPCB National AQI",
        "category": "air_quality",
        "mode": "etl",
        "requires_key": True,
        "env_key": "DATA_GOV_IN_API_KEY",
        "license": "GODL-India",
        "attribution": "CPCB / data.gov.in",
        "docs_url": "https://data.gov.in/",
    },
}


def _env_value(meta: Dict[str, Any]) -> str:
    keys = []
    if meta.get("env_key"):
        keys.append(meta["env_key"])
    keys.extend(meta.get("alt_env_keys") or [])
    for key in keys:
        val = (os.getenv(key) or "").strip()
        if val:
            return val
    return ""


def _envelope(
    source_id: str,
    data: Any,
    status: str = "ok",
    note: Optional[str] = None,
    freshness_mode: str = "live",
    observation_time: Optional[str] = None,
    latency_ms: Optional[float] = None,
    error: Optional[str] = None,
) -> Dict[str, Any]:
    meta = SOURCES[source_id]
    now_iso = datetime.now(timezone.utc).isoformat()
    return {
        "source_id": source_id,
        "name": meta["name"],
        "category": meta["category"],
        "mode": meta["mode"],
        "freshness_mode": freshness_mode,
        "status": status,
        "license": meta["license"],
        "attribution": meta["attribution"],
        "docs_url": meta.get("docs_url"),
        "observation_time": observation_time,
        "retrieval_time": now_iso,
        "fetched_at": now_iso,
        "latency_ms": round(latency_ms, 1) if latency_ms is not None else None,
        "note": note,
        "error": error,
        "data": data,
    }


def _cache_get(key: str) -> Optional[Dict[str, Any]]:
    entry = _CACHE.get(key)
    if not entry:
        return None
    expires_at, payload = entry
    if time.monotonic() > expires_at:
        _CACHE.pop(key, None)
        return None
    return {**payload, "freshness_mode": "cached"}


def _cache_set(key: str, payload: Dict[str, Any], ttl: int = CACHE_TTL_SECONDS) -> None:
    _CACHE[key] = (time.monotonic() + ttl, payload)


async def _request_with_retry(
    method: str,
    url: str,
    *,
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    data: Optional[Dict[str, Any]] = None,
) -> Tuple[httpx.Response, float]:
    started = time.perf_counter()
    last_exc: Optional[Exception] = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            async with httpx.AsyncClient(timeout=TIMEOUT) as client:
                if method == "POST":
                    res = await client.post(url, data=data, headers=headers)
                else:
                    res = await client.get(url, params=params, headers=headers)
            if res.status_code in (429, 502, 503, 504) and attempt < MAX_RETRIES:
                await asyncio.sleep(0.4 * (2**attempt))
                continue
            return res, (time.perf_counter() - started) * 1000
        except (httpx.TimeoutException, httpx.TransportError) as exc:
            last_exc = exc
            if attempt < MAX_RETRIES:
                await asyncio.sleep(0.4 * (2**attempt))
                continue
    raise last_exc or RuntimeError("Upstream request failed")


def _openaq_headers() -> Dict[str, str]:
    api_key = (os.getenv("OPENAQ_API_KEY") or "").strip()
    return {"X-API-Key": api_key} if api_key else {}


async def _fetch_openaq_latest(location_id: int) -> Dict[str, Any]:
    headers = _openaq_headers()
    if not headers:
        return _envelope(
            "openaq",
            [],
            status="missing_api_key",
            freshness_mode="unavailable",
            note="Set OPENAQ_API_KEY in .env to enable live OpenAQ observations.",
        )

    cache_key = f"openaq:latest:{location_id}"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    url = f"https://api.openaq.org/v3/locations/{location_id}/latest"
    try:
        res, latency_ms = await _request_with_retry("GET", url, headers=headers)
    except Exception as exc:
        return _envelope(
            "openaq",
            [],
            status="upstream_error",
            freshness_mode="unavailable",
            error=str(exc)[:300],
            note="OpenAQ upstream request failed or timed out.",
        )

    if res.status_code >= 400:
        raise HTTPException(
            status_code=res.status_code,
            detail={"upstream": "openaq", "location_id": location_id, "body": res.text[:500]},
        )
    env = _envelope("openaq", res.json(), latency_ms=latency_ms)
    _cache_set(cache_key, env)
    return env


@router.get("/registry")
def get_registry() -> Dict[str, Any]:
    items = []
    for source_id, meta in SOURCES.items():
        env_key = meta.get("env_key")
        configured = True if not env_key else bool(_env_value(meta))
        items.append(
            {
                "id": source_id,
                "name": meta["name"],
                "category": meta["category"],
                "mode": meta["mode"],
                "requires_key": meta["requires_key"],
                "configured": configured,
                "env_key": env_key,
                "license": meta["license"],
                "attribution": meta["attribution"],
                "docs_url": meta.get("docs_url"),
            }
        )
    return {"count": len(items), "sources": items}


@router.get("/open_meteo")
async def get_open_meteo(
    lat: float = Query(19.0330, ge=-90, le=90),
    lon: float = Query(73.0297, ge=-180, le=180),
) -> Dict[str, Any]:
    cache_key = f"open_meteo:{lat:.4f}:{lon:.4f}"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code",
        "timezone": "Asia/Kolkata",
    }
    try:
        res, latency_ms = await _request_with_retry("GET", url, params=params)
        res.raise_for_status()
        payload = res.json()
    except Exception as exc:
        return _envelope(
            "open_meteo",
            None,
            status="upstream_error",
            freshness_mode="unavailable",
            error=str(exc)[:300],
            note="Unable to reach Open-Meteo API right now.",
        )

    obs_time = (payload.get("current") or {}).get("time")
    env = _envelope(
        "open_meteo",
        payload,
        freshness_mode="live",
        observation_time=obs_time,
        latency_ms=latency_ms,
    )
    _cache_set(cache_key, env)
    return env


@router.get("/open_meteo/forecast")
async def get_open_meteo_forecast(
    lat: float = Query(19.0330, ge=-90, le=90),
    lon: float = Query(73.0297, ge=-180, le=180),
    hours: int = Query(24, ge=6, le=72),
) -> Dict[str, Any]:
    cache_key = f"open_meteo_forecast:{lat:.4f}:{lon:.4f}:{hours}"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m",
        "forecast_days": max(1, (hours + 23) // 24),
        "timezone": "Asia/Kolkata",
    }
    try:
        res, latency_ms = await _request_with_retry("GET", url, params=params)
        res.raise_for_status()
        payload = res.json()
    except Exception as exc:
        return _envelope(
            "open_meteo",
            None,
            status="upstream_error",
            freshness_mode="unavailable",
            error=str(exc)[:300],
            note="Unable to fetch hourly forecast from Open-Meteo.",
        )

    hourly = payload.get("hourly") or {}
    times = (hourly.get("time") or [])[:hours]
    sliced = {
        "latitude": payload.get("latitude"),
        "longitude": payload.get("longitude"),
        "timezone": payload.get("timezone"),
        "hourly_units": payload.get("hourly_units") or {},
        "hourly": {
            "time": times,
            "temperature_2m": (hourly.get("temperature_2m") or [])[:hours],
            "relative_humidity_2m": (hourly.get("relative_humidity_2m") or [])[:hours],
            "precipitation": (hourly.get("precipitation") or [])[:hours],
            "wind_speed_10m": (hourly.get("wind_speed_10m") or [])[:hours],
        },
    }
    env = _envelope(
        "open_meteo",
        sliced,
        freshness_mode="live",
        observation_time=times[0] if times else None,
        latency_ms=latency_ms,
        note="Model forecast series from Open-Meteo (not ground-sensor telemetry).",
    )
    _cache_set(cache_key, env)
    return env


@router.get("/openaq")
async def get_openaq(
    lat: float = Query(19.0330, ge=-90, le=90),
    lon: float = Query(73.0297, ge=-180, le=180),
    radius_m: int = Query(25000, ge=100, le=25000),
) -> Dict[str, Any]:
    headers = _openaq_headers()
    if not headers:
        return _envelope(
            "openaq",
            [],
            status="missing_api_key",
            freshness_mode="unavailable",
            note="Set OPENAQ_API_KEY in .env",
        )

    cache_key = f"openaq:loc:{lat:.4f}:{lon:.4f}:{radius_m}"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    url = "https://api.openaq.org/v3/locations"
    params = {"coordinates": f"{lat},{lon}", "radius": radius_m, "limit": 20}
    try:
        res, latency_ms = await _request_with_retry("GET", url, params=params, headers=headers)
        res.raise_for_status()
        payload = res.json()
    except Exception as exc:
        return _envelope(
            "openaq",
            [],
            status="upstream_error",
            freshness_mode="unavailable",
            error=str(exc)[:300],
        )
    env = _envelope("openaq", payload, latency_ms=latency_ms)
    _cache_set(cache_key, env)
    return env


@router.get("/openaq/latest")
async def get_openaq_latest(location_id: int = Query(..., ge=1)) -> Dict[str, Any]:
    return await _fetch_openaq_latest(location_id)


@router.get("/openaq/locations/{location_id}/latest")
async def get_openaq_location_latest(location_id: int) -> Dict[str, Any]:
    return await _fetch_openaq_latest(location_id)


@router.get("/gbif")
async def get_gbif(
    min_lat: float = Query(..., ge=-90, le=90),
    max_lat: float = Query(..., ge=-90, le=90),
    min_lon: float = Query(..., ge=-180, le=180),
    max_lon: float = Query(..., ge=-180, le=180),
    limit: int = Query(50, ge=1, le=300),
) -> Dict[str, Any]:
    url = "https://api.gbif.org/v1/occurrence/search"
    params = {
        "decimalLatitude": f"{min_lat},{max_lat}",
        "decimalLongitude": f"{min_lon},{max_lon}",
        "hasCoordinate": "true",
        "limit": limit,
    }
    try:
        res, latency_ms = await _request_with_retry("GET", url, params=params)
        res.raise_for_status()
        return _envelope(
            "gbif",
            res.json(),
            latency_ms=latency_ms,
            note="Observation records only, not a complete species census.",
        )
    except Exception as exc:
        return _envelope(
            "gbif",
            None,
            status="upstream_error",
            freshness_mode="unavailable",
            error=str(exc)[:300],
        )


@router.get("/inaturalist")
async def get_inaturalist(
    min_lat: float = Query(..., ge=-90, le=90),
    max_lat: float = Query(..., ge=-90, le=90),
    min_lon: float = Query(..., ge=-180, le=180),
    max_lon: float = Query(..., ge=-180, le=180),
    per_page: int = Query(30, ge=1, le=100),
) -> Dict[str, Any]:
    url = "https://api.inaturalist.org/v1/observations"
    params = {
        "swlat": min_lat,
        "nelat": max_lat,
        "swlng": min_lon,
        "nelng": max_lon,
        "per_page": per_page,
    }
    try:
        res, latency_ms = await _request_with_retry("GET", url, params=params)
        res.raise_for_status()
        return _envelope(
            "inaturalist",
            res.json(),
            latency_ms=latency_ms,
            note="Observation records only, not a complete species census.",
        )
    except Exception as exc:
        return _envelope(
            "inaturalist",
            None,
            status="upstream_error",
            freshness_mode="unavailable",
            error=str(exc)[:300],
        )


@router.get("/ebird")
async def get_ebird(
    lat: float = Query(..., ge=-90, le=90),
    lon: float = Query(..., ge=-180, le=180),
    dist_km: int = Query(25, ge=1, le=50),
) -> Dict[str, Any]:
    token = (os.getenv("EBIRD_API_TOKEN") or "").strip()
    if not token:
        return _envelope(
            "ebird",
            [],
            status="missing_api_key",
            freshness_mode="unavailable",
            note="Set EBIRD_API_TOKEN in .env",
        )
    url = "https://api.ebird.org/v2/data/obs/geo/recent"
    params = {"lat": lat, "lng": lon, "dist": dist_km, "maxResults": 50}
    try:
        res, latency_ms = await _request_with_retry(
            "GET", url, params=params, headers={"X-eBirdApiToken": token}
        )
        res.raise_for_status()
        return _envelope(
            "ebird",
            res.json(),
            latency_ms=latency_ms,
            note="Recent bird checklists, not a complete census.",
        )
    except Exception as exc:
        return _envelope(
            "ebird",
            [],
            status="upstream_error",
            freshness_mode="unavailable",
            error=str(exc)[:300],
        )


@router.get("/osm_overpass")
async def get_osm_overpass(
    min_lat: float = Query(..., ge=-90, le=90),
    min_lon: float = Query(..., ge=-180, le=180),
    max_lat: float = Query(..., ge=-90, le=90),
    max_lon: float = Query(..., ge=-180, le=180),
    feature: str = Query("water"),
) -> Dict[str, Any]:
    tag_map = {
        "water": '["natural"="water"]',
        "forest": '["landuse"="forest"]',
        "hospital": '["amenity"="hospital"]',
        "road": '["highway"="primary"]',
    }
    if feature not in tag_map:
        raise HTTPException(status_code=400, detail=f"Unsupported feature: {feature}")

    query = f"""
    [out:json][timeout:15];
    (
      way{tag_map[feature]}({min_lat},{min_lon},{max_lat},{max_lon});
      node{tag_map[feature]}({min_lat},{min_lon},{max_lat},{max_lon});
    );
    out center 100;
    """
    try:
        res, latency_ms = await _request_with_retry(
            "POST", "https://overpass-api.de/api/interpreter", data={"data": query}
        )
        res.raise_for_status()
        return _envelope("osm_overpass", res.json(), latency_ms=latency_ms)
    except Exception as exc:
        return _envelope(
            "osm_overpass",
            None,
            status="upstream_error",
            freshness_mode="unavailable",
            error=str(exc)[:300],
        )


@router.get("/{source_id}")
def get_etl_or_tile_stub(source_id: str) -> Dict[str, Any]:
    if source_id not in SOURCES:
        raise HTTPException(status_code=404, detail=f"Unknown source_id: {source_id}")
    meta = SOURCES[source_id]
    env_key = meta.get("env_key")
    if env_key and not _env_value(meta):
        return _envelope(
            source_id,
            None,
            status="missing_api_key",
            freshness_mode="unavailable",
            note=f"Set {env_key} in .env",
        )
    return _envelope(
        source_id,
        None,
        status="pending_etl",
        freshness_mode="delayed",
        note=(
            f"{meta['name']} uses {meta['mode']} ingestion. Populate layer_observations in PostGIS "
            "or configure a verified tile/STAC endpoint."
        ),
    )