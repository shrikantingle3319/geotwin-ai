# GeoTwin AI

Software-only geospatial digital-twin and environmental intelligence platform focused on **Navi Mumbai, Maharashtra, India** (with Maharashtra-wide PostGIS AOI support).

## Architecture & Stack

- **Frontend (`frontend/`)**: React 19, Vite 8, Tailwind CSS 4, MapLibre GL JS 6, Zustand 5 (JavaScript/JSX)
- **Backend (`backend/`)**: FastAPI, Uvicorn, `psycopg[binary]` 3, `httpx`, `python-dotenv` (Python 3.11+)
- **Database (`db/`)**: PostgreSQL 17 + PostGIS 3.7 + `pgvector` (via Docker Compose)
- **Pipelines (`pipelines/`)**: AOI boundary ingestion (`load_aoi.py`, `load_all_mh.py`) and Open-Meteo sync (`open_meteo.py`)
- **Tests (`tests/`)**: `pytest` + FastAPI `TestClient`
- **CI (`.github/workflows/ci.yml`)**: Python compile + pytest and Node 22 lint + build

## Local Setup

### 1. Environment variables
```bash
cp .env.example .env
# Edit .env with local PostgreSQL credentials and any optional API keys
```
Never commit `.env` or real secrets.

### 2. Database (optional for demo mode)
```bash
docker compose up -d --build
psql "postgresql://$POSTGRES_USER:$POSTGRES_PASSWORD@127.0.0.1:15432/$POSTGRES_DB" -f db/schema.sql
psql "postgresql://$POSTGRES_USER:$POSTGRES_PASSWORD@127.0.0.1:15432/$POSTGRES_DB" -f db/schema_upgrade_mh.sql
psql "postgresql://$POSTGRES_USER:$POSTGRES_PASSWORD@127.0.0.1:15432/$POSTGRES_DB" -f db/schema_layers.sql
psql "postgresql://$POSTGRES_USER:$POSTGRES_PASSWORD@127.0.0.1:15432/$POSTGRES_DB" -f db/migrations/001_mvp_indexes_and_registry.sql
```
If PostgreSQL is not running or configured, `/health` reports `degraded` (`db_status: "not_configured"` or `"unreachable"`) and the UI falls back to clearly labelled **DEMO AOI** reference nodes for Navi Mumbai (`EPSG:4326`).

### 3. Backend
```bash
pip install -r requirements.txt pytest
uvicorn backend.main:app --reload --port 8000
```
Interactive OpenAPI docs: `http://127.0.0.1:8000/docs`

### 4. Frontend (requires Node 20.19+ or 22.12+)
```bash
cd frontend
npm ci
npm run dev
```
App opens at `http://localhost:5173` and proxies `/api` and `/health` to `http://127.0.0.1:8000`.

## Key API Endpoints

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/health` | DB & PostGIS/`pgvector` health check (never crashes when unconfigured) |
| `GET` | `/api/aoi/demo-navi-mumbai` | Approximate Navi Mumbai reference demo nodes (`data_mode: "demo"`, `EPSG:4326`) |
| `GET` | `/api/aoi/districts` | PostGIS districts GeoJSON (`q`, `state_code`, `simplify`) |
| `GET` | `/api/aoi/subdistricts` | PostGIS subdistricts GeoJSON (`district`, `district_id`, `bbox`, `simplify`) |
| `GET` | `/api/layers/registry` | Configured data sources, licenses, and env-key status |
| `GET` | `/api/layers/open_meteo` | Live/cached Open-Meteo current weather with provenance envelope |
| `GET` | `/api/layers/open_meteo/forecast` | Hourly forecast (6–72h) from Open-Meteo |
| `GET` | `/api/layers/openaq` | OpenAQ v3 locations (returns `missing_api_key` without `OPENAQ_API_KEY`) |
| `GET` | `/api/layers/osm_overpass` | OSM Overpass query (`water`, `forest`, `hospital`, `road`) |
| `GET` | `/api/analytics/navi-mumbai/weather-summary` | Reproducible descriptive weather summary with methodology & limitations |
| `GET` | `/api/analytics/ml-readiness` | Honest ML/DL data-gap and readiness report |
| `POST` | `/api/rag/query` | Grounded retrieval with source citations & no-key deterministic fallback |

## Data Sources, Freshness & Licences

- **Open-Meteo** (`CC-BY-4.0`, no key): model forecast weather, not in-situ municipal sensors.
- **OpenStreetMap Overpass** (`ODbL`, no key): infrastructure/landuse queries.
- **GBIF / iNaturalist** (`CC-BY-4.0 / CC0 / varies`, no key): observation records only.
- **OpenAQ** (`CC-BY-4.0`, `OPENAQ_API_KEY`), **eBird** (`EBIRD_API_TOKEN`), **GFW** (`GFW_API_KEY`), **CPCB / data.gov.in** (`DATA_GOV_IN_API_KEY`), **Copernicus Data Space** (`COPERNICUS_CLIENT_ID`), **GEE** (`GEE_SERVICE_ACCOUNT`): gracefully return `missing_api_key` or `pending_etl` when unconfigured.
- Demo Navi Mumbai polygons (`backend/data/navi_mumbai_demo.py`) are approximate reference geometries only (`data_mode: "demo"`, `EPSG:4326`).

## ML/DL & AI Status

- **Classical ML baseline**: `not_trained` — requires aligned historical CPCB/OpenAQ station target series and meteorological covariates with a time-based split.
- **Satellite DL pipeline**: `integration_point_ready` — requires Copernicus Data Space credentials and labeled imagery patches. No real-time satellite imagery is claimed.
- **AI assistant**: `grounded_retrieval_only` — deterministic retrieval over verified registry metadata, demo AOI metadata, and live Open-Meteo readings when available. No LLM hallucination; graceful fallback when `LLM_API_KEY` is unset.

## Testing

```bash
pytest -q
cd frontend && npm run lint && npm run build
```

## Security Notes

- Parameterised SQL queries only (`psycopg`).
- Security response headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`).
- Environment-driven CORS (`CORS_ORIGINS`).
- No authentication/RBAC yet; add API auth, rate limiting, and TLS termination before public production release.

## Deployment Status

**NOT DEPLOYED** — no authorized hosting provider credentials are configured in this repository. Use `docker-compose.yml` for local PostGIS, and deploy backend/frontend to your preferred platform with the variables listed in `.env.example`.
