import os
from datetime import datetime, timezone
from typing import Any, Dict, Optional

# Load environment variables from .env file
import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row

# Load environment variables from .env file
from backend.data.navi_mumbai_demo import NAVI_MUMBAI_DEMO_NODES
from backend.routers.ai import router as ai_router
from backend.routers.analytics import router as analytics_router
from backend.routers.layers import router as layers_router
from backend.routers.reports import router as reports_router
from backend.routers.simulate import router as simulate_router

# Load environment variables and initialize Supabase client
from supabase import create_client, Client

load_dotenv()

url: Optional[str] = os.environ.get("SUPABASE_URL")
key: Optional[str] = os.environ.get("SUPABASE_PUBLISHABLE_KEY")
supabase: Optional[Client] = create_client(url, key) if (url and key) else None

app = FastAPI(
    title="GeoTwin AI API",
    version="0.3.0",
    description="Geospatial digital-twin API for Navi Mumbai and Maharashtra (software-only MVP).",
)

raw_origins = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
allowed_origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


app.include_router(layers_router)
app.include_router(analytics_router)
app.include_router(ai_router)
app.include_router(simulate_router)
app.include_router(reports_router)


def _db_configured() -> bool:
    if (os.getenv("DATABASE_URL") or "").strip():
        return True
    return all((os.getenv(k) or "").strip() for k in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"))

def get_conninfo() -> str:
    database_url = (os.getenv("DATABASE_URL") or "").strip()
    if database_url:
        return database_url
    if not _db_configured():
        raise HTTPException(
            status_code=503,
            detail="Database credentials are not configured. Set DATABASE_URL or POSTGRES_* variables.",
        )
    return make_conninfo(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ["POSTGRES_DB"],
    )

def _safe_connect():
    conninfo = get_conninfo()
    try:
        return psycopg.connect(conninfo, row_factory=dict_row, connect_timeout=4)
    except psycopg.Error as exc:
        raise HTTPException(
            status_code=503,
            detail=f"PostgreSQL/PostGIS is unreachable: {str(exc)[:200]}",
        ) from exc


def _to_feature_collection(rows: list[dict], *, data_mode: str = "live") -> dict:
    features = [
        {
            "type": "Feature",
            "id": row["id"],
            "properties": {
                "name": row["name"],
                "zone_type": row["zone_type"],
                "parent_name": row["parent_name"],
                "source_name": row["source_name"],
                "data_mode": data_mode,
                **(row["properties"] or {}),
            },
            "geometry": row["geometry"],
        }
        for row in rows
    ]
    return {
        "type": "FeatureCollection",
        "metadata": {
            "data_mode": data_mode,
            "crs": "EPSG:4326",
            "count": len(features),
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
        },
        "features": features,
    }


@app.get("/")
def root() -> Dict[str, Any]:
    return {
        "message": "GeoTwin AI API is running",
        "version": app.version,
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health() -> Dict[str, Any]:
    timestamp = datetime.now(timezone.utc).isoformat()
    if not _db_configured():
        return {
            "status": "degraded",
            "db_status": "not_configured",
            "extensions": {},
            "extensions_list": [],
            "note": "PostgreSQL environment variables are not set; demo reference layers and live public APIs remain available.",
            "checked_at": timestamp,
        }
    try:
        with psycopg.connect(get_conninfo(), row_factory=dict_row, connect_timeout=4) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT extname, extversion
                    FROM pg_extension
                    WHERE extname IN ('postgis', 'vector')
                    ORDER BY extname
                    """
                )
                rows = cur.fetchall()
        ext_map = {row["extname"]: row["extversion"] for row in rows}
        return {
            "status": "ok",
            "db_status": "connected",
            "extensions": ext_map,
            "extensions_list": rows,
            "checked_at": timestamp,
        }
    except Exception as exc:
        return {
            "status": "degraded",
            "db_status": "unreachable",
            "extensions": {},
            "extensions_list": [],
            "error": str(exc)[:200],
            "checked_at": timestamp,
        }


@app.get("/api/aoi/demo-navi-mumbai")
def get_demo_navi_mumbai() -> Dict[str, Any]:
    return NAVI_MUMBAI_DEMO_NODES


@app.get("/api/aoi/state")
def get_state() -> dict:
    with _safe_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, name, zone_type, parent_name, source_name, properties,
                       ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.005))::json AS geometry
                FROM aoi_boundaries
                WHERE zone_type = 'state'
                ORDER BY id
                """
            )
            rows = cur.fetchall()
    return _to_feature_collection(rows)


@app.get("/api/aoi/districts")
def get_districts(
    q: Optional[str] = Query(default=None, max_length=100),
    state_code: Optional[str] = Query(default=None, max_length=10),
    simplify: float = Query(default=0.002, ge=0.0, le=0.1),
) -> dict:
    clauses = ["zone_type = 'district'"]
    params: list = [simplify]
    if q:
        clauses.append("name ILIKE %s")
        params.append(f"%{q.strip()}%")
    if state_code:
        clauses.append("(properties->>'stcode11' = %s OR properties->>'state_lgd' = %s OR properties->>'st_lgd' = %s)")
        params.extend([state_code.strip(), state_code.strip(), state_code.strip()])

    sql = f"""
        SELECT id, name, zone_type, parent_name, source_name, properties,
               ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, %s))::json AS geometry
        FROM aoi_boundaries
        WHERE {' AND '.join(clauses)}
        ORDER BY name
    """

    with _safe_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    return _to_feature_collection(rows)


@app.get("/api/aoi/subdistricts")
def get_subdistricts(
    district: Optional[str] = Query(default=None, max_length=100),
    district_id: Optional[str] = Query(default=None, max_length=50),
    bbox: Optional[str] = Query(default=None, description="minLon,minLat,maxLon,maxLat"),
    simplify: float = Query(default=0.001, ge=0.0, le=0.1),
) -> dict:
    if not district and not district_id and not bbox:
        raise HTTPException(
            status_code=400,
            detail="Provide ?district=, ?district_id=, or ?bbox=minLon,minLat,maxLon,maxLat.",
        )

    clauses = ["zone_type = 'subdistrict'"]
    params: list = [simplify]

    if district:
        clauses.append("parent_name ILIKE %s")
        params.append(district.strip())

    if district_id:
        clauses.append(
            "(properties->>'dtcode11' = %s OR properties->>'district_lgd' = %s OR properties->>'dist_lgd_now' = %s)"
        )
        params.extend([district_id.strip(), district_id.strip(), district_id.strip()])

    if bbox:
        try:
            minx, miny, maxx, maxy = [float(x) for x in bbox.split(",")]
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid bbox format.") from exc
        clauses.append("geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326)")
        params.extend([minx, miny, maxx, maxy])

    sql = f"""
        SELECT id, name, zone_type, parent_name, source_name, properties,
               ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, %s))::json AS geometry
        FROM aoi_boundaries
        WHERE {' AND '.join(clauses)}
        ORDER BY name
        LIMIT 250
    """
    with _safe_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    return _to_feature_collection(rows)


@app.get("/api/aoi/wards")
def get_wards(simplify: float = Query(0.0005, ge=0.0, le=0.1)) -> dict:
    with _safe_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    id,
                    name,
                    properties->>'dtname' AS dtname,
                    properties->>'d_pan_name' AS d_pan_name,
                    properties->>'stcode11' AS stcode11,
                    properties->>'state_lgd' AS state_lgd,
                    source_name AS source,
                    properties->>'license' AS license,
                    ST_AsGeoJSON(
                        ST_SimplifyPreserveTopology(geom, %s)
                    )::json AS geometry
                FROM aoi_boundaries
                WHERE zone_type = 'ward'
                ORDER BY name ASC
                """,
                (simplify,),
            )
            rows = cur.fetchall()

    features = [
        {
            "type": "Feature",
            "id": row["id"],
            "properties": {
                "name": row["name"],
                "dtname": row["dtname"],
                "d_pan_name": row["d_pan_name"],
                "stcode11": row["stcode11"],
                "state_lgd": row["state_lgd"],
                "source": row["source"],
                "license": row["license"],
            },
            "geometry": row["geometry"],
        }
        for row in rows
    ]
    return {"type": "FeatureCollection", "features": features}


@app.get("/api/aoi/villages")
def get_villages(
    bbox: str = Query(..., description="minLon,minLat,maxLon,maxLat"),
    limit: int = Query(default=500, ge=1, le=2000),
) -> dict:
    try:
        minx, miny, maxx, maxy = [float(x) for x in bbox.split(",")]
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid bbox format.") from exc

    with _safe_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT id, name, zone_type, parent_name, source_name, properties,
                       ST_AsGeoJSON(geom)::json AS geometry
                FROM aoi_boundaries
                WHERE zone_type = 'village'
                  AND geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326)
                ORDER BY id
                LIMIT %s
                """,
                (minx, miny, maxx, maxy, limit),
            )
            rows = cur.fetchall()
    return _to_feature_collection(rows)


@app.get("/api/weather/latest")
def get_latest_weather(
    district_id: Optional[str] = Query(default=None, max_length=50),
    lat: Optional[float] = Query(default=None, ge=-90, le=90),
    lon: Optional[float] = Query(default=None, ge=-180, le=180),
) -> dict:
    with _safe_connect() as conn:
        with conn.cursor() as cur:
            if district_id:
                cur.execute(
                    """
                    SELECT
                        a.name AS region,
                        w.observed_at,
                        w.temperature_2m,
                        w.relative_humidity_2m,
                        w.precipitation,
                        w.wind_speed_10m,
                        w.weather_code,
                        w.source_name,
                        w.fetched_at
                    FROM weather_observations w
                    JOIN aoi_boundaries a ON a.id = w.aoi_id
                    WHERE a.id::text = %s OR a.properties->>'dtcode11' = %s OR a.properties->>'district_lgd' = %s
                    ORDER BY w.observed_at DESC
                    LIMIT 1
                    """,
                    (district_id, district_id, district_id),
                )
            else:
                cur.execute(
                    """
                    SELECT
                        a.name AS region,
                        w.observed_at,
                        w.temperature_2m,
                        w.relative_humidity_2m,
                        w.precipitation,
                        w.wind_speed_10m,
                        w.weather_code,
                        w.source_name,
                        w.fetched_at
                    FROM weather_observations w
                    JOIN aoi_boundaries a ON a.id = w.aoi_id
                    ORDER BY w.observed_at DESC
                    LIMIT 1
                    """
                )
            row = cur.fetchone()

    if not row:
        raise HTTPException(status_code=404, detail="No weather observations stored yet.")

    row["attribution"] = "Weather data by Open-Meteo.com (CC BY 4.0)"
    row["freshness_mode"] = "cached"
    return row


@app.get("/api/status")
def get_status() -> dict:
    with _safe_connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT DISTINCT ON (source_name)
                    source_name, status, records_loaded, error_message, started_at, finished_at
                FROM pipeline_runs
                ORDER BY source_name, finished_at DESC
                """
            )
            runs = cur.fetchall()
    return {"sources": runs}