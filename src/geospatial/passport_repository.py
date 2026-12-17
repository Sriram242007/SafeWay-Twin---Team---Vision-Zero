"""Read-only, indexed repository for the processed Road Safety Passport dataset."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_PASSPORT_PARQUET = (
    PROJECT_ROOT / "data" / "processed" / "road_safety_passport" / "tn_road_safety_passport_full.parquet"
)

# Exact 46 columns verified in tn_road_safety_passport_full.parquet
PASSPORT_COLUMNS: tuple[str, ...] = (
    "ER_ID",
    "STATE_ID",
    "BLOCK_ID",
    "DISTRICT_I",
    "DRRP_ROAD_",
    "RoadCatego",
    "RoadName",
    "RoadOwner",
    "geometry",
    "district_imputed_flag",
    "district_id",
    "length_m",
    "straight_dist_m",
    "sinuosity",
    "n_vertices",
    "max_deflection_deg",
    "mean_deflection_deg",
    "sharp_curve_count",
    "hairpin_count",
    "min_curve_radius_m",
    "vertex_density_per_km",
    "design_speed_kmph",
    "advisory_speed_kmph",
    "speed_geometry_gap_kmph",
    "speed_incompatibility_ratio",
    "osm_highway",
    "surface_clean",
    "surface_match_dist_m",
    "surface_dl_preds",
    "nearest_habitation_m",
    "habitations_250m",
    "pop_within_250m",
    "edu_pmgsy_250m",
    "medical_250m",
    "agro_250m",
    "transport_admin_250m",
    "total_facilities_250m",
    "osm_edu_150m",
    "school_zone_flag",
    "passport_risk_score",
    "risk_tier",
    "is_high_or_critical",
    "recommended_intervention",
    "split",
    "centroid_lon",
    "centroid_lat",
)

TABULAR_COLUMNS: tuple[str, ...] = tuple(c for c in PASSPORT_COLUMNS if c != "geometry")

VALID_RISK_TIER_FILTERS = frozenset({"low", "medium", "high", "critical", "unknown"})
VALID_SPLITS = frozenset({"train", "val", "test"})


class RoadNotFoundError(LookupError):
    """Raised when no road record matches the provided road identifier."""


class InvalidRoadIdentifierError(ValueError):
    """Raised when a road identifier has an invalid format or empty value."""


class PassportDatasetSchemaError(ValueError):
    """Raised when the processed Parquet dataset violates expected schema constraints."""


@dataclass(frozen=True)
class PassportFilterPage:
    """Paginated result returned by ``RoadPassportRepository.filter_records``."""

    total: int
    limit: int
    offset: int
    records: list[dict[str, Any]]


def _normalize_scalar(value: Any) -> Any:
    """Convert numpy/pandas scalars and NaNs into plain Python values."""
    if value is None:
        return None
    if isinstance(value, (bytes, bytearray)):
        return bytes(value)
    if isinstance(value, float) and np.isnan(value):
        return None
    if pd.isna(value):
        return None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return float(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def _normalize_risk_tier_value(value: Any) -> str:
    """Normalize raw risk_tier values without classifying unknowns as safe."""
    if value is None or (isinstance(value, float) and np.isnan(value)) or pd.isna(value):
        return "unknown"
    text = str(value).strip().lower()
    if text in {"low", "medium", "high", "critical"}:
        return text
    return "unknown"


class RoadPassportRepository:
    """Read-only, O(1)-indexed repository over ``tn_road_safety_passport_full.parquet``.

    Loads the processed Parquet dataset efficiently without altering source files,
    without duplicating records, and while preserving original road identifiers
    (``ER_ID``, ``DRRP_ROAD_``, ``DISTRICT_I``).
    """

    def __init__(
        self,
        parquet_path: Path | str = DEFAULT_PASSPORT_PARQUET,
        *,
        load_geometry: bool = True,
        eager: bool = False,
    ) -> None:
        self._parquet_path = Path(parquet_path)
        self._load_geometry = load_geometry
        self._df: pd.DataFrame | None = None
        self._er_id_to_pos: dict[int, int] = {}
        self._drrp_to_pos: dict[str, tuple[int, ...]] = {}
        self._available_columns: tuple[str, ...] = ()
        if eager:
            self.load()

    @property
    def parquet_path(self) -> Path:
        """Path to the backing processed Parquet dataset."""
        return self._parquet_path

    @property
    def is_loaded(self) -> bool:
        """Whether the dataset has been loaded into memory."""
        return self._df is not None

    @property
    def available_columns(self) -> tuple[str, ...]:
        """Exact column names present in the loaded dataset."""
        if self._df is None:
            self.load()
        return self._available_columns

    def __len__(self) -> int:
        self._ensure_loaded()
        assert self._df is not None
        return len(self._df)

    def load(self) -> None:
        """Load the Parquet dataset into memory and build O(1) lookup indices."""
        if self._df is not None:
            return
        if not self._parquet_path.exists():
            raise FileNotFoundError(
                f"Processed Road Safety Passport dataset not found at '{self._parquet_path}'."
            )

        pf = pq.ParquetFile(self._parquet_path)
        file_columns = list(pf.schema_arrow.names)
        required_min = {"ER_ID", "passport_risk_score", "risk_tier", "recommended_intervention"}
        missing_required = sorted(required_min - set(file_columns))
        if missing_required:
            raise PassportDatasetSchemaError(
                f"Dataset '{self._parquet_path}' is missing required columns: {missing_required}."
            )

        columns_to_read = [
            col for col in file_columns if self._load_geometry or col != "geometry"
        ]
        table = pq.read_table(self._parquet_path, columns=columns_to_read)
        df = table.to_pandas()

        if df["ER_ID"].isna().any():
            raise PassportDatasetSchemaError("Dataset contains null ER_ID values.")

        er_ids = df["ER_ID"].astype(np.int64)
        if not er_ids.is_unique:
            dup_count = int(er_ids.duplicated().sum())
            raise PassportDatasetSchemaError(
                f"Dataset contains {dup_count} duplicate ER_ID records; refusing to load."
            )

        df = df.reset_index(drop=True)
        self._df = df
        self._available_columns = tuple(df.columns)
        self._er_id_to_pos = {int(er_id): pos for pos, er_id in enumerate(er_ids.tolist())}

        drrp_map: dict[str, list[int]] = {}
        if "DRRP_ROAD_" in df.columns:
            for pos, raw_val in enumerate(df["DRRP_ROAD_"].tolist()):
                if raw_val is None or pd.isna(raw_val):
                    continue
                key = str(raw_val).strip()
                if not key:
                    continue
                drrp_map.setdefault(key, []).append(pos)
        self._drrp_to_pos = {k: tuple(v) for k, v in drrp_map.items()}

    def _ensure_loaded(self) -> None:
        if self._df is None:
            self.load()

    def _row_to_dict(self, pos: int, *, include_geometry: bool = True) -> dict[str, Any]:
        self._ensure_loaded()
        assert self._df is not None
        row = self._df.iloc[pos]
        record: dict[str, Any] = {}
        for col in self._available_columns:
            if col == "geometry" and not include_geometry:
                continue
            record[col] = _normalize_scalar(row[col])
        return record

    def get_by_er_id(self, er_id: int, *, include_geometry: bool = True) -> dict[str, Any]:
        """Retrieve a single road segment record by its original unique ``ER_ID``."""
        if isinstance(er_id, bool) or not isinstance(er_id, (int, np.integer)):
            raise InvalidRoadIdentifierError(
                f"ER_ID must be an integer, got {type(er_id).__name__}: {er_id!r}."
            )
        normalized_id = int(er_id)
        if normalized_id <= 0:
            raise InvalidRoadIdentifierError(
                f"ER_ID must be a positive integer, got {normalized_id}."
            )

        self._ensure_loaded()
        pos = self._er_id_to_pos.get(normalized_id)
        if pos is None:
            raise RoadNotFoundError(f"Road segment with ER_ID={normalized_id} was not found.")
        return self._row_to_dict(pos, include_geometry=include_geometry)

    def get_by_drrp_road_id(
        self,
        drrp_road_id: str,
        *,
        case_sensitive: bool = True,
        include_geometry: bool = True,
    ) -> list[dict[str, Any]]:
        """Retrieve road segment(s) matching the original ``DRRP_ROAD_`` identifier.

        Note that ``DRRP_ROAD_`` is not unique across Tamil Nadu, so multiple
        distinct ``ER_ID`` segments may be returned without duplicating records.
        """
        if not isinstance(drrp_road_id, str) or not drrp_road_id.strip():
            raise InvalidRoadIdentifierError("DRRP_ROAD_ identifier must be a non-empty string.")
        query = drrp_road_id.strip()

        self._ensure_loaded()
        if case_sensitive:
            positions = self._drrp_to_pos.get(query)
        else:
            q_lower = query.lower()
            matched: list[int] = []
            for key, pos_tuple in self._drrp_to_pos.items():
                if key.lower() == q_lower:
                    matched.extend(pos_tuple)
            positions = tuple(matched) if matched else None

        if not positions:
            raise RoadNotFoundError(f"No road segment found with DRRP_ROAD_='{query}'.")
        return [self._row_to_dict(pos, include_geometry=include_geometry) for pos in positions]

    def lookup(
        self,
        road_identifier: int | str,
        *,
        include_geometry: bool = True,
    ) -> list[dict[str, Any]]:
        """Lookup road record(s) using either an ``ER_ID`` or ``DRRP_ROAD_`` identifier."""
        if isinstance(road_identifier, bool):
            raise InvalidRoadIdentifierError("Boolean value is not a valid road identifier.")
        if isinstance(road_identifier, (int, np.integer)):
            return [self.get_by_er_id(int(road_identifier), include_geometry=include_geometry)]
        if isinstance(road_identifier, str):
            stripped = road_identifier.strip()
            if not stripped:
                raise InvalidRoadIdentifierError("Road identifier cannot be empty.")
            if stripped.lstrip("-").isdigit():
                numeric_id = int(stripped)
                if numeric_id <= 0:
                    raise InvalidRoadIdentifierError(
                        f"Numeric ER_ID must be positive, got {numeric_id}."
                    )
                self._ensure_loaded()
                if numeric_id in self._er_id_to_pos:
                    return [self.get_by_er_id(numeric_id, include_geometry=include_geometry)]
                if stripped in self._drrp_to_pos:
                    return self.get_by_drrp_road_id(stripped, include_geometry=include_geometry)
                raise RoadNotFoundError(f"Road segment '{stripped}' was not found.")
            return self.get_by_drrp_road_id(stripped, include_geometry=include_geometry)

        raise InvalidRoadIdentifierError(
            f"Unsupported road identifier type: {type(road_identifier).__name__}."
        )

    def filter_records(
        self,
        *,
        district_id: int | None = None,
        original_district_id: int | float | None = None,
        risk_tier: str | Iterable[str] | None = None,
        school_zone_only: bool = False,
        split: str | None = None,
        limit: int = 100,
        offset: int = 0,
        include_geometry: bool = True,
    ) -> PassportFilterPage:
        """Filter road records by district, risk tier, school-zone flag, and split."""
        if limit < 1:
            raise ValueError("limit must be >= 1.")
        if offset < 0:
            raise ValueError("offset must be >= 0.")

        self._ensure_loaded()
        assert self._df is not None
        df = self._df

        mask = np.ones(len(df), dtype=bool)

        if district_id is not None:
            if isinstance(district_id, bool) or not isinstance(district_id, (int, np.integer)):
                raise ValueError(f"district_id must be an integer, got {district_id!r}.")
            if "district_id" not in df.columns:
                raise PassportDatasetSchemaError("Column 'district_id' is not present in dataset.")
            mask &= (df["district_id"] == int(district_id)).to_numpy()

        if original_district_id is not None:
            if isinstance(original_district_id, bool) or not isinstance(
                original_district_id, (int, float, np.integer, np.floating)
            ):
                raise ValueError(
                    f"original_district_id must be numeric, got {original_district_id!r}."
                )
            if "DISTRICT_I" not in df.columns:
                raise PassportDatasetSchemaError("Column 'DISTRICT_I' is not present in dataset.")
            mask &= (df["DISTRICT_I"] == float(original_district_id)).fillna(False).to_numpy()

        if risk_tier is not None:
            if isinstance(risk_tier, str):
                requested_tiers = {risk_tier.strip().lower()}
            else:
                requested_tiers = {str(t).strip().lower() for t in risk_tier}
            if not requested_tiers or not requested_tiers.issubset(VALID_RISK_TIER_FILTERS):
                invalid = sorted(requested_tiers - VALID_RISK_TIER_FILTERS)
                raise ValueError(
                    f"Invalid risk_tier filter(s): {invalid}. "
                    f"Allowed values: {sorted(VALID_RISK_TIER_FILTERS)}."
                )
            normalized_tiers = df["risk_tier"].map(_normalize_risk_tier_value)
            mask &= normalized_tiers.isin(requested_tiers).to_numpy()

        if school_zone_only:
            if "school_zone_flag" not in df.columns:
                raise PassportDatasetSchemaError(
                    "Column 'school_zone_flag' is not present in dataset."
                )
            mask &= (df["school_zone_flag"] == 1).fillna(False).to_numpy()

        if split is not None:
            split_norm = split.strip().lower()
            if split_norm not in VALID_SPLITS:
                raise ValueError(f"Invalid split '{split}'. Allowed: {sorted(VALID_SPLITS)}.")
            if "split" not in df.columns:
                raise PassportDatasetSchemaError("Column 'split' is not present in dataset.")
            mask &= (df["split"].astype(str).str.strip().str.lower() == split_norm).to_numpy()

        matched_positions = np.flatnonzero(mask)
        total = int(len(matched_positions))
        page_positions = matched_positions[offset : offset + limit]
        records = [
            self._row_to_dict(int(pos), include_geometry=include_geometry)
            for pos in page_positions
        ]
        return PassportFilterPage(total=total, limit=limit, offset=offset, records=records)

    def get_summary_metadata(self) -> dict[str, Any]:
        """Return non-mutating dataset counts and distributions from the loaded table."""
        self._ensure_loaded()
        assert self._df is not None
        df = self._df
        tier_counts = df["risk_tier"].map(_normalize_risk_tier_value).value_counts().to_dict()
        return {
            "parquet_path": str(self._parquet_path),
            "total_segments": int(len(df)),
            "unique_er_ids": int(df["ER_ID"].nunique()),
            "unique_districts": int(df["district_id"].nunique()) if "district_id" in df.columns else 0,
            "risk_tier_distribution": {str(k): int(v) for k, v in tier_counts.items()},
            "has_geometry_column": "geometry" in df.columns,
            "columns": list(self._available_columns),
        }
