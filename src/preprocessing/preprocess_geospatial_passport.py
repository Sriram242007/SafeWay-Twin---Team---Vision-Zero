"""Preprocess PMGSY Tamil Nadu + HeiGIT + HOTOSM geospatial data into Road Safety Passport splits."""

from __future__ import annotations

import json
import math
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import pyarrow.parquet as pq
import shapely
from shapely.geometry import LineString

from .config import (
    CATEGORY_DESIGN_SPEED_KMPH,
    HAIRPIN_ANGLE_DEG,
    HEIGIT_PARQUET,
    PMGSY_EDU_GEOJSON,
    PMGSY_RURAL_DIR,
    PROCESSED_ROOT,
    RANDOM_SEED,
    SHARP_CURVE_ANGLE_DEG,
    SPLIT_RATIOS,
    SUPERELEVATION_PLUS_FRICTION,
    TN_BBOX,
    TN_METRIC_CRS,
    WGS84_CRS,
)


def _circumradius_3pts(p1: np.ndarray, p2: np.ndarray, p3: np.ndarray) -> float:
    """Compute radius of circle passing through 3 2D points; returns inf if collinear."""
    a = float(np.linalg.norm(p2 - p1))
    b = float(np.linalg.norm(p3 - p2))
    c = float(np.linalg.norm(p1 - p3))
    if a < 1e-3 or b < 1e-3 or c < 1e-3:
        return math.inf
    # Twice triangle area via 2D cross product
    area2 = abs((p2[0] - p1[0]) * (p3[1] - p1[1]) - (p2[1] - p1[1]) * (p3[0] - p1[0]))
    if area2 < 1e-3:
        return math.inf
    return (a * b * c) / (2.0 * area2)


def _compute_geometry_metrics(geom: LineString) -> tuple[float, float, int, float, float, int, int, float]:
    """Extract curvature, deflection, sinuosity, and min curve radius from metric LineString."""
    length_m = float(geom.length)
    coords = np.asarray(geom.coords, dtype=np.float64)[:, :2]
    n_vertices = int(len(coords))
    if n_vertices < 2 or length_m <= 0.0:
        return 0.0, 1.0, n_vertices, 0.0, 0.0, 0, 0, 2000.0

    straight_m = float(np.linalg.norm(coords[-1] - coords[0]))
    sinuosity = float(min(10.0, length_m / max(straight_m, 1.0)))

    # Simplify with 2m tolerance to remove GPS/digitizing micro-jitter before curve analysis
    simp = geom.simplify(2.0, preserve_topology=True)
    s_coords = np.asarray(simp.coords, dtype=np.float64)[:, :2]
    if len(s_coords) < 3:
        return straight_m, sinuosity, n_vertices, 0.0, 0.0, 0, 0, 2000.0

    vecs = np.diff(s_coords, axis=0)
    seg_lens = np.linalg.norm(vecs, axis=1)
    # Keep non-degenerate segments
    valid = seg_lens > 1.0
    if valid.sum() < 2:
        return straight_m, sinuosity, n_vertices, 0.0, 0.0, 0, 0, 2000.0

    angles = []
    radii = []
    for i in range(len(s_coords) - 2):
        v1 = s_coords[i + 1] - s_coords[i]
        v2 = s_coords[i + 2] - s_coords[i + 1]
        n1 = float(np.linalg.norm(v1))
        n2 = float(np.linalg.norm(v2))
        if n1 < 1.0 or n2 < 1.0:
            continue
        cos_t = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
        deg = math.degrees(math.acos(cos_t))
        angles.append(deg)
        if deg >= 8.0:
            r = _circumradius_3pts(s_coords[i], s_coords[i + 1], s_coords[i + 2])
            if math.isfinite(r):
                radii.append(max(10.0, min(2000.0, r)))

    if not angles:
        return straight_m, sinuosity, n_vertices, 0.0, 0.0, 0, 0, 2000.0

    max_def = float(max(angles))
    mean_def = float(np.mean(angles))
    sharp_cnt = int(sum(1 for a in angles if a >= SHARP_CURVE_ANGLE_DEG))
    hairpin_cnt = int(sum(1 for a in angles if a >= HAIRPIN_ANGLE_DEG))
    min_r = float(min(radii)) if radii else 2000.0
    return straight_m, sinuosity, n_vertices, max_def, mean_def, sharp_cnt, hairpin_cnt, min_r


def _load_heigit_tn() -> gpd.GeoDataFrame:
    """Stream HeiGIT classified-roads.parquet and filter strictly to Tamil Nadu bounding box."""
    pf = pq.ParquetFile(HEIGIT_PARQUET)
    cols = [
        "osm_id",
        "highway",
        "surface",
        "osm_surface_class",
        "pred_class",
        "combined_surface_DL_priority",
        "n_of_predictions_used",
        "geometry",
    ]
    minx, miny, maxx, maxy = TN_BBOX
    chunks = []
    for rg in range(pf.num_row_groups):
        df = pf.read_row_group(rg, columns=cols).to_pandas()
        geoms = shapely.from_wkb(df["geometry"].values)
        b = shapely.bounds(geoms)
        mask = (b[:, 2] >= minx) & (b[:, 0] <= maxx) & (b[:, 3] >= miny) & (b[:, 1] <= maxy)
        if mask.any():
            sub = df.loc[mask].drop(columns=["geometry"]).copy()
            sub_gdf = gpd.GeoDataFrame(sub, geometry=geoms[mask], crs=WGS84_CRS)
            chunks.append(sub_gdf)
    heigit_tn = gpd.GeoDataFrame(pd.concat(chunks, ignore_index=True), crs=WGS84_CRS)
    heigit_tn = heigit_tn[heigit_tn.geometry.notna() & ~heigit_tn.geometry.is_empty].copy()
    return heigit_tn


def _assign_district_grouped_splits(df: pd.DataFrame) -> pd.Series:
    """Assign train/val/test by DISTRICT_I with zero district overlap and balanced high-risk ratio."""
    rng = np.random.default_rng(RANDOM_SEED)
    grp = (
        df.groupby("district_id")
        .agg(n_roads=("ER_ID", "count"), n_high=("is_high_or_critical", "sum"))
        .reset_index()
    )
    grp["_rand"] = rng.random(len(grp))
    grp = grp.sort_values(["n_roads", "_rand"], ascending=[False, True]).reset_index(drop=True)

    tot_roads = float(grp["n_roads"].sum())
    tot_high = max(1.0, float(grp["n_high"].sum()))
    targets = {"train": SPLIT_RATIOS[0], "val": SPLIT_RATIOS[1], "test": SPLIT_RATIOS[2]}
    cur_roads = {"train": 0.0, "val": 0.0, "test": 0.0}
    cur_high = {"train": 0.0, "val": 0.0, "test": 0.0}

    dist_to_split: dict[int, str] = {}
    for _, row in grp.iterrows():
        best = max(
            ("train", "val", "test"),
            key=lambda s: (targets[s] - cur_roads[s] / tot_roads) + (targets[s] - cur_high[s] / tot_high),
        )
        dist_to_split[int(row["district_id"])] = best
        cur_roads[best] += row["n_roads"]
        cur_high[best] += row["n_high"]

    return df["district_id"].map(dist_to_split)


def _recommend_intervention(row: pd.Series) -> str:
    if row["school_zone_flag"] == 1 and row["passport_risk_score"] >= 35.0:
        return "school_zone_rumble_strips_and_signage"
    if row["speed_geometry_gap_kmph"] >= 15.0 or row["hairpin_count"] >= 1:
        return "curve_chevron_signs_and_solar_studs"
    if row["surface_clean"] == "unpaved" and row["RoadCatego"] in {"NH", "SH", "MDR", "RR(ODR)"}:
        return "unpaved_surface_upgradation"
    if row["pop_within_250m"] >= 500 and row["passport_risk_score"] >= 40.0:
        return "vru_shoulder_and_lighting_package"
    if row["passport_risk_score"] >= 30.0:
        return "advisory_speed_delineators"
    return "routine_monitoring"


def run_geospatial_passport_preprocessing() -> dict:
    out_dir = PROCESSED_ROOT / "road_safety_passport"
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Load PMGSY Tamil Nadu layers
    print("  [5a] Loading PMGSY shapefiles & HOTOSM education GeoJSON...", flush=True)
    roads = gpd.read_file(f"zip://{PMGSY_RURAL_DIR / 'Tamilnadu-rural network.zip'}")
    facilities = gpd.read_file(f"zip://{PMGSY_RURAL_DIR / 'Tamilnadu facilities.zip'}")
    habitations = gpd.read_file(f"zip://{PMGSY_RURAL_DIR / 'Tamilnadu habitations.zip'}")
    edu_osm = gpd.read_file(PMGSY_EDU_GEOJSON, bbox=TN_BBOX)

    # Clean roads
    roads = roads[roads.geometry.notna() & ~roads.geometry.is_empty].copy()
    roads = roads.drop_duplicates(subset=["ER_ID"]).reset_index(drop=True)
    roads["RoadCatego"] = roads["RoadCatego"].fillna("UNKNOWN").astype(str).str.strip()
    roads["RoadOwner"] = roads["RoadOwner"].fillna("UNKNOWN").astype(str).str.strip()
    roads["RoadName"] = roads["RoadName"].fillna("UNNAMED_ROAD").astype(str).str.strip()

    # Impute missing DISTRICT_I (19 rows) from BLOCK_ID mode in habitations/roads, else -1
    block_dist = (
        pd.concat([roads[["BLOCK_ID", "DISTRICT_I"]], habitations[["BLOCK_ID", "DISTRICT_I"]]])
        .dropna(subset=["DISTRICT_I"])
        .groupby("BLOCK_ID")["DISTRICT_I"]
        .agg(lambda s: s.mode().iloc[0])
        .to_dict()
    )
    roads["district_imputed_flag"] = roads["DISTRICT_I"].isna().astype(int)
    roads["district_id"] = (
        roads["DISTRICT_I"]
        .fillna(roads["BLOCK_ID"].map(block_dist))
        .fillna(-1)
        .astype(int)
    )

    # Clean habitations (impute 1,305 missing TOT_POPULA via block median -> overall median)
    habitations = habitations[habitations.geometry.notna() & ~habitations.geometry.is_empty].copy()
    habitations["pop_imputed_flag"] = habitations["TOT_POPULA"].isna().astype(int)
    blk_med = habitations.groupby("BLOCK_ID")["TOT_POPULA"].transform("median")
    habitations["TOT_POPULA"] = habitations["TOT_POPULA"].fillna(blk_med).fillna(habitations["TOT_POPULA"].median()).fillna(0.0)
    habitations.to_parquet(out_dir / "tn_habitations_clean.parquet", index=False)

    # Clean facilities
    facilities = facilities[facilities.geometry.notna() & ~facilities.geometry.is_empty].copy()
    facilities.to_parquet(out_dir / "tn_facilities_clean.parquet", index=False)

    # Clean HOTOSM education polygons (drop 100%-null columns like capacity:persons)
    edu_osm = edu_osm[edu_osm.geometry.notna() & ~edu_osm.geometry.is_empty].copy()
    edu_osm = edu_osm.drop(columns=["capacity:persons"], errors="ignore")
    edu_osm.to_parquet(out_dir / "tn_education_polygons_clean.parquet", index=False)

    # 2. Project all layers to metric UTM 44N (EPSG:32644)
    print("  [5b] Projecting layers to EPSG:32644 and computing road geometry/curvature...", flush=True)
    roads_m = roads.to_crs(TN_METRIC_CRS)
    hab_m = habitations.to_crs(TN_METRIC_CRS)
    fac_m = facilities.to_crs(TN_METRIC_CRS)
    edu_m = edu_osm.to_crs(TN_METRIC_CRS)

    # 3. Extract geometry & curvature metrics + Speed-Geometry Intelligence
    roads_m["length_m"] = roads_m.geometry.length.round(2)
    roads_m = roads_m[roads_m["length_m"] > 0.5].copy().reset_index(drop=True)

    metrics = [_compute_geometry_metrics(g) for g in roads_m.geometry]
    m_df = pd.DataFrame(
        metrics,
        columns=[
            "straight_dist_m",
            "sinuosity",
            "n_vertices",
            "max_deflection_deg",
            "mean_deflection_deg",
            "sharp_curve_count",
            "hairpin_count",
            "min_curve_radius_m",
        ],
    )
    for col in m_df.columns:
        roads_m[col] = m_df[col].values
    roads_m["vertex_density_per_km"] = (
        roads_m["n_vertices"] / np.maximum(roads_m["length_m"] / 1000.0, 0.01)
    ).round(2)

    roads_m["design_speed_kmph"] = roads_m["RoadCatego"].map(CATEGORY_DESIGN_SPEED_KMPH).fillna(40.0)
    raw_advisory = np.sqrt(127.0 * roads_m["min_curve_radius_m"] * SUPERELEVATION_PLUS_FRICTION)
    roads_m["advisory_speed_kmph"] = np.clip(np.round(raw_advisory / 5.0) * 5.0, 15.0, roads_m["design_speed_kmph"])
    roads_m["speed_geometry_gap_kmph"] = np.maximum(0.0, roads_m["design_speed_kmph"] - roads_m["advisory_speed_kmph"])
    roads_m["speed_incompatibility_ratio"] = (
        roads_m["speed_geometry_gap_kmph"] / roads_m["design_speed_kmph"]
    ).round(4)

    # 4. Spatial Join with HeiGIT classified-roads (surface enrichment)
    print("  [5c] Streaming HeiGIT parquet (TN bbox) & matching road surfaces...", flush=True)
    heigit_tn = _load_heigit_tn()
    heigit_m = heigit_tn.to_crs(TN_METRIC_CRS)
    surf_join = gpd.sjoin_nearest(
        roads_m[["ER_ID", "geometry"]],
        heigit_m[["osm_id", "highway", "surface", "combined_surface_DL_priority", "n_of_predictions_used", "geometry"]],
        how="left",
        max_distance=30.0,
        distance_col="surface_match_dist_m",
    )
    surf_join = surf_join.sort_values("surface_match_dist_m").drop_duplicates(subset=["ER_ID"]).set_index("ER_ID")
    roads_m["osm_highway"] = roads_m["ER_ID"].map(surf_join["highway"]).fillna("unmatched")
    roads_m["surface_clean"] = roads_m["ER_ID"].map(surf_join["combined_surface_DL_priority"]).fillna("unknown")
    roads_m["surface_match_dist_m"] = roads_m["ER_ID"].map(surf_join["surface_match_dist_m"]).round(2)
    roads_m["surface_dl_preds"] = roads_m["ER_ID"].map(surf_join["n_of_predictions_used"]).fillna(0).astype(int)

    # 5. Spatial Buffer Exposure via STRtree dwithin (no polygon buffer overhead)
    print("  [5d] Computing VRU habitation, facility & school-zone exposure...", flush=True)
    hab_nearest = gpd.sjoin_nearest(
        roads_m[["ER_ID", "geometry"]],
        hab_m[["HAB_ID", "TOT_POPULA", "geometry"]],
        how="left",
        max_distance=10000.0,
        distance_col="nearest_habitation_m",
    )
    hab_nearest = hab_nearest.sort_values("nearest_habitation_m").drop_duplicates(subset=["ER_ID"]).set_index("ER_ID")
    roads_m["nearest_habitation_m"] = roads_m["ER_ID"].map(hab_nearest["nearest_habitation_m"]).fillna(10000.0).round(1)

    roads_geom = roads_m[["ER_ID", "geometry"]]
    hab_in_buf = gpd.sjoin(hab_m[["TOT_POPULA", "geometry"]], roads_geom, how="inner", predicate="dwithin", distance=250.0)
    hab_agg = hab_in_buf.groupby("ER_ID").agg(habitations_250m=("TOT_POPULA", "count"), pop_within_250m=("TOT_POPULA", "sum"))
    roads_m["habitations_250m"] = roads_m["ER_ID"].map(hab_agg["habitations_250m"]).fillna(0).astype(int)
    roads_m["pop_within_250m"] = roads_m["ER_ID"].map(hab_agg["pop_within_250m"]).fillna(0.0).round(0)

    # 6. Spatial Buffer Exposure: PMGSY Facilities (250m) & HOTOSM Education (150m)
    fac_in_buf = gpd.sjoin(fac_m[["FAC_CATEGO", "geometry"]], roads_geom, how="inner", predicate="dwithin", distance=250.0)
    fac_piv = fac_in_buf.groupby(["ER_ID", "FAC_CATEGO"]).size().unstack(fill_value=0)
    for cat, colname in [
        ("Education", "edu_pmgsy_250m"),
        ("Medical", "medical_250m"),
        ("Agro", "agro_250m"),
        ("Transport/Admin", "transport_admin_250m"),
    ]:
        s = fac_piv[cat] if cat in fac_piv.columns else pd.Series(dtype=int)
        roads_m[colname] = roads_m["ER_ID"].map(s).fillna(0).astype(int)
    roads_m["total_facilities_250m"] = (
        roads_m["edu_pmgsy_250m"] + roads_m["medical_250m"] + roads_m["agro_250m"] + roads_m["transport_admin_250m"]
    )

    edu_in_buf = gpd.sjoin(edu_m[["osm_id", "geometry"]], roads_geom, how="inner", predicate="dwithin", distance=150.0)
    edu_cnt = edu_in_buf.groupby("ER_ID")["osm_id"].nunique()
    roads_m["osm_edu_150m"] = roads_m["ER_ID"].map(edu_cnt).fillna(0).astype(int)
    roads_m["school_zone_flag"] = ((roads_m["edu_pmgsy_250m"] > 0) | (roads_m["osm_edu_150m"] > 0)).astype(int)
    print("  [5e] Scoring Road Safety Passports & exporting splits...", flush=True)

    # 7. Road Safety Passport Risk Score [0, 100], Tier & Intervention
    geom_score = (
        20.0 * roads_m["speed_incompatibility_ratio"]
        + np.minimum(8.0, roads_m["sharp_curve_count"] * 2.0)
        + np.minimum(4.0, roads_m["hairpin_count"] * 2.0)
        + np.minimum(3.0, np.maximum(0.0, roads_m["sinuosity"] - 1.0) * 3.0)
    )
    surface_pts = np.where(
        roads_m["surface_clean"] == "unpaved",
        np.where(roads_m["RoadCatego"].isin(["NH", "SH", "MDR", "RR(ODR)"]), 20.0, 12.0),
        np.where(roads_m["surface_clean"] == "unknown", 8.0, 0.0),
    ) + np.minimum(5.0, (roads_m["length_m"] / 1000.0) * 1.5)

    vru_score = (
        roads_m["school_zone_flag"] * 10.0
        + np.minimum(10.0, np.log1p(roads_m["pop_within_250m"]) * 1.2)
        + np.minimum(5.0, roads_m["total_facilities_250m"] * 1.25)
    )
    hier_pts = roads_m["RoadCatego"].map(
        {"NH": 15.0, "SH": 13.0, "MDR": 11.0, "RR(ODR)": 8.0, "RR(VR)": 5.0, "RR(TRACK)": 3.0}
    ).fillna(5.0)

    roads_m["passport_risk_score"] = np.clip(geom_score + surface_pts + vru_score + hier_pts, 0.0, 100.0).round(2)
    roads_m["risk_tier"] = pd.cut(
        roads_m["passport_risk_score"],
        bins=[-0.1, 25.0, 45.0, 65.0, 100.1],
        labels=["low", "medium", "high", "critical"],
    ).astype(str)
    roads_m["is_high_or_critical"] = roads_m["risk_tier"].isin(["high", "critical"]).astype(int)
    roads_m["recommended_intervention"] = roads_m.apply(_recommend_intervention, axis=1)

    # 8. District-Grouped Stratified Train / Val / Test Split (Zero District Leakage)
    roads_m["split"] = _assign_district_grouped_splits(roads_m)

    # Convert back to WGS84 for GeoParquet + add centroid lat/lon for Leaflet/PostGIS
    roads_wgs = roads_m.to_crs(WGS84_CRS)
    centroids = roads_m.geometry.centroid.to_crs(WGS84_CRS)
    roads_wgs["centroid_lon"] = centroids.x.round(6)
    roads_wgs["centroid_lat"] = centroids.y.round(6)

    # Export full GeoParquet
    roads_wgs.to_parquet(out_dir / "tn_road_safety_passport_full.parquet", index=False)

    # Export ML-ready tabular splits (Parquet + CSV without geometry column)
    tabular = pd.DataFrame(roads_wgs.drop(columns=["geometry"]))
    for sp in ("train", "val", "test"):
        sub = tabular[tabular["split"] == sp].copy()
        sub.to_parquet(out_dir / f"tn_road_safety_passport_{sp}.parquet", index=False)
        sub.to_csv(out_dir / f"tn_road_safety_passport_{sp}.csv", index=False)

    split_dists = {sp: set(tabular.loc[tabular["split"] == sp, "district_id"].unique()) for sp in ("train", "val", "test")}
    summary = {
        "total_segments": int(len(tabular)),
        "heigit_tn_segments_matched_pool": int(len(heigit_tn)),
        "surface_distribution": tabular["surface_clean"].value_counts().to_dict(),
        "risk_tier_distribution": tabular["risk_tier"].value_counts().to_dict(),
        "intervention_distribution": tabular["recommended_intervention"].value_counts().to_dict(),
        "school_zone_segments": int(tabular["school_zone_flag"].sum()),
        "speed_incompatible_segments": int((tabular["speed_geometry_gap_kmph"] > 0).sum()),
        "unique_districts": int(tabular["district_id"].nunique()),
        "district_overlap_train_val": len(split_dists["train"] & split_dists["val"]),
        "district_overlap_train_test": len(split_dists["train"] & split_dists["test"]),
        "district_overlap_val_test": len(split_dists["val"] & split_dists["test"]),
        "splits": {
            sp: {
                "segments": int((tabular["split"] == sp).sum()),
                "pct_segments": round((tabular["split"] == sp).mean() * 100.0, 2),
                "districts": int(len(split_dists[sp])),
                "high_or_critical_pct": round(tabular.loc[tabular["split"] == sp, "is_high_or_critical"].mean() * 100.0, 2),
                "mean_risk_score": round(tabular.loc[tabular["split"] == sp, "passport_risk_score"].mean(), 2),
            }
            for sp in ("train", "val", "test")
        },
    }
    (out_dir / "passport_split_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary
