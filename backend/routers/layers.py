import os
import time
from datetime import datetime, timezone
from typing import Any, Dict, Optional, Tuple

import httpx
from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/layers", tags=["layers"])

TIMEOUT = httpx.Timeout(20.0, connect=8.0)
CACHE_TTL_SECONDS = 300
_CACHE: Dict[str, Tuple[float, Dict[str, Any]]] = {}

SOURCES: Dict[str, Dict[str, Any]] = {
    "open_meteo": {
        "name": "Open-Meteo Weather",
        "category": "weather",
        "mode": "live",
        "requires_key": False,
        "license": "CC-BY-4.0",
        "attribution": "Open-Meteo.com",
    },
    "openaq": {
        "name": "OpenAQ Air Quality",
        "category": "air_quality",
        "mode": "live",
        "requires_key": True,
        "env_key": "OPENAQ_API_KEY",
        "license": "CC-BY-4.0",
        "attribution": "OpenAQ",
    },
    "osm_overpass": {
        "name": "OpenStreetMap Overpass",
        "category": "infrastructure",
        "mode": "live",
        "requires_key": False,
        "license": "ODbL",
        "attribution": "© OpenStreetMap contributors",
    },
    "gbif": {
        "name": "GBIF Species Occurrences",
        "category": "biodiversity",
        "mode": "live",
        "requires_key": False,
        "license": "CC-BY-4.0 / CC0",
        "attribution": "GBIF.org",
    },
    "inaturalist": {
        "name": "iNaturalist Observations",
        "category": "biodiversity",
        "mode": "live",
        "requires_key": False,
        "license": "CC-BY-NC / varies",
        "attribution": "iNaturalist",
    },
    "ebird": {
        "name": "eBird Observations",
        "category": "biodiversity",
        "mode": "live",
        "requires_key": True,
        "env_key": "EBIRD_API_TOKEN",
        "license": "eBird Terms",
        "attribution": "Cornell Lab of Ornithology (eBird)",
    },
    "gfw": {
        "name": "Global Forest Watch",
        "category": "forests",
        "mode": "etl",
        "requires_key": True,
        "env_key": "GFW_API_KEY",
        "license": "CC-BY-4.0",
        "attribution": "Global Forest Watch",
    },
    "copernicus": {
        "name": "Copernicus Data Space (Sentinel)",
        "category": "satellite",
        "mode": "tiles",
        "requires_key": True,
        "env_key": "CDSE_CLIENT_ID",
        "license": "Copernicus Open Access",
        "attribution": "ESA / Copernicus",
    },
    "gee": {
        "name": "Google Earth Engine",
        "category": "satellite",
        "mode": "tiles",
        "requires_key": True,
        "env_key": "GEE_SERVICE_ACCOUNT",
        "license": "Dataset-specific",
        "attribution": "Google Earth Engine",
    },
    "india_wris": {
        "name": "India-WRIS Water Resources",
        "category": "water",
        "mode": "etl",
        "requires_key": False,
        "license": "GODL-India",
        "attribution": "India-WRIS / CWC",
    },
    "cpcb": {
        "name": "CPCB National AQI",
        "category": "air_quality",
        "mode": "etl",
        "requires_key": True,
        "env_key": "DATA_GOV_IN_API_KEY",
        "license": "GODL-India",
        "attribution": "CPCB / data.gov.in",
    },
}


def _envelope(source_id: str, data: Any, status: str = "ok", note: Optional[str] = None):
    meta = SOURCES[source_id]
    return {
        "source_id": source_id,
        "name": meta["name"],
        "category": meta["category"],
        "mode": meta["mode"],
        "status": status,
        "license": meta["license"],
        "attribution": meta["attribution"],
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "note": note,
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
    return payload


def _cache_set(key: str, payload: Dict[str, Any], ttl: int = CACHE_TTL_SECONDS) -> None:
    _CACHE[key] = (time.monotonic() + ttl, payload)


def _openaq_headers() -> Dict[str, str]:
    api_key = (os.getenv("OPENAQ_API_KEY") or "").strip()
    return {"X-API-Key": api_key} if api_key else {}


async def _fetch_openaq_latest(location_id: int) -> Dict[str, Any]:
    headers = _openaq_headers()
    if not headers:
        return _envelope("openaq", [], status="missing_api_key", note="Set OPENAQ_API_KEY in .env")

    cache_key = f"openaq:latest:{location_id}"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    url = f"https://api.openaq.org/v3/locations/{location_id}/latest"
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        res = await client.get(url, headers=headers)
        if res.status_code >= 400:
            raise HTTPException(
                status_code=res.status_code,
                detail={"upstream": "openaq", "location_id": location_id, "body": res.text[:500]},
            )
        env = _envelope("openaq", res.json())
        _cache_set(cache_key, env)
        return env


@router.get("/registry")
def get_registry():
    items = []
    for source_id, meta in SOURCES.items():
        env_key = meta.get("env_key")
        configured = True if not env_key else bool((os.getenv(env_key) or "").strip())
        items.append(
            {
                "id": source_id,
                "name": meta["name"],
                "category": meta["category"],
                "mode": meta["mode"],
                "requires_key": meta["requires_key"],
                "configured": configured,
                "license": meta["license"],
                "attribution": meta["attribution"],
            }
        )
    return {"count": len(items), "sources": items}


@router.get("/open_meteo")
async def get_open_meteo(lat: float = Query(...), lon: float = Query(...)):
    cache_key = f"open_meteo:{lat:.4f}:{lon:.4f}"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    url = "https://api.open-meteo.com/v1/forecast"
    params = {
        "latitude": lat,
        "longitude": lon,
        "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m",
    }
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        res = await client.get(url, params=params)
        res.raise_for_status()
        env = _envelope("open_meteo", res.json())
        _cache_set(cache_key, env)
        return env


@router.get("/openaq")
async def get_openaq(
    lat: float = Query(...),
    lon: float = Query(...),
    radius_m: int = Query(25000, le=25000),
):
    headers = _openaq_headers()
    if not headers:
        return _envelope("openaq", [], status="missing_api_key", note="Set OPENAQ_API_KEY in .env")

    cache_key = f"openaq:loc:{lat:.4f}:{lon:.4f}:{radius_m}"
    cached = _cache_get(cache_key)
    if cached:
        return cached

    url = "https://api.openaq.org/v3/locations"
    params = {"coordinates": f"{lat},{lon}", "radius": radius_m, "limit": 20}
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        res = await client.get(url, params=params, headers=headers)
        res.raise_for_status()
        env = _envelope("openaq", res.json())
        _cache_set(cache_key, env)
        return env


@router.get("/openaq/latest")
async def get_openaq_latest(location_id: int = Query(..., ge=1)):
    return await _fetch_openaq_latest(location_id)


@router.get("/openaq/locations/{location_id}/latest")
async def get_openaq_location_latest(location_id: int):
    return await _fetch_openaq_latest(location_id)


@router.get("/gbif")
async def get_gbif(
    min_lat: float = Query(...),
    max_lat: float = Query(...),
    min_lon: float = Query(...),
    max_lon: float = Query(...),
    limit: int = Query(50, le=300),
):
    url = "https://api.gbif.org/v1/occurrence/search"
    params = {
        "decimalLatitude": f"{min_lat},{max_lat}",
        "decimalLongitude": f"{min_lon},{max_lon}",
        "hasCoordinate": "true",
        "limit": limit,
    }
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        res = await client.get(url, params=params)
        res.raise_for_status()
        return _envelope(
            "gbif",
            res.json(),
            note="Observation records only, not a complete species census.",
        )


@router.get("/inaturalist")
async def get_inaturalist(
    min_lat: float = Query(...),
    max_lat: float = Query(...),
    min_lon: float = Query(...),
    max_lon: float = Query(...),
    per_page: int = Query(30, le=100),
):
    url = "https://api.inaturalist.org/v1/observations"
    params = {
        "swlat": min_lat,
        "nelat": max_lat,
        "swlng": min_lon,
        "nelng": max_lon,
        "per_page": per_page,
    }
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        res = await client.get(url, params=params)
        res.raise_for_status()
        return _envelope(
            "inaturalist",
            res.json(),
            note="Observation records only, not a complete species census.",
        )


@router.get("/ebird")
async def get_ebird(lat: float = Query(...), lon: float = Query(...), dist_km: int = Query(25, le=50)):
    token = (os.getenv("EBIRD_API_TOKEN") or "").strip()
    if not token:
        return _envelope("ebird", [], status="missing_api_key", note="Set EBIRD_API_TOKEN in .env")
    url = "https://api.ebird.org/v2/data/obs/geo/recent"
    params = {"lat": lat, "lng": lon, "dist": dist_km, "maxResults": 50}
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        res = await client.get(url, params=params, headers={"X-eBirdApiToken": token})
        res.raise_for_status()
        return _envelope("ebird", res.json(), note="Recent bird checklists, not a complete census.")


@router.get("/osm_overpass")
async def get_osm_overpass(
    min_lat: float = Query(...),
    min_lon: float = Query(...),
    max_lat: float = Query(...),
    max_lon: float = Query(...),
    feature: str = Query("water"),
):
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
    async with httpx.AsyncClient(timeout=TIMEOUT) as client:
        res = await client.post("https://overpass-api.de/api/interpreter", data={"data": query})
        res.raise_for_status()
        return _envelope("osm_overpass", res.json())


@router.get("/{source_id}")
def get_etl_or_tile_stub(source_id: str):
    if source_id not in SOURCES:
        raise HTTPException(status_code=404, detail=f"Unknown source_id: {source_id}")
    meta = SOURCES[source_id]
    env_key = meta.get("env_key")
    if env_key and not (os.getenv(env_key) or "").strip():
        return _envelope(source_id, None, status="missing_api_key", note=f"Set {env_key} in .env")
    return _envelope(
        source_id,
        None,
        status="pending_etl",
        note=f"{meta['name']} uses {meta['mode']} ingestion. Populate layer_observations in PostGIS or configure tile URL.",
    )