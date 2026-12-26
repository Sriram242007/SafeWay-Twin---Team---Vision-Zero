-- Blackspot Zero PostgreSQL + PostGIS Target Schema
-- Spatial CRS: EPSG:4326 (WGS 84) for storage & API exchange; EPSG:32644 for metric analysis.

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE TABLE IF NOT EXISTS road_safety_passports (
    er_id                       BIGINT PRIMARY KEY,
    state_id                    INTEGER,
    block_id                    INTEGER,
    district_i                  DOUBLE PRECISION,
    drrp_road_                  TEXT,
    road_catego                 TEXT,
    road_name                   TEXT,
    road_owner                  TEXT,
    district_imputed_flag       SMALLINT NOT NULL DEFAULT 0,
    district_id                 INTEGER NOT NULL,
    length_m                    DOUBLE PRECISION,
    straight_dist_m             DOUBLE PRECISION,
    sinuosity                   DOUBLE PRECISION,
    n_vertices                  INTEGER,
    max_deflection_deg          DOUBLE PRECISION,
    mean_deflection_deg         DOUBLE PRECISION,
    sharp_curve_count           INTEGER,
    hairpin_count               INTEGER,
    min_curve_radius_m          DOUBLE PRECISION,
    vertex_density_per_km       DOUBLE PRECISION,
    design_speed_kmph           DOUBLE PRECISION,
    advisory_speed_kmph         DOUBLE PRECISION,
    speed_geometry_gap_kmph     DOUBLE PRECISION,
    speed_incompatibility_ratio DOUBLE PRECISION,
    osm_highway                 TEXT,
    surface_clean               TEXT,
    surface_match_dist_m        DOUBLE PRECISION,
    surface_dl_preds            INTEGER,
    nearest_habitation_m        DOUBLE PRECISION,
    habitations_250m            INTEGER,
    pop_within_250m             DOUBLE PRECISION,
    edu_pmgsy_250m              INTEGER,
    medical_250m                INTEGER,
    agro_250m                   INTEGER,
    transport_admin_250m        INTEGER,
    total_facilities_250m       INTEGER,
    osm_edu_150m                INTEGER,
    school_zone_flag            SMALLINT,
    passport_risk_score         DOUBLE PRECISION,
    risk_tier                   TEXT,
    is_high_or_critical         SMALLINT,
    recommended_intervention    TEXT,
    split                       TEXT,
    centroid_lon                DOUBLE PRECISION,
    centroid_lat                DOUBLE PRECISION,
    geometry                    GEOMETRY(LineString, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_passports_geom_gist
    ON road_safety_passports USING GIST (geometry);

CREATE INDEX IF NOT EXISTS idx_passports_district_tier_score
    ON road_safety_passports (district_id, risk_tier, passport_risk_score DESC);

CREATE INDEX IF NOT EXISTS idx_passports_drrp_road
    ON road_safety_passports (drrp_road_);

CREATE TABLE IF NOT EXISTS hazard_reports (
    report_id    TEXT PRIMARY KEY,
    er_id        BIGINT REFERENCES road_safety_passports(er_id) ON DELETE SET NULL,
    hazard_type  TEXT NOT NULL,
    lat          DOUBLE PRECISION NOT NULL,
    lon          DOUBLE PRECISION NOT NULL,
    description  TEXT,
    source       TEXT NOT NULL,
    reported_at  TIMESTAMPTZ NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    geom         GEOMETRY(Point, 4326) NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_hazard_reports_geom_gist
    ON hazard_reports USING GIST (geom);

CREATE INDEX IF NOT EXISTS idx_hazard_reports_er_id
    ON hazard_reports (er_id);
