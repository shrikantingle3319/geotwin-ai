import json
import os
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb

load_dotenv()

GEOJSON_PATH = Path("data/raw/maharashtra_districts.geojson")
SOURCE_NAME = "LGD / bharatlas (Maharashtra Districts)"


def get_conninfo() -> str:
    return make_conninfo(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ["POSTGRES_DB"],
    )


def resolve_district_name(props: dict, index: int) -> str:
    for key in (
        "district",
        "DISTRICT",
        "dtname",
        "DTNAME",
        "dtname_now",
        "DIST_NAME",
        "name",
        "NAME",
        "Name",
        "name_2",
    ):
        value = props.get(key)
        if value not in (None, ""):
            return str(value).strip()
    return f"District {index}"


def main() -> None:
    if not GEOJSON_PATH.exists():
        raise FileNotFoundError(f"Missing GeoJSON file: {GEOJSON_PATH}")

    started_at = datetime.now(timezone.utc)
    payload = json.loads(GEOJSON_PATH.read_text(encoding="utf-8"))
    features = payload.get("features", [])
    if not features:
        raise ValueError("GeoJSON contains no features.")

    loaded = 0
    with psycopg.connect(get_conninfo()) as conn:
        with conn.cursor() as cur:
            try:
                for idx, feature in enumerate(features, start=1):
                    geometry = feature.get("geometry")
                    if not geometry:
                        continue
                    props = feature.get("properties") or {}
                    name = resolve_district_name(props, idx)
                    cur.execute(
                        """
                        INSERT INTO aoi_boundaries (name, zone_type, source_name, properties, geom)
                        VALUES (
                            %s,
                            'district',
                            %s,
                            %s,
                            ST_Multi(
                                ST_CollectionExtract(
                                    ST_MakeValid(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326)),
                                    3
                                )
                            )
                        )
                        ON CONFLICT (zone_type, name)
                        DO UPDATE SET
                            source_name = EXCLUDED.source_name,
                            properties = EXCLUDED.properties,
                            geom = EXCLUDED.geom
                        """,
                        (name, SOURCE_NAME, Jsonb(props), json.dumps(geometry)),
                    )
                    loaded += 1

                cur.execute(
                    """
                    INSERT INTO aoi_boundaries (name, zone_type, source_name, properties, geom)
                    SELECT
                        'Maharashtra',
                        'state',
                        %s,
                        jsonb_build_object('district_count', COUNT(*)),
                        ST_Multi(ST_CollectionExtract(ST_MakeValid(ST_Union(geom)), 3))
                    FROM aoi_boundaries
                    WHERE zone_type = 'district'
                    ON CONFLICT (zone_type, name)
                    DO UPDATE SET
                        source_name = EXCLUDED.source_name,
                        properties = EXCLUDED.properties,
                        geom = EXCLUDED.geom
                    """,
                    (SOURCE_NAME,),
                )

                cur.execute(
                    """
                    INSERT INTO pipeline_runs (source_name, status, records_loaded, started_at)
                    VALUES (%s, 'success', %s, %s)
                    """,
                    ("maharashtra_districts_geojson", loaded, started_at),
                )
                conn.commit()
            except Exception as exc:
                conn.rollback()
                cur.execute(
                    """
                    INSERT INTO pipeline_runs (source_name, status, records_loaded, error_message, started_at)
                    VALUES (%s, 'failed', 0, %s, %s)
                    """,
                    ("maharashtra_districts_geojson", str(exc)[:500], started_at),
                )
                conn.commit()
                raise

    print(f"Loaded {loaded} district polygons and updated Maharashtra state boundary.")


if __name__ == "__main__":
    main()