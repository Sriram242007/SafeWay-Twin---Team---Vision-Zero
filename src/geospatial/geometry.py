"""Framework-agnostic geometry parsing and serialization for Road Safety Passports."""

from __future__ import annotations

import json
import math
from typing import Any

import shapely
from pydantic import BaseModel, Field
from shapely.errors import ShapelyError
from shapely.geometry import mapping, shape
from shapely.geometry.base import BaseGeometry

DEFAULT_STORAGE_CRS = "EPSG:4326"


class RoadGeometry(BaseModel):
    """Structured representation of a road segment geometry in EPSG:4326."""

    crs: str = Field(default=DEFAULT_STORAGE_CRS, description="Coordinate reference system.")
    geometry_type: str = Field(description="Geometry type (e.g., LineString) or 'Missing'/'Invalid'.")
    is_present: bool = Field(description="Whether geometry data was provided.")
    is_valid: bool = Field(description="Whether the parsed geometry is topologically valid.")
    is_empty: bool = Field(description="Whether the parsed geometry is empty.")
    num_points: int = Field(default=0, ge=0, description="Number of coordinate vertices.")
    bounds: tuple[float, float, float, float] | None = Field(
        default=None,
        description="Bounding box (min_lon, min_lat, max_lon, max_lat) in EPSG:4326.",
    )
    centroid: dict[str, float] | None = Field(
        default=None,
        description="Centroid coordinates {'lon': float, 'lat': float} in EPSG:4326.",
    )
    geojson: dict[str, Any] | None = Field(
        default=None,
        description="GeoJSON geometry object in EPSG:4326.",
    )
    wkt: str | None = Field(default=None, description="Well-Known Text representation.")


def _is_missing_value(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, float) and math.isnan(value):
        return True
    if isinstance(value, (bytes, bytearray, str)) and len(value) == 0:
        return True
    return False


def parse_geometry(raw_geometry: Any) -> BaseGeometry | None:
    """Parse WKB bytes, WKT string, GeoJSON dict, or Shapely geometry safely.

    Returns ``None`` when input is missing, empty, or malformed.
    """
    if _is_missing_value(raw_geometry):
        return None

    if isinstance(raw_geometry, BaseGeometry):
        return raw_geometry

    try:
        if isinstance(raw_geometry, memoryview):
            raw_geometry = bytes(raw_geometry)
        if isinstance(raw_geometry, (bytes, bytearray)):
            return shapely.from_wkb(bytes(raw_geometry))
        if isinstance(raw_geometry, dict):
            return shape(raw_geometry)
        if isinstance(raw_geometry, str):
            stripped = raw_geometry.strip()
            if not stripped:
                return None
            if stripped.startswith("{"):
                return shape(json.loads(stripped))
            return shapely.from_wkt(stripped)
    except (ShapelyError, TypeError, ValueError, KeyError, json.JSONDecodeError):
        return None

    return None


def _clean_float(value: Any) -> float | None:
    if value is None:
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(num) or math.isinf(num) else num


def build_road_geometry(
    raw_geometry: Any,
    centroid_lon: Any = None,
    centroid_lat: Any = None,
    crs: str = DEFAULT_STORAGE_CRS,
) -> RoadGeometry:
    """Convert raw geometry into a validated ``RoadGeometry`` payload.

    Preserves missing/invalid states explicitly without fabricating coordinates.
    """
    lon_val = _clean_float(centroid_lon)
    lat_val = _clean_float(centroid_lat)
    fallback_centroid = (
        {"lon": lon_val, "lat": lat_val} if lon_val is not None and lat_val is not None else None
    )

    if _is_missing_value(raw_geometry):
        return RoadGeometry(
            crs=crs,
            geometry_type="Missing",
            is_present=False,
            is_valid=False,
            is_empty=True,
            num_points=0,
            bounds=None,
            centroid=fallback_centroid,
            geojson=None,
            wkt=None,
        )

    geom = parse_geometry(raw_geometry)
    if geom is None:
        return RoadGeometry(
            crs=crs,
            geometry_type="Invalid",
            is_present=True,
            is_valid=False,
            is_empty=True,
            num_points=0,
            bounds=None,
            centroid=fallback_centroid,
            geojson=None,
            wkt=None,
        )

    is_empty = bool(geom.is_empty)
    is_valid = bool(geom.is_valid) and not is_empty
    num_points = int(shapely.get_num_coordinates(geom)) if not is_empty else 0

    bounds: tuple[float, float, float, float] | None = None
    if not is_empty:
        minx, miny, maxx, maxy = geom.bounds
        bounds = (round(float(minx), 6), round(float(miny), 6), round(float(maxx), 6), round(float(maxy), 6))

    centroid = fallback_centroid
    if centroid is None and not is_empty:
        c = geom.centroid
        centroid = {"lon": round(float(c.x), 6), "lat": round(float(c.y), 6)}

    geojson_obj: dict[str, Any] | None = None
    if not is_empty:
        raw_mapping = mapping(geom)
        geojson_obj = {
            "type": raw_mapping["type"],
            "coordinates": _round_coords(raw_mapping["coordinates"]),
        }

    return RoadGeometry(
        crs=crs,
        geometry_type=geom.geom_type,
        is_present=True,
        is_valid=is_valid,
        is_empty=is_empty,
        num_points=num_points,
        bounds=bounds,
        centroid=centroid,
        geojson=geojson_obj,
        wkt=geom.wkt if not is_empty else None,
    )


def _round_coords(coords: Any) -> Any:
    """Recursively convert coordinate tuples to rounded JSON-friendly lists."""
    if isinstance(coords, (list, tuple)):
        if coords and isinstance(coords[0], (int, float)):
            return [round(float(v), 6) for v in coords]
        return [_round_coords(item) for item in coords]
    return coords
