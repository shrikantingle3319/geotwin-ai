import os
from datetime import datetime, timezone

import httpx
import psycopg
from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo

load_dotenv()

OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
SOURCE_NAME = "Open-Meteo"


def get_conninfo() -> str:
    return make_conninfo(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ["POSTGRES_DB"],
    )


def main() -> None:
    started_at = datetime.now(timezone.utc)
    with psycopg.connect(get_conninfo()) as conn:
        with conn.cursor() as cur:
            try:
                cur.execute(
                    """
                    SELECT id, ST_Y(ST_Centroid(geom)), ST_X(ST_Centroid(geom))
                    FROM aoi_boundaries
                    WHERE zone_type = 'state' AND LOWER(name) = 'maharashtra'
                    LIMIT 1
                    """
                )
                row = cur.fetchone()
                if not row:
                    raise RuntimeError("Run pipelines/load_aoi.py before fetching weather.")

                aoi_id, lat, lon = row
                response = httpx.get(
                    OPEN_METEO_URL,
                    params={
                        "latitude": round(lat, 5),
                        "longitude": round(lon, 5),
                        "current": "temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,weather_code",
                        "timezone": "GMT",
                    },
                    timeout=20.0,
                )
                response.raise_for_status()
                current = response.json()["current"]
                observed_at = datetime.fromisoformat(current["time"]).replace(tzinfo=timezone.utc)

                cur.execute(
                    """
                    INSERT INTO weather_observations (
                        aoi_id,
                        observed_at,
                        temperature_2m,
                        relative_humidity_2m,
                        precipitation,
                        wind_speed_10m,
                        weather_code,
                        source_name
                    )
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    ON CONFLICT (aoi_id, observed_at, source_name) DO NOTHING
                    """,
                    (
                        aoi_id,
                        observed_at,
                        current.get("temperature_2m"),
                        current.get("relative_humidity_2m"),
                        current.get("precipitation"),
                        current.get("wind_speed_10m"),
                        current.get("weather_code"),
                        SOURCE_NAME,
                    ),
                )
                inserted = cur.rowcount

                cur.execute(
                    """
                    INSERT INTO pipeline_runs (source_name, status, records_loaded, started_at)
                    VALUES (%s, 'success', %s, %s)
                    """,
                    ("open_meteo_current", inserted, started_at),
                )
                conn.commit()
                print(f"Weather sync complete ({inserted} new row at {observed_at.isoformat()}).")
            except Exception as exc:
                conn.rollback()
                cur.execute(
                    """
                    INSERT INTO pipeline_runs (source_name, status, records_loaded, error_message, started_at)
                    VALUES (%s, 'failed', 0, %s, %s)
                    """,
                    ("open_meteo_current", str(exc)[:500], started_at),
                )
                conn.commit()
                raise


if __name__ == "__main__":
    main()