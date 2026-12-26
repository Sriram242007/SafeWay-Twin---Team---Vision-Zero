# Blackspot Zero — Data Pipeline & Split Methodology

> **Note:** The preprocessing pipeline in `src/preprocessing/` is complete and verified. Do not modify `src/preprocessing/` or `data/processed/` without explicit architectural approval.

---

## 1. Audited Raw Datasets & Disposition

1. **PMGSY Tamil Nadu Rural Network + Habitations + Facilities + HOTOSM + HeiGIT**
   - `Road_DRRP3.shp`: `74,113` raw LineStrings (`71,049` unique `ER_ID` segments after deduplication).
   - `Habitation2.shp`: `66,555` habitation points (`1,305` missing `TOT_POPULA` imputed via block/district medians).
   - `Facilities.shp`: `28,299` points (`Transport/Admin`, `Education`, `Medical`, `Agro`).
   - `hotosm_ind_education_facilities_polygons_geojson.geojson`: Filtered to Tamil Nadu bounding box `[76.15, 8.00, 80.45, 13.70]`; `100%`-null `capacity:persons` dropped.
   - `classified-roads.parquet` (HeiGIT): Streamed `1,248,615` rows and filtered `195,326` OSM/DL surface segments intersecting Tamil Nadu.
2. **BharatPotHole** (`7,074` raw dashcam images):
   - Audited and fixed **89/92 test** and **107/111 val** video-session overlap with train.
   - Removed `86` exact MD5 duplicate images -> `6,988` unique images.
   - Converted `361` polygon segmentation annotations (`>5` tokens) into normalized `[0, 1]` 5-column YOLO bounding boxes (`11,539` total boxes).
3. **IndiaScene365** (`1,002` raw PNGs):
   - Removed `266` MD5 duplicates (`Day2Rainy/Day` and `Day2fog/Day` were identical) -> `736` unique images (`252` rainy, `248` day_clear, `236` foggy).
   - Documented corrupted `<name>` tags in `XML Files/Day`; exported valid `Foggy` & `Rainy` Pascal VOC annotations (`1,013` boxes) separately.
4. **MoRTH 2024 Road Accident CSVs** (`7` files):
   - Excluded exact MD5 duplicate `road-accidents-2024-type-of-violation (1).csv`.
   - Stripped UTF-8 BOM, parsed Indian comma-formatted numbers (`"1,77,175"` -> `177175`), decoupled interleaved `% share` rows, and generated `morth_risk_priors.json`.
5. **Excluded / Metadata-Only Sources**:
   - `gcc-states.gpkg` (`1,891,372` roads): Verified bounding box `lon [34.4965, 59.8364]`, `lat [16.1559, 32.7387]` (GCC / Arabian Peninsula; `0` India overlap) -> **Excluded**.
   - `gt_detection/*.json`: ACDC reference annotations (`800` train / `9,631` boxes; `203` val / `2,211` boxes; `500` test refs) without image binaries -> **Metadata audit only**.

---

## 2. Engineered Feature Sets

### Road Safety Passport (`45` tabular columns + `geometry` in GeoParquet)
- **Geometry & Curvature (`EPSG:32644`):** `length_m`, `straight_dist_m`, `sinuosity`, `n_vertices`, `vertex_density_per_km`, `max_deflection_deg`, `mean_deflection_deg`, `sharp_curve_count`, `hairpin_count`, `min_curve_radius_m`.
- **Speed–Geometry Intelligence:** `design_speed_kmph`, `advisory_speed_kmph`, `speed_geometry_gap_kmph`, `speed_incompatibility_ratio`.
- **Surface Enrichment:** `osm_highway`, `surface_clean` (`paved` / `unpaved` / `unknown`), `surface_match_dist_m`, `surface_dl_preds`.
- **VRU & Facility Exposure:** `nearest_habitation_m`, `habitations_250m`, `pop_within_250m`, `edu_pmgsy_250m`, `medical_250m`, `agro_250m`, `transport_admin_250m`, `total_facilities_250m`, `osm_edu_150m`, `school_zone_flag`.
- **Risk & Interventions:** `passport_risk_score` (`0–100`), `risk_tier` (`low` / `medium` / `high` / `critical`), `is_high_or_critical`, `recommended_intervention`, `centroid_lon`, `centroid_lat`.

### IndiaScene365 Visibility Features (`25` columns)
- `mean_luminance`, `std_luminance`, `p5_luminance`, `p95_luminance`, `michelson_contrast`, `rms_contrast`, `laplacian_var`, `sobel_edge_density`, `dark_channel_mean`, `dark_channel_p90`, `mean_saturation`, `std_saturation`, `blue_red_ratio`, `gray_world_deviation`, `low_visibility_index`.

---

## 3. Leak-Free Split Guarantees

- **Road Safety Passport:** Grouped by `district_id` (`38` groups) -> `50,786` train / `9,709` val / `10,554` test (`0` district overlap).
- **BharatPotHole YOLO:** Grouped by `video_session_id` (`162` sessions) -> `4,735` train / `1,068` val / `1,185` test (`0` session overlap, `0` MD5 overlap).
- **IndiaScene365 Weather:** Deduplicated by MD5 -> stratified `515` train / `110` val / `111` test (`0` MD5 overlap).
