import os
from fastapi import Query
import psycopg
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from backend.routers.layers import router as layers_router

load_dotenv()
app = FastAPI(title="GeoTwin AI API", version="0.2.0")
app.include_router(layers_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["GET"],
    allow_headers=["*"],
)


def get_conninfo() -> str:
    return make_conninfo(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ["POSTGRES_DB"],
    )


def _to_feature_collection(rows: list[dict]) -> dict:
    features = [
        {
            "type": "Feature",
            "id": row["id"],
            "properties": {
                "name": row["name"],
                "zone_type": row["zone_type"],
                "parent_name": row["parent_name"],
                "source_name": row["source_name"],
                **(row["properties"] or {}),
            },
            "geometry": row["geometry"],
        }
        for row in rows
    ]
    return {"type": "FeatureCollection", "features": features}

@app.get("/")
def root() -> dict:
    return {"message": "GeoTwin AI API is running", "docs": "/docs"}

@app.get("/health")
def health() -> dict:
    with psycopg.connect(get_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT extname, extversion
                FROM pg_extension
                WHERE extname IN ('postgis', 'vector')
                ORDER BY extname
                """
            )
            extensions = cur.fetchall()
    return {"status": "ok", "extensions": extensions}


@app.get("/api/aoi/state")
def get_state() -> dict:
    with psycopg.connect(get_conninfo(), row_factory=dict_row) as conn:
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
def get_districts(q: str | None = Query(default=None, max_length=100)) -> dict:
    sql = """
        SELECT id, name, zone_type, parent_name, source_name, properties,
               ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.002))::json AS geometry
        FROM aoi_boundaries
        WHERE zone_type = 'district'
    """
    params: list = []
    if q:
        sql += " AND name ILIKE %s"
        params.append(f"%{q.strip()}%")
    sql += " ORDER BY name"

    with psycopg.connect(get_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    return _to_feature_collection(rows)


@app.get("/api/aoi/subdistricts")
def get_subdistricts(
    district: str | None = Query(default=None, max_length=100),
    bbox: str | None = Query(default=None, description="minLon,minLat,maxLon,maxLat"),
) -> dict:
    if not district and not bbox:
        raise HTTPException(status_code=400, detail="Provide either ?district= or ?bbox=minLon,minLat,maxLon,maxLat.")

    clauses = ["zone_type = 'subdistrict'"]
    params: list = []

    if district:
        clauses.append("parent_name ILIKE %s")
        params.append(district.strip())

    if bbox:
        try:
            minx, miny, maxx, maxy = [float(x) for x in bbox.split(",")]
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Invalid bbox format.") from exc
        clauses.append("geom && ST_MakeEnvelope(%s, %s, %s, %s, 4326)")
        params.extend([minx, miny, maxx, maxy])

    sql = f"""
        SELECT id, name, zone_type, parent_name, source_name, properties,
               ST_AsGeoJSON(ST_SimplifyPreserveTopology(geom, 0.001))::json AS geometry
        FROM aoi_boundaries
        WHERE {' AND '.join(clauses)}
        ORDER BY name
        LIMIT 250
    """
    with psycopg.connect(get_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
    return _to_feature_collection(rows)

@app.get("/api/aoi/wards")
def get_wards(simplify: float = Query(0.0005, ge=0.0, le=0.1)) -> dict:
    with psycopg.connect(get_conninfo(), row_factory=dict_row) as conn:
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

    with psycopg.connect(get_conninfo(), row_factory=dict_row) as conn:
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
def get_latest_weather() -> dict:
    with psycopg.connect(get_conninfo(), row_factory=dict_row) as conn:
        with conn.cursor() as cur:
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
    return row


@app.get("/api/status")
def get_status() -> dict:
    with psycopg.connect(get_conninfo(), row_factory=dict_row) as conn:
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