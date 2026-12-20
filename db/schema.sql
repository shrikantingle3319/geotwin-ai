CREATE TABLE IF NOT EXISTS aoi_boundaries (
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    zone_type TEXT NOT NULL,
    source_name TEXT NOT NULL,
    properties JSONB NOT NULL DEFAULT '{}'::jsonb,
    geom GEOMETRY(MultiPolygon, 4326) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (zone_type, name)
);

CREATE INDEX IF NOT EXISTS idx_aoi_boundaries_geom
ON aoi_boundaries USING GIST (geom);

CREATE TABLE IF NOT EXISTS weather_observations (
    id BIGSERIAL PRIMARY KEY,
    aoi_id INTEGER NOT NULL REFERENCES aoi_boundaries(id) ON DELETE CASCADE,
    observed_at TIMESTAMPTZ NOT NULL,
    temperature_2m DOUBLE PRECISION,
    relative_humidity_2m DOUBLE PRECISION,
    precipitation DOUBLE PRECISION,
    wind_speed_10m DOUBLE PRECISION,
    weather_code INTEGER,
    source_name TEXT NOT NULL DEFAULT 'Open-Meteo',
    fetched_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (aoi_id, observed_at, source_name)
);

CREATE INDEX IF NOT EXISTS idx_weather_aoi_time
ON weather_observations (aoi_id, observed_at DESC);

CREATE TABLE IF NOT EXISTS pipeline_runs (
    id BIGSERIAL PRIMARY KEY,
    source_name TEXT NOT NULL,
    status TEXT NOT NULL,
    records_loaded INTEGER NOT NULL DEFAULT 0,
    error_message TEXT,
    started_at TIMESTAMPTZ NOT NULL,
    finished_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Already in your schema:
CREATE INDEX IF NOT EXISTS idx_aoi_boundaries_geom
ON aoi_boundaries USING GIST (geom);

-- Add these for fast state filtering (adjust if these are top-level columns instead of JSONB):
CREATE INDEX IF NOT EXISTS idx_aoi_stcode11
ON aoi_boundaries ((properties->>'stcode11'));

CREATE INDEX IF NOT EXISTS idx_aoi_state_lgd
ON aoi_boundaries ((properties->>'state_lgd'));