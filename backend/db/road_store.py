"""Reusable road data repository abstraction supporting GeoParquet and PostGIS."""

from __future__ import annotations

import json
import math
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import shapely
from shapely.ops import transform as shapely_transform

try:
    from pyproj import Transformer as _PyprojTransformer

    _WGS84_TO_UTM44N_FN = _PyprojTransformer.from_crs(
        "EPSG:4326", "EPSG:32644", always_xy=True
    ).transform
except ImportError:
    def _WGS84_TO_UTM44N_FN(lon: float, lat: float) -> tuple[float, float]:
        """Pure-math WGS84 -> UTM Zone 44N (EPSG:32644) fallback when pyproj is unavailable."""
        a = 6378137.0
        f = 1.0 / 298.257223563
        e2 = 2.0 * f - f * f
        ep2 = e2 / (1.0 - e2)
        k0 = 0.9996
        lon0 = math.radians(81.0)
        lat_r = math.radians(lat)
        lon_r = math.radians(lon)
        sin_l, cos_l, tan_l = math.sin(lat_r), math.cos(lat_r), math.tan(lat_r)
        n = a / math.sqrt(1.0 - e2 * sin_l * sin_l)
        t = tan_l * tan_l
        c = ep2 * cos_l * cos_l
        a_t = cos_l * (lon_r - lon0)
        m = a * (
            (1.0 - e2 / 4.0 - 3.0 * e2**2 / 64.0 - 5.0 * e2**3 / 256.0) * lat_r
            - (3.0 * e2 / 8.0 + 3.0 * e2**2 / 32.0 + 45.0 * e2**3 / 1024.0) * math.sin(2.0 * lat_r)
            + (15.0 * e2**2 / 256.0 + 45.0 * e2**3 / 1024.0) * math.sin(4.0 * lat_r)
            - (35.0 * e2**3 / 3072.0) * math.sin(6.0 * lat_r)
        )
        easting = 500000.0 + k0 * n * (
            a_t
            + (1.0 - t + c) * a_t**3 / 6.0
            + (5.0 - 18.0 * t + t * t + 72.0 * c - 58.0 * ep2) * a_t**5 / 120.0
        )
        northing = k0 * (
            m
            + n
            * tan_l
            * (
                a_t**2 / 2.0
                + (5.0 - t + 9.0 * c + 4.0 * c * c) * a_t**4 / 24.0
                + (61.0 - 58.0 * t + t * t + 600.0 * c - 330.0 * ep2) * a_t**6 / 720.0
            )
        )
        return easting, northing

from src.geospatial.geometry import RoadGeometry, build_road_geometry
from src.geospatial.passport_repository import (
    RoadNotFoundError,
    RoadPassportRepository,
    _normalize_risk_tier_value,
    _normalize_scalar,
)


@dataclass(frozen=True)
class RoadQueryResult:
    """Paginated query output returned by ``RoadDataStore.query_roads``."""

    total: int
    limit: int
    offset: int
    records: list[dict[str, Any]]


class RoadDataStore(ABC):
    """Abstract storage interface allowing seamless swap between Parquet and PostGIS."""

    @property
    @abstractmethod
    def backend_name(self) -> str:
        """Identifier of the active data backend."""

    @abstractmethod
    def total_segments(self) -> int:
        """Total indexed road segments."""

    @abstractmethod
    def get_summary(self) -> dict[str, Any]:
        """Return network-wide summary statistics and filter metadata."""

    @abstractmethod
    def get_by_er_id(self, er_id: int) -> dict[str, Any]:
        """Retrieve a single raw road segment dictionary by ``ER_ID``."""

    @abstractmethod
    def lookup(self, identifier: int | str) -> list[dict[str, Any]]:
        """Lookup road segment(s) by ``ER_ID`` or ``DRRP_ROAD_``."""

    @abstractmethod
    def query_roads(
        self,
        *,
        bbox: tuple[float, float, float, float] | None = None,
        district_id: int | None = None,
        road_category: str | None = None,
        risk_tier: str | None = None,
        school_zone_only: bool = False,
        exclude_routine_monitoring: bool = False,
        limit: int = 100,
        offset: int = 0,
        include_geometry: bool = True,
    ) -> RoadQueryResult:
        """Filter and sort road segments by ``passport_risk_score`` descending."""

    @abstractmethod
    def find_nearest_segment(
        self,
        *,
        lat: float,
        lon: float,
        max_distance_m: float = 150.0,
        max_distance_deg: float | None = None,
    ) -> dict[str, Any]:
        """Find nearest road segment to WGS84 (lat, lon) within metric radius (EPSG:32644)."""

    def speed_gap_overview(self, *, limit: int = 10) -> dict[str, Any] | None:
        """Spread of category design speed over curve advisory speed; ``None`` when a backend lacks it."""
        return None


class ParquetRoadDataStore(RoadDataStore):
    """Reusable in-memory-once repository over processed GeoParquet with fast spatial/score indices."""

    def __init__(
        self,
        parquet_path: Path,
        summary_json_path: Path | None = None,
    ) -> None:
        self._repo = RoadPassportRepository(parquet_path=parquet_path, load_geometry=True, eager=True)
        self._summary_json_path = summary_json_path
        df = self._repo._df
        assert df is not None

        # Precompute descending passport_risk_score sort order once
        scores = df["passport_risk_score"].fillna(-1.0).to_numpy(dtype=np.float64)
        er_ids = df["ER_ID"].to_numpy(dtype=np.int64)
        # Lexsort sorts ascending on last key -> negate scores for descending score, ascending ER_ID
        self._score_desc_order: np.ndarray = np.lexsort((er_ids, -scores))
        self._pos_by_er_id: dict[int, int] = dict(self._repo._er_id_to_pos)

        # Precompute segment bounding boxes (4 floats per row) + spatial STRtree once
        wkb_series = df["geometry"].to_numpy()
        geoms = shapely.from_wkb(wkb_series)
        self._geoms = geoms
        self._bounds = shapely.bounds(geoms)  # shape (N, 4): [minx, miny, maxx, maxy]
        self._strtree = shapely.STRtree(geoms)

        # Precompute filter arrays
        self._district_arr = df["district_id"].to_numpy(dtype=np.int64)
        self._category_arr = df["RoadCatego"].fillna("UNKNOWN").astype(str).str.strip().to_numpy()
        self._tier_arr = df["risk_tier"].map(_normalize_risk_tier_value).to_numpy()
        self._school_arr = (df["school_zone_flag"] == 1).fillna(False).to_numpy()
        self._intervention_arr = (
            df["recommended_intervention"].fillna("unknown").astype(str).str.strip().to_numpy()
        )
        self._summary_cache = self._compute_summary(df)

    @property
    def backend_name(self) -> str:
        return "parquet_sqlite"

    @property
    def repository(self) -> RoadPassportRepository:
        """Expose underlying reusable ``RoadPassportRepository``."""
        return self._repo

    def total_segments(self) -> int:
        return len(self._repo)

    def _compute_summary(self, df: pd.DataFrame) -> dict[str, Any]:
        file_summary: dict[str, Any] = {}
        if self._summary_json_path is not None and self._summary_json_path.exists():
            try:
                file_summary = json.loads(self._summary_json_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                file_summary = {}

        districts = sorted(int(d) for d in df["district_id"].dropna().unique().tolist())
        categories = sorted(str(c) for c in df["RoadCatego"].dropna().astype(str).str.strip().unique().tolist())

        tier_dist = file_summary.get("risk_tier_distribution") or {
            str(k): int(v) for k, v in df["risk_tier"].map(_normalize_risk_tier_value).value_counts().items()
        }
        surf_dist = file_summary.get("surface_distribution") or {
            str(k): int(v) for k, v in df["surface_clean"].fillna("unknown").value_counts().items()
        }
        iv_dist = file_summary.get("intervention_distribution") or {
            str(k): int(v) for k, v in df["recommended_intervention"].fillna("unknown").value_counts().items()
        }

        return {
            "total_segments": int(file_summary.get("total_segments", len(df))),
            "risk_tier_distribution": {str(k): int(v) for k, v in tier_dist.items()},
            "surface_distribution": {str(k): int(v) for k, v in surf_dist.items()},
            "intervention_distribution": {str(k): int(v) for k, v in iv_dist.items()},
            "school_zone_segments": int(
                file_summary.get("school_zone_segments", int((df["school_zone_flag"] == 1).sum()))
            ),
            "speed_incompatible_segments": int(
                file_summary.get(
                    "speed_incompatible_segments",
                    int((df["speed_geometry_gap_kmph"] > 0).sum()),
                )
            ),
            "unique_districts": int(file_summary.get("unique_districts", len(districts))),
            "districts": districts,
            "road_categories": categories,
        }

    def get_summary(self) -> dict[str, Any]:
        return dict(self._summary_cache)

    def get_by_er_id(self, er_id: int) -> dict[str, Any]:
        return self._repo.get_by_er_id(er_id, include_geometry=True)

    def lookup(self, identifier: int | str) -> list[dict[str, Any]]:
        return self._repo.lookup(identifier, include_geometry=True)

    def get_shapely_geometry(self, er_id: int) -> shapely.Geometry:
        """Return pre-parsed Shapely geometry for ``er_id`` without re-reading Parquet."""
        pos = self._pos_by_er_id.get(int(er_id))
        if pos is None:
            raise RoadNotFoundError(f"Road segment with ER_ID={er_id} was not found.")
        return self._geoms[pos]

    def speed_gap_overview(self, *, limit: int = 10) -> dict[str, Any] | None:
        df = self._repo._df
        assert df is not None
        gaps = df["speed_geometry_gap_kmph"].fillna(0.0)
        edges = [(0.0, 10.0), (10.0, 20.0), (20.0, 30.0), (30.0, math.inf)]
        bands = [
            {
                "label": f"Over {low:.0f} km/h" if math.isinf(high) else f"Up to {high:.0f} km/h"
                if low == 0.0 else f"{low:.0f} to {high:.0f} km/h",
                "segments": int(((gaps > low) & (gaps <= high)).sum()),
            }
            for low, high in edges
        ]
        # Equal gaps are common, so the riskier passport goes first.
        worst = df.assign(_gap=gaps).sort_values(["_gap", "passport_risk_score"], ascending=False).head(limit)
        return {
            "segments_with_gap": int((gaps > 0).sum()),
            "total_segments": len(df),
            "bands": bands,
            "largest": [
                {
                    "er_id": int(r["ER_ID"]),
                    "road_name": _normalize_scalar(r["RoadName"]),
                    "district_id": _normalize_scalar(r["district_id"]),
                    "risk_tier": _normalize_risk_tier_value(r["risk_tier"]),
                    "design_speed_kmph": float(r["design_speed_kmph"]),
                    "advisory_speed_kmph": float(r["advisory_speed_kmph"]),
                    "gap_kmph": float(r["_gap"]),
                }
                for _, r in worst.iterrows()
                if r["_gap"] > 0
            ],
        }

    def build_road_geometry(self, record: dict[str, Any]) -> RoadGeometry:
        return build_road_geometry(
            record.get("geometry"),
            centroid_lon=record.get("centroid_lon"),
            centroid_lat=record.get("centroid_lat"),
        )

    def query_roads(
        self,
        *,
        bbox: tuple[float, float, float, float] | None = None,
        district_id: int | None = None,
        road_category: str | None = None,
        risk_tier: str | None = None,
        school_zone_only: bool = False,
        exclude_routine_monitoring: bool = False,
        limit: int = 100,
        offset: int = 0,
        include_geometry: bool = True,
    ) -> RoadQueryResult:
        df = self._repo._df
        assert df is not None

        mask = np.ones(len(df), dtype=bool)
        if bbox is not None:
            min_lon, min_lat, max_lon, max_lat = bbox
            mask &= (
                (self._bounds[:, 2] >= min_lon)
                & (self._bounds[:, 0] <= max_lon)
                & (self._bounds[:, 3] >= min_lat)
                & (self._bounds[:, 1] <= max_lat)
            )
        if district_id is not None:
            mask &= self._district_arr == int(district_id)
        if road_category is not None:
            cat_norm = road_category.strip().upper()
            mask &= np.char.upper(self._category_arr.astype(str)) == cat_norm
        if risk_tier is not None:
            tier_norm = risk_tier.strip().lower()
            if tier_norm not in {"low", "medium", "high", "critical", "unknown"}:
                raise ValueError(
                    f"Invalid risk_tier='{risk_tier}'. Expected low|medium|high|critical|unknown."
                )
            mask &= self._tier_arr == tier_norm
        if school_zone_only:
            mask &= self._school_arr
        if exclude_routine_monitoring:
            mask &= self._intervention_arr != "routine_monitoring"

        ordered_mask = mask[self._score_desc_order]
        matched_positions = self._score_desc_order[ordered_mask]
        total = int(len(matched_positions))
        page_positions = matched_positions[offset : offset + limit]

        records = [
            self._repo._row_to_dict(int(pos), include_geometry=include_geometry)
            for pos in page_positions
        ]
        return RoadQueryResult(total=total, limit=limit, offset=offset, records=records)

    def find_nearest_segment(
        self,
        *,
        lat: float,
        lon: float,
        max_distance_m: float = 150.0,
        max_distance_deg: float | None = None,
    ) -> dict[str, Any]:
        pt = shapely.Point(float(lon), float(lat))
        idx = int(self._strtree.nearest(pt))
        geom = self._geoms[idx]

        if max_distance_deg is not None:
            dist_deg = float(pt.distance(geom))
            if math.isnan(dist_deg) or dist_deg > max_distance_deg:
                raise RoadNotFoundError(
                    f"No road segment found near ({lat:.5f}, {lon:.5f}) within search radius."
                )
            return self._repo._row_to_dict(idx, include_geometry=True)

        # Evaluate exact metric distance in EPSG:32644 (UTM 44N)
        pt_utm = shapely_transform(_WGS84_TO_UTM44N_FN, pt)
        geom_utm = shapely_transform(_WGS84_TO_UTM44N_FN, geom)
        dist_m = float(pt_utm.distance(geom_utm))
        if math.isnan(dist_m) or dist_m > max_distance_m:
            raise RoadNotFoundError(
                f"No road segment found within {max_distance_m:.0f} m of ({lat:.5f}, {lon:.5f})."
            )
        return self._repo._row_to_dict(idx, include_geometry=True)


class PostGISRoadDataStore(RoadDataStore):
    """PostgreSQL + PostGIS adapter implementing ``RoadDataStore`` over SQLAlchemy.

    Designed against ``backend/db/postgis_schema.sql`` so production deployments
    can switch ``SAFEWAY_DB_BACKEND=postgres_postgis`` without changing route/service code.
    """

    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise ValueError("SAFEWAY_DATABASE_URL must be set for postgres_postgis backend.")
        from sqlalchemy import create_engine, text

        self._text = text
        self._engine = create_engine(database_url, pool_pre_ping=True, future=True)

    @property
    def backend_name(self) -> str:
        return "postgres_postgis"

    def total_segments(self) -> int:
        with self._engine.connect() as conn:
            val = conn.execute(self._text("SELECT COUNT(*) FROM road_safety_passports")).scalar_one()
        return int(val)

    def get_summary(self) -> dict[str, Any]:
        with self._engine.connect() as conn:
            total = int(conn.execute(self._text("SELECT COUNT(*) FROM road_safety_passports")).scalar_one())
            tiers = dict(
                conn.execute(
                    self._text("SELECT COALESCE(risk_tier, 'unknown'), COUNT(*) FROM road_safety_passports GROUP BY 1")
                ).all()
            )
            surfaces = dict(
                conn.execute(
                    self._text("SELECT COALESCE(surface_clean, 'unknown'), COUNT(*) FROM road_safety_passports GROUP BY 1")
                ).all()
            )
            interventions = dict(
                conn.execute(
                    self._text(
                        "SELECT COALESCE(recommended_intervention, 'unknown'), COUNT(*) "
                        "FROM road_safety_passports GROUP BY 1"
                    )
                ).all()
            )
            school_cnt = int(
                conn.execute(
                    self._text("SELECT COUNT(*) FROM road_safety_passports WHERE school_zone_flag = 1")
                ).scalar_one()
            )
            mismatch_cnt = int(
                conn.execute(
                    self._text("SELECT COUNT(*) FROM road_safety_passports WHERE speed_geometry_gap_kmph > 0")
                ).scalar_one()
            )
            districts = [
                int(r[0])
                for r in conn.execute(
                    self._text("SELECT DISTINCT district_id FROM road_safety_passports ORDER BY 1")
                ).all()
            ]
            cats = [
                str(r[0])
                for r in conn.execute(
                    self._text(
                        "SELECT DISTINCT road_catego FROM road_safety_passports WHERE road_catego IS NOT NULL ORDER BY 1"
                    )
                ).all()
            ]
        return {
            "total_segments": total,
            "risk_tier_distribution": {str(k): int(v) for k, v in tiers.items()},
            "surface_distribution": {str(k): int(v) for k, v in surfaces.items()},
            "intervention_distribution": {str(k): int(v) for k, v in interventions.items()},
            "school_zone_segments": school_cnt,
            "speed_incompatible_segments": mismatch_cnt,
            "unique_districts": len(districts),
            "districts": districts,
            "road_categories": cats,
        }

    def get_by_er_id(self, er_id: int) -> dict[str, Any]:
        with self._engine.connect() as conn:
            row = conn.execute(
                self._text(
                    "SELECT *, ST_AsBinary(geometry) AS geom_wkb FROM road_safety_passports WHERE er_id = :er_id"
                ),
                {"er_id": int(er_id)},
            ).mappings().first()
        if row is None:
            raise RoadNotFoundError(f"Road segment with ER_ID={er_id} was not found.")
        return self._row_to_canonical_dict(dict(row), include_geometry=True)

    def lookup(self, identifier: int | str) -> list[dict[str, Any]]:
        if isinstance(identifier, int) or (isinstance(identifier, str) and identifier.strip().isdigit()):
            return [self.get_by_er_id(int(identifier))]
        with self._engine.connect() as conn:
            rows = conn.execute(
                self._text(
                    "SELECT *, ST_AsBinary(geometry) AS geom_wkb FROM road_safety_passports WHERE drrp_road_ = :code"
                ),
                {"code": str(identifier).strip()},
            ).mappings().all()
        if not rows:
            raise RoadNotFoundError(f"No road segment found with DRRP_ROAD_='{identifier}'.")
        return [self._row_to_canonical_dict(dict(r), include_geometry=True) for r in rows]

    def query_roads(
        self,
        *,
        bbox: tuple[float, float, float, float] | None = None,
        district_id: int | None = None,
        road_category: str | None = None,
        risk_tier: str | None = None,
        school_zone_only: bool = False,
        exclude_routine_monitoring: bool = False,
        limit: int = 100,
        offset: int = 0,
        include_geometry: bool = True,
    ) -> RoadQueryResult:
        clauses = ["1=1"]
        params: dict[str, Any] = {"limit": int(limit), "offset": int(offset)}
        if bbox is not None:
            clauses.append(
                "ST_Intersects(geometry, ST_MakeEnvelope(:min_lon, :min_lat, :max_lon, :max_lat, 4326))"
            )
            params.update({"min_lon": bbox[0], "min_lat": bbox[1], "max_lon": bbox[2], "max_lat": bbox[3]})
        if district_id is not None:
            clauses.append("district_id = :district_id")
            params["district_id"] = int(district_id)
        if road_category is not None:
            clauses.append("UPPER(road_catego) = UPPER(:road_catego)")
            params["road_catego"] = road_category.strip()
        if risk_tier is not None:
            clauses.append("LOWER(risk_tier) = LOWER(:risk_tier)")
            params["risk_tier"] = risk_tier.strip()
        if school_zone_only:
            clauses.append("school_zone_flag = 1")
        if exclude_routine_monitoring:
            clauses.append("recommended_intervention <> 'routine_monitoring'")

        where_sql = " AND ".join(clauses)
        geom_col = ", ST_AsBinary(geometry) AS geom_wkb" if include_geometry else ""
        with self._engine.connect() as conn:
            total = int(
                conn.execute(
                    self._text(f"SELECT COUNT(*) FROM road_safety_passports WHERE {where_sql}"),
                    params,
                ).scalar_one()
            )
            rows = conn.execute(
                self._text(
                    f"SELECT *{geom_col} FROM road_safety_passports WHERE {where_sql} "
                    "ORDER BY passport_risk_score DESC NULLS LAST, er_id ASC LIMIT :limit OFFSET :offset"
                ),
                params,
            ).mappings().all()
        return RoadQueryResult(
            total=total,
            limit=limit,
            offset=offset,
            records=[self._row_to_canonical_dict(dict(r), include_geometry=include_geometry) for r in rows],
        )

    def find_nearest_segment(
        self,
        *,
        lat: float,
        lon: float,
        max_distance_m: float = 150.0,
        max_distance_deg: float | None = None,
    ) -> dict[str, Any]:
        if max_distance_deg is not None:
            with self._engine.connect() as conn:
                row = conn.execute(
                    self._text(
                        "SELECT *, ST_AsBinary(geometry) AS geom_wkb "
                        "FROM road_safety_passports "
                        "WHERE ST_DWithin(geometry, ST_SetSRID(ST_MakePoint(:lon, :lat), 4326), :dist) "
                        "ORDER BY geometry <-> ST_SetSRID(ST_MakePoint(:lon, :lat), 4326) LIMIT 1"
                    ),
                    {"lon": float(lon), "lat": float(lat), "dist": float(max_distance_deg)},
                ).mappings().first()
        else:
            with self._engine.connect() as conn:
                row = conn.execute(
                    self._text(
                        "SELECT *, ST_AsBinary(geometry) AS geom_wkb "
                        "FROM road_safety_passports "
                        "WHERE ST_DWithin("
                        "ST_Transform(geometry, 32644), "
                        "ST_Transform(ST_SetSRID(ST_MakePoint(:lon, :lat), 4326), 32644), "
                        ":dist_m"
                        ") "
                        "ORDER BY ST_Transform(geometry, 32644) <-> "
                        "ST_Transform(ST_SetSRID(ST_MakePoint(:lon, :lat), 4326), 32644) LIMIT 1"
                    ),
                    {"lon": float(lon), "lat": float(lat), "dist_m": float(max_distance_m)},
                ).mappings().first()
        if row is None:
            raise RoadNotFoundError(
                f"No road segment found within {max_distance_m:.0f} m of ({lat:.5f}, {lon:.5f})."
            )
        return self._row_to_canonical_dict(dict(row), include_geometry=True)

    @staticmethod
    def _row_to_canonical_dict(row: dict[str, Any], *, include_geometry: bool) -> dict[str, Any]:
        rename = {
            "er_id": "ER_ID",
            "state_id": "STATE_ID",
            "block_id": "BLOCK_ID",
            "district_i": "DISTRICT_I",
            "drrp_road_": "DRRP_ROAD_",
            "road_catego": "RoadCatego",
            "road_name": "RoadName",
            "road_owner": "RoadOwner",
        }
        out: dict[str, Any] = {}
        for k, v in row.items():
            if k in {"geometry", "geom_wkb"}:
                continue
            out[rename.get(k, k)] = _normalize_scalar(v)
        if include_geometry and "geom_wkb" in row:
            out["geometry"] = bytes(row["geom_wkb"]) if row["geom_wkb"] is not None else None
        return out
