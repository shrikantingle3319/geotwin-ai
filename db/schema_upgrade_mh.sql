ALTER TABLE aoi_boundaries
    ADD COLUMN IF NOT EXISTS external_key TEXT,
    ADD COLUMN IF NOT EXISTS parent_name TEXT;

UPDATE aoi_boundaries
SET external_key = name
WHERE external_key IS NULL;

ALTER TABLE aoi_boundaries
    ALTER COLUMN external_key SET NOT NULL;

ALTER TABLE aoi_boundaries
    DROP CONSTRAINT IF EXISTS aoi_boundaries_zone_type_name_key;

CREATE UNIQUE INDEX IF NOT EXISTS idx_aoi_boundaries_zone_extkey
    ON aoi_boundaries (zone_type, external_key);

CREATE INDEX IF NOT EXISTS idx_aoi_boundaries_zone_parent
    ON aoi_boundaries (zone_type, parent_name);