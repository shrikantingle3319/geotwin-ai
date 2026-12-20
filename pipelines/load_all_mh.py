import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo
from psycopg.types.json import Jsonb

load_dotenv()

RAW_DIR = Path("data/raw")
BATCH_SIZE = 500

LAYERS = [
    {
        "file": "lgd_states.geojson",
        "zone_type": "state",
        "source_name": "LGD / bharatlas (States 2024, CC0-1.0)",
        "filter_mh": True,
    },
    {
        "file": "lgd_districts.geojson",
        "zone_type": "district",
        "source_name": "LGD / NIC Bharatmaps via bharatlas (Districts 2026, CC-BY-4.0)",
        "filter_mh": True,
    },
    {
        "file": "lgd_subdistricts.geojson",
        "zone_type": "subdistrict",
        "source_name": "LGD / bharatlas (Sub-districts 2023, CC0-1.0)",
        "filter_mh": True,
    },
    {
        "file": "mh1.geojson",
        "zone_type": "village",
        "source_name": "DataMeet Maharashtra Villages (Census 2011, ODbL)",
        "filter_mh": False,
    },
    {
        "file": "mh2.geojson",
        "zone_type": "village",
        "source_name": "DataMeet Maharashtra Villages (Census 2011, ODbL)",
        "filter_mh": False,
    },
]

STATE_NAME_KEYS = (
    "stname", "STNAME", "stname_now", "STNAME_NOW",
    "state", "STATE", "state_name", "STATE_NAME",
    "st_nm", "ST_NM", "name_1", "NAME_1",
)
STATE_CODE_KEYS = (
    "st_lgd", "ST_LGD", "st_lgd_now", "state_lgd", "STATE_LGD",
    "stcode", "STCODE", "stcode11", "STCODE11", "state_code", "STATE_CODE",
)
NAME_KEYS_BY_ZONE = {
    "state": ("stname", "STNAME", "stname_now", "state", "STATE", "st_nm", "name", "NAME"),
    "district": ("dtname_now", "dtname", "DTNAME", "district", "DISTRICT", "DIST_NAME", "name", "NAME"),
    "subdistrict": ("sdtname", "SDTNAME", "sdtname_now", "subdtname", "SUBDTNAME", "taluka", "TALUKA", "tehsil", "name", "NAME"),
    "village": ("NAME", "name", "vilname", "VILNAME", "village", "VILLAGE", "tvname", "TVNAME"),
}
PARENT_KEYS_BY_ZONE = {
    "district": ("stname_now", "stname", "STNAME", "state", "STATE"),
    "subdistrict": ("dtname_now", "dtname", "DTNAME", "district", "DISTRICT"),
    "village": ("SUB_DIST", "sub_dist", "sdtname", "SDTNAME", "DISTRICT", "district", "dtname", "DTNAME"),
}
CODE_KEYS_BY_ZONE = {
    "state": ("st_lgd_now", "st_lgd", "ST_LGD", "lgd_code", "LGD_CODE", "stcode", "STCODE", "stcode11", "STCODE11"),
    "district": ("dist_lgd_now", "DIST_LGD_NOW", "dt_lgd", "DT_LGD", "lgd_code", "LGD_CODE", "dtcode11", "DTCODE11"),
    "subdistrict": ("sdt_lgd_now", "sdt_lgd", "SDT_LGD", "subdt_lgd", "SUBDT_LGD", "lgd_code", "LGD_CODE", "sdtcode11", "SDTCODE11"),
    "village": ("vil_lgd", "VIL_LGD", "v_lgd", "pc11_tv_id", "tvcode", "TVCODE", "census_code", "CENSUSCODE", "vilcode11", "VILLCODE", "lgd_code", "LGD_CODE"),
}

UPSERT_SQL = """
WITH parsed AS (
    SELECT ST_Multi(
        ST_CollectionExtract(
            ST_MakeValid(
                ST_Force2D(ST_SetSRID(ST_GeomFromGeoJSON(%s), 4326))
            ),
            3
        )
    ) AS geom
)
INSERT INTO aoi_boundaries (name, zone_type, external_key, parent_name, source_name, properties, geom)
SELECT %s, %s, %s, %s, %s, %s, parsed.geom
FROM parsed
WHERE NOT ST_IsEmpty(parsed.geom)
ON CONFLICT (zone_type, external_key)
DO UPDATE SET
    name = EXCLUDED.name,
    parent_name = EXCLUDED.parent_name,
    source_name = EXCLUDED.source_name,
    properties = EXCLUDED.properties,
    geom = EXCLUDED.geom
"""


def get_conninfo() -> str:
    return make_conninfo(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        user=os.environ["POSTGRES_USER"],
        password=os.environ["POSTGRES_PASSWORD"],
        dbname=os.environ["POSTGRES_DB"],
    )


def pick_first(props: dict, keys: tuple[str, ...]) -> str | None:
    for key in keys:
        val = props.get(key)
        if val not in (None, ""):
            return str(val).strip()
    return None


def is_maharashtra(props: dict) -> bool:
    state_name = pick_first(props, STATE_NAME_KEYS)
    if state_name and "maharashtra" in state_name.lower():
        return True
    state_code = pick_first(props, STATE_CODE_KEYS)
    if state_code and state_code.removesuffix(".0") == "27":
        return True
    return False


def build_name(props: dict, zone_type: str, idx: int) -> str:
    val = pick_first(props, NAME_KEYS_BY_ZONE.get(zone_type, ("name", "NAME")))
    if val:
        return val
    return f"{zone_type.title()} {idx}"


def build_external_key(
    props: dict,
    zone_type: str,
    stem: str,
    idx: int,
    name: str,
    parent: str | None,
) -> str:
    code = pick_first(props, CODE_KEYS_BY_ZONE.get(zone_type, ()))
    if code:
        return f"{stem}:{code}"
    return f"{stem}:{idx}:{parent or ''}:{name}"


def inspect_files() -> None:
    for layer in LAYERS:
        path = RAW_DIR / layer["file"]
        if not path.exists():
            print(f"[MISSING] {path}")
            continue
        size_mb = path.stat().st_size / (1024 * 1024)
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        features = data.get("features", [])
        sample_props = features[0].get("properties", {}) if features else {}
        print(f"\n[OK] {path.name} ({size_mb:.2f} MB, {len(features)} features)")
        print("  Keys:", list(sample_props.keys()))
        print("  Sample:", sample_props)


def load_layer(conn: psycopg.Connection, layer: dict) -> None:
    path = RAW_DIR / layer["file"]
    if not path.exists():
        print(f"[SKIP] {path} not found.")
        return

    zone_type = layer["zone_type"]
    source_name = layer["source_name"]
    stem = path.stem
    started_at = datetime.now(timezone.utc)

    print(f"\nLoading {path.name} -> zone_type='{zone_type}' ...")
    with path.open("r", encoding="utf-8") as f:
        payload = json.load(f)
    features = payload.get("features", [])
    if not features:
        print(f"  [WARN] No features in {path.name}.")
        return

    batch: list[tuple] = []
    matched = 0

    with conn.cursor() as cur:
        try:
            for idx, feature in enumerate(features, start=1):
                geometry = feature.get("geometry")
                if not geometry:
                    continue
                props = feature.get("properties") or {}
                if layer["filter_mh"] and not is_maharashtra(props):
                    continue

                name = build_name(props, zone_type, idx)
                parent = pick_first(props, PARENT_KEYS_BY_ZONE.get(zone_type, ()))
                ext_key = build_external_key(props, zone_type, stem, idx, name, parent)

                batch.append((
                    json.dumps(geometry),
                    name,
                    zone_type,
                    ext_key,
                    parent,
                    source_name,
                    Jsonb(props),
                ))
                matched += 1

                if len(batch) >= BATCH_SIZE:
                    cur.executemany(UPSERT_SQL, batch)
                    conn.commit()
                    batch.clear()

            if batch:
                cur.executemany(UPSERT_SQL, batch)
                conn.commit()

            if layer["filter_mh"] and matched == 0:
                sample_keys = list((features[0].get("properties") or {}).keys())
                raise RuntimeError(
                    f"Matched 0 Maharashtra features in {path.name}. "
                    f"Run with --inspect and check property keys: {sample_keys}"
                )

            cur.execute(
                """
                INSERT INTO pipeline_runs (source_name, status, records_loaded, started_at)
                VALUES (%s, 'success', %s, %s)
                """,
                (stem, matched, started_at),
            )
            conn.commit()
            print(f"  [DONE] Processed {matched} Maharashtra feature(s) from {path.name}.")
        except Exception as exc:
            conn.rollback()
            cur.execute(
                """
                INSERT INTO pipeline_runs (source_name, status, records_loaded, error_message, started_at)
                VALUES (%s, 'failed', 0, %s, %s)
                """,
                (stem, str(exc)[:500], started_at),
            )
            conn.commit()
            raise


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--inspect", action="store_true", help="Print property keys of files in data/raw/")
    args = parser.parse_args()

    if args.inspect:
        inspect_files()
        return

    with psycopg.connect(get_conninfo()) as conn:
        for layer in LAYERS:
            load_layer(conn, layer)

        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT zone_type, COUNT(*)
                FROM aoi_boundaries
                GROUP BY zone_type
                ORDER BY zone_type
                """
            )
            print("\n=== PostGIS aoi_boundaries Summary ===")
            for ztype, count in cur.fetchall():
                print(f"  {ztype}: {count}")


if __name__ == "__main__":
    main()