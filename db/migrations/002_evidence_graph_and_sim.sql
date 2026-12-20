CREATE TABLE IF NOT EXISTS evidence_claims (
    id BIGSERIAL PRIMARY KEY,
    claim_text TEXT NOT NULL,
    source_id TEXT REFERENCES data_source_registry(id),
    aoi_name TEXT,
    data_mode TEXT NOT NULL CHECK (data_mode IN ('live', 'cached', 'delayed', 'demo', 'metadata', 'demo_simulation')),
    model_version TEXT,
    confidence DOUBLE PRECISION CHECK (confidence IS NULL OR (confidence >= 0 AND confidence <= 1)),
    uncertainty_note TEXT,
    observed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS spectral_indices (
    id BIGSERIAL PRIMARY KEY,
    aoi_name TEXT NOT NULL,
    source_id TEXT NOT NULL REFERENCES data_source_registry(id),
    product_id TEXT,
    acquired_at TIMESTAMPTZ NOT NULL,
    cloud_cover_pct DOUBLE PRECISION,
    ndvi_mean DOUBLE PRECISION,
    ndwi_mean DOUBLE PRECISION,
    ndbi_mean DOUBLE PRECISION,
    geom geometry(MultiPolygon, 4326),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_spectral_indices_geom
    ON spectral_indices USING GIST (geom);

CREATE TABLE IF NOT EXISTS simulation_runs (
    id BIGSERIAL PRIMARY KEY,
    aoi_id TEXT,
    model_type TEXT NOT NULL,
    inputs JSONB NOT NULL,
    results JSONB NOT NULL,
    uncertainty_note TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
