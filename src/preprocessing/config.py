"""Central configuration for SafeWay Twin preprocessing, feature engineering, and splitting."""

from pathlib import Path

RAW_DATASET_ROOT = Path(r"C:\Users\Sriram.S\Downloads\DataSet")
PROJECT_ROOT = Path(r"c:\Users\Sriram.S\SafeWay Twin")
PROCESSED_ROOT = PROJECT_ROOT / "data" / "processed"
REPORTS_ROOT = PROJECT_ROOT / "reports"

# Raw source paths
BHARATPOTHOLE_DIR = RAW_DATASET_ROOT / "BharatPotHole-zip file" / "BharatPotHole" / "BharatPotHole"
INDIASCENE365_DIR = RAW_DATASET_ROOT / "IndiaScene365-zip file" / "IndiaScene365" / "Indiascene365"
MORTH_DIR = RAW_DATASET_ROOT / "Morth Dataset"
PMGSY_DIR = RAW_DATASET_ROOT / "PMGSY-zip file" / "PMGSY"
PMGSY_RURAL_DIR = PMGSY_DIR / "Rural roads"
PMGSY_EDU_GEOJSON = PMGSY_DIR / "Education Facilities" / "hotosm_ind_education_facilities_polygons_geojson.geojson"
HEIGIT_PARQUET = PMGSY_DIR / "Road Surfaces (HeiGIT)" / "classified-roads.parquet"
GCC_GPKG = RAW_DATASET_ROOT / "gcc-states-261209-free.gpkg" / "gcc-states.gpkg"
GT_DETECTION_DIR = RAW_DATASET_ROOT / "gt_detection"

# Geospatial CRSs
WGS84_CRS = "EPSG:4326"
TN_METRIC_CRS = "EPSG:32644"  # UTM Zone 44N covering Tamil Nadu (76.2E - 80.3E)

# Tamil Nadu bounding box (with small buffer for edge spatial joins)
TN_BBOX = (76.15, 8.00, 80.45, 13.70)  # (min_lon, min_lat, max_lon, max_lat)

# Reproducible split config
RANDOM_SEED = 42
SPLIT_RATIOS = (0.70, 0.15, 0.15)  # train, val, test

# IRC:73 / rural road engineering speed & geometry constants
CATEGORY_DESIGN_SPEED_KMPH = {
    "NH": 100.0,
    "SH": 80.0,
    "MDR": 65.0,
    "RR(ODR)": 50.0,
    "RR(VR)": 40.0,
    "RR(TRACK)": 25.0,
    "OT": 40.0,
    "BR": 40.0,
    "UNKNOWN": 40.0,
}

# V = sqrt(127 * R * (e + f)) with e=0.07, f=0.15 -> e+f = 0.22
SUPERELEVATION_PLUS_FRICTION = 0.22
SHARP_CURVE_ANGLE_DEG = 30.0
HAIRPIN_ANGLE_DEG = 75.0
