CREATE TABLE IF NOT EXISTS analysis_runs (
    id BIGSERIAL PRIMARY KEY,
    analysis_type TEXT NOT NULL,
    aoi_name TEXT NOT NULL,
    source_name TEXT NOT NULL,
    time_range_start TIMESTAMPTZ,
    time_range_end TIMESTAMPTZ,
    metrics JSONB NOT NULL DEFAULT '{}'::jsonb,
    methodology TEXT NOT NULL,
    limitations TEXT,
    data_mode TEXT NOT NULL CHECK (data_mode IN ('live', 'cached', 'delayed', 'demo')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_analysis_runs_type_created
    ON analysis_runs (analysis_type, created_at DESC);

INSERT INTO data_source_registry (id, name, category, mode, requires_key, status, license, attribution)
VALUES
    ('open_meteo', 'Open-Meteo Weather', 'weather', 'live', FALSE, 'configured', 'CC-BY-4.0', 'Weather data by Open-Meteo.com (CC BY 4.0)'),
    ('openaq', 'OpenAQ Air Quality', 'air_quality', 'live', TRUE, 'requires_key', 'CC-BY-4.0', 'OpenAQ'),
    ('osm_overpass', 'OpenStreetMap Overpass', 'infrastructure', 'live', FALSE, 'configured', 'ODbL', '© OpenStreetMap contributors'),
    ('gbif', 'GBIF Species Occurrences', 'biodiversity', 'live', FALSE, 'configured', 'CC-BY-4.0 / CC0', 'GBIF.org'),
    ('inaturalist', 'iNaturalist Observations', 'biodiversity', 'live', FALSE, 'configured', 'CC-BY-NC / varies', 'iNaturalist'),
    ('copernicus', 'Copernicus Data Space (Sentinel)', 'satellite', 'tiles', TRUE, 'requires_key', 'Copernicus Open Access', 'ESA / Copernicus Data Space Ecosystem'),
    ('india_wris', 'India-WRIS Water Resources', 'water', 'etl', FALSE, 'pending_etl', 'GODL-India', 'India-WRIS / CWC'),
    ('cpcb', 'CPCB National AQI', 'air_quality', 'etl', TRUE, 'requires_key', 'GODL-India', 'CPCB / data.gov.in')
ON CONFLICT (id) DO UPDATE SET
    name = EXCLUDED.name,
    category = EXCLUDED.category,
    mode = EXCLUDED.mode,
    requires_key = EXCLUDED.requires_key,
    license = EXCLUDED.license,
    attribution = EXCLUDED.attribution;
