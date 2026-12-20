CREATE TABLE IF NOT EXISTS data_source_registry (
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  category TEXT NOT NULL,
  mode TEXT NOT NULL CHECK (mode IN ('live', 'etl', 'tiles')),
  requires_key BOOLEAN NOT NULL DEFAULT FALSE,
  status TEXT NOT NULL DEFAULT 'configured',
  license TEXT,
  attribution TEXT,
  last_synced_at TIMESTAMPTZ,
  last_error TEXT
);

CREATE TABLE IF NOT EXISTS layer_observations (
  id BIGSERIAL PRIMARY KEY,
  source_id TEXT NOT NULL REFERENCES data_source_registry(id),
  district_lgd TEXT,
  observed_at TIMESTAMPTZ,
  metric_key TEXT,
  metric_value DOUBLE PRECISION,
  unit TEXT,
  properties JSONB NOT NULL DEFAULT '{}'::jsonb,
  geom geometry(Geometry, 4326),
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_layer_obs_source_district
  ON layer_observations (source_id, district_lgd, observed_at DESC);
CREATE INDEX IF NOT EXISTS idx_layer_obs_geom
  ON layer_observations USING GIST (geom);