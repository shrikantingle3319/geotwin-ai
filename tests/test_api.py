import asyncio
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from backend.main import app
from backend.routers import layers

client = TestClient(app)


def test_root_and_security_headers():
    res = client.get("/")
    assert res.status_code == 200
    body = res.json()
    assert body["docs"] == "/docs"
    assert res.headers["x-content-type-options"] == "nosniff"
    assert res.headers["x-frame-options"] == "DENY"


def test_health_degraded_without_db_env(monkeypatch):
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"):
        monkeypatch.delenv(key, raising=False)
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "degraded"
    assert body["db_status"] == "not_configured"
    assert isinstance(body["extensions"], dict)


def test_demo_navi_mumbai_geojson():
    res = client.get("/api/aoi/demo-navi-mumbai")
    assert res.status_code == 200
    body = res.json()
    assert body["type"] == "FeatureCollection"
    assert body["metadata"]["data_mode"] == "demo"
    assert body["metadata"]["crs"] == "EPSG:4326"
    assert len(body["features"]) >= 5


def test_subdistricts_requires_filter():
    res = client.get("/api/aoi/subdistricts")
    assert res.status_code == 400


def test_districts_returns_503_when_db_missing(monkeypatch):
    for key in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"):
        monkeypatch.delenv(key, raising=False)
    res = client.get("/api/aoi/districts?state_code=27&simplify=0.005")
    assert res.status_code == 503


def test_layers_registry_and_copernicus_env_alignment(monkeypatch):
    monkeypatch.setenv("COPERNICUS_CLIENT_ID", "placeholder-id")
    res = client.get("/api/layers/registry")
    assert res.status_code == 200
    body = res.json()
    by_id = {item["id"]: item for item in body["sources"]}
    assert "open_meteo" in by_id
    assert "open_meteo_aq" in by_id
    assert "open_meteo_elevation" in by_id
    assert "copernicus_catalog" in by_id
    assert by_id["copernicus"]["configured"] is True
    assert by_id["copernicus_catalog"]["requires_key"] is False


def test_missing_api_keys_return_helpful_fallback(monkeypatch):
    monkeypatch.delenv("OPENAQ_API_KEY", raising=False)
    monkeypatch.delenv("EBIRD_API_TOKEN", raising=False)

    r1 = client.get("/api/layers/openaq?lat=19.033&lon=73.0297")
    assert r1.status_code == 200
    assert r1.json()["status"] == "missing_api_key"
    assert r1.json()["freshness_mode"] == "unavailable"

    r2 = client.get("/api/layers/ebird?lat=19.033&lon=73.0297")
    assert r2.status_code == 200
    assert r2.json()["status"] == "missing_api_key"


def test_ml_readiness_honest_status():
    res = client.get("/api/analytics/ml-readiness")
    assert res.status_code == 200
    body = res.json()
    assert body["ml_baseline"]["status"] == "not_trained"
    assert body["ml_baseline"]["metrics"] is None
    assert body["dl_satellite"]["status"] == "catalog_live_tiles_pending"
    assert body["dl_satellite"]["metrics"] is None


def test_weather_summary_with_mocked_forecast():
    fake_env = {
        "status": "ok",
        "freshness_mode": "live",
        "attribution": "Weather data by Open-Meteo.com (CC BY 4.0)",
        "license": "CC-BY-4.0",
        "retrieval_time": "2026-12-20T16:00:00+00:00",
        "data": {
            "latitude": 19.033,
            "longitude": 73.0297,
            "timezone": "Asia/Kolkata",
            "hourly_units": {"temperature_2m": "°C", "relative_humidity_2m": "%", "precipitation": "mm", "wind_speed_10m": "km/h"},
            "hourly": {
                "time": ["2026-12-20T00:00", "2026-12-20T01:00", "2026-12-20T02:00", "2026-12-20T03:00", "2026-12-20T04:00", "2026-12-20T05:00"],
                "temperature_2m": [25.0, 26.0, 29.0, 32.5, 31.0, 27.5],
                "relative_humidity_2m": [70, 68, 60, 52, 55, 64],
                "precipitation": [0.0, 0.0, 0.2, 0.0, 0.0, 0.0],
                "wind_speed_10m": [8.0, 9.0, 11.0, 12.0, 10.0, 9.0],
            },
        },
    }
    with patch("backend.routers.analytics.get_open_meteo_forecast", new=AsyncMock(return_value=fake_env)):
        res = client.get("/api/analytics/navi-mumbai/weather-summary?hours=6")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["metrics"]["temperature"]["min"] == 25.0
    assert body["metrics"]["temperature"]["max"] == 32.5
    assert body["metrics"]["heat_threshold_hours_gte_32c"] == 1
    assert body["metrics"]["total_precipitation_mm"] == 0.2


def test_air_quality_summary_with_mocked_aq():
    fake_aq = {
        "status": "ok",
        "freshness_mode": "live",
        "attribution": "Air quality model data by Open-Meteo / CAMS (CC BY 4.0)",
        "license": "CC-BY-4.0",
        "retrieval_time": "2026-12-20T16:00:00+00:00",
        "data": {
            "latitude": 19.0,
            "longitude": 73.0,
            "timezone": "Asia/Kolkata",
            "current": {"pm2_5": 18.2, "pm10": 32.0, "european_aqi": 45},
            "hourly_units": {"pm2_5": "µg/m³", "pm10": "µg/m³", "european_aqi": "EAQI"},
            "hourly": {
                "time": ["2026-12-20T00:00", "2026-12-20T01:00", "2026-12-20T02:00", "2026-12-20T03:00", "2026-12-20T04:00", "2026-12-20T05:00"],
                "pm2_5": [10.0, 14.0, 16.0, 20.0, 22.0, 12.0],
                "pm10": [20.0, 24.0, 28.0, 35.0, 40.0, 22.0],
                "european_aqi": [30, 38, 42, 48, 50, 35],
            },
        },
    }
    with patch("backend.routers.analytics.get_open_meteo_aq", new=AsyncMock(return_value=fake_aq)):
        res = client.get("/api/analytics/navi-mumbai/air-quality-summary?hours=6")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["metrics"]["hours_pm2_5_gt_15"] == 3
    assert body["current"]["pm2_5"] == 18.2


def test_geojson_converters():
    inat_fc = layers._inat_to_geojson({
        "results": [
            {
                "id": 101,
                "geojson": {"type": "Point", "coordinates": [73.03, 19.04]},
                "taxon": {"preferred_common_name": "Greater Flamingo", "name": "Phoenicopterus roseus"},
                "quality_grade": "research",
            }
        ]
    })
    assert inat_fc["type"] == "FeatureCollection"
    assert inat_fc["features"][0]["properties"]["name"] == "Greater Flamingo"

    osm_fc = layers._overpass_to_geojson({
        "elements": [
            {"type": "way", "id": 55, "center": {"lat": 19.06, "lon": 73.01}, "tags": {"name": "City Hospital", "amenity": "hospital"}}
        ]
    }, "hospital")
    assert osm_fc["type"] == "FeatureCollection"
    assert osm_fc["features"][0]["geometry"]["coordinates"] == [73.01, 19.06]
    assert osm_fc["features"][0]["properties"]["name"] == "City Hospital"


def test_weather_summary_handles_upstream_outage():
    fake_err = {"status": "upstream_error", "freshness_mode": "unavailable", "error": "timeout", "note": "down"}
    with patch("backend.routers.analytics.get_open_meteo_forecast", new=AsyncMock(return_value=fake_err)):
        res = client.get("/api/analytics/navi-mumbai/weather-summary?hours=6")
    assert res.status_code == 200
    assert res.json()["status"] == "unavailable"
    assert res.json()["metrics"] is None


def test_rag_query_no_key_fallback(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    res = client.post("/api/rag/query", json={"query": "Tell me about Sanpada"})
    assert res.status_code == 200
    body = res.json()
    assert body["mode"] == "grounded_retrieval_only"
    assert body["llm_configured"] is False
    assert "nm-sanpada" in body["matched_aoi_ids"]
    assert len(body["citations"]) >= 1


def test_rag_query_validation():
    res = client.post("/api/rag/query", json={"query": "x"})
    assert res.status_code == 422


def test_cache_helper_marks_cached():
    layers._CACHE.clear()
    layers._cache_set("test_key", {"source_id": "open_meteo", "freshness_mode": "live"}, ttl=60)
    hit = layers._cache_get("test_key")
    assert hit is not None
    assert hit["freshness_mode"] == "cached"
    asyncio.run(asyncio.sleep(0))


def test_what_if_simulator():
    res = client.post(
        "/api/simulate/what-if",
        json={"rainfall_delta_pct": 40, "vegetation_delta_pct": -20, "urbanization_delta_pct": 15},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["model_type"] == "transparent_parametric_heuristic"
    assert body["data_mode"] == "demo_simulation"
    assert len(body["results"]) == 6
    assert all(0.0 <= r["simulated_index"] <= 1.0 for r in body["results"])
    assert body["results"][0]["simulated_index"] > body["results"][0]["baseline_index"]


def test_feedback_endpoint():
    res = client.post(
        "/api/feedback",
        json={"category": "data", "message": "Check Sanpada boundary alignment", "aoi_id": "nm-sanpada"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "logged_in_memory"
    assert body["id"].startswith("fb-")


def test_gbif_to_geojson_converter():
    fc = layers._gbif_to_geojson({
        "results": [
            {"key": 77, "decimalLatitude": 19.05, "decimalLongitude": 73.02, "vernacularName": "Purple Heron", "scientificName": "Ardea purpurea"}
        ]
    })
    assert fc["type"] == "FeatureCollection"
    assert fc["features"][0]["properties"]["name"] == "Purple Heron"


def test_rag_includes_evidence_graph(monkeypatch):
    monkeypatch.delenv("LLM_API_KEY", raising=False)
    res = client.post("/api/rag/query", json={"query": "Tell me about Sanpada"})
    assert res.status_code == 200
    body = res.json()
    assert isinstance(body.get("evidence_graph"), list)
    assert len(body["evidence_graph"]) >= 1
    assert "counterclaim" in body["evidence_graph"][0]
